"""Monitoramento compartilhado, recuperação e retenção sem perda do acervo."""

from datetime import datetime, timedelta
import pytest
from sqlalchemy import select, update
from gestaolegal.database import session as db
from gestaolegal.database.tables import (
    djen_monitoramentos as m,
    djen_consultas as q,
    djen_publicacoes as p,
    djen_publicacao_unidades as a,
    djen_publicacao_origens as o,
    djen_sincronizacoes as s,
)
from gestaolegal.utils.request_context import contexto_tenant, sem_tenant
from gestaolegal.services.djen_monitoramento_service import DjenMonitoramentoService
from .test_djen_api import (
    djen,
    transporte,
    headers_outro,
    _linhas,
    criar_caso,
    criar_processo,
    numero_cnj_novo,
)
from .djen_fixtures import item_djen, ligar_djen
from .conftest import TENANT_DAJ, TENANT_OUTRO

pytestmark = pytest.mark.usefixtures("djen")
BASE = "/api/djen/monitoramentos"


def todos(client, h, **filtros):
    """Junta todas as páginas: a suíte completa cria mais monitores que uma página."""
    itens, page = [], 1
    while True:
        dados = client.get(
            BASE, headers=h, query_string=dict(filtros, page=page, per_page=100)
        ).json["data"]
        itens += dados["items"]
        if page * dados["per_page"] >= dados["total"]:
            return itens
        page += 1


def cadastrar(client, h, tipo="oab", valor="123456/MG", **extra):
    res = client.post(BASE, headers=h, json=dict(tipo=tipo, valor=valor, **extra))
    assert res.status_code == 201, res.json
    # A lista segue a unidade ativa: procura o item na unidade em que foi criado.
    if "unidade_id" in extra:
        h = {**h, "X-Unidade-Id": str(extra["unidade_id"])}
    return next(
        i for i in todos(client, h, tipo=tipo) if i["valor"] == valor
    )


def test_cadastro_pausa_remocao_preservam_acervo(client, auth_headers, transporte):
    item = cadastrar(client, auth_headers)
    assert (
        client.patch(
            f"{BASE}/{item['id']}", headers=auth_headers, json={"ativo": False}
        ).status_code
        == 200
    )
    assert (
        next(
            i
            for i in todos(client, auth_headers)
            if i["id"] == item["id"]
        )["ativo"]
        is False
    )
    assert (
        client.delete(f"{BASE}/{item['id']}", headers=auth_headers).status_code == 200
    )
    assert item["id"] not in [
        i["id"] for i in todos(client, auth_headers)
    ]


def test_parte_exige_tribunal_e_normaliza(client, auth_headers):
    res = client.post(
        BASE, headers=auth_headers, json={"tipo": "parte", "valor": " Maria Teste "}
    )
    assert res.status_code == 400
    res = client.post(
        BASE,
        headers=auth_headers,
        json={"tipo": "parte", "valor": " Maria Teste ", "tribunais": ["tjmg"]},
    )
    assert res.status_code == 201
    assert any(
        i["valor"] == "MARIA TESTE" and i["tribunais"] == ["TJMG"]
        for i in res.json["data"]["items"]
    )


def test_processo_automatico_pausa_persistente(client, auth_headers):
    numero = numero_cnj_novo()
    criar_processo(client, auth_headers, criar_caso(client, auth_headers), numero)
    items = todos(client, auth_headers)
    monitor = next(i for i in items if i["valor"] == numero)
    assert monitor["automatico"]
    client.patch(f"{BASE}/{monitor['id']}", headers=auth_headers, json={"ativo": False})
    assert not next(
        i
        for i in todos(client, auth_headers)
        if i["id"] == monitor["id"]
    )["ativo"]


def test_busca_avulsa_logs_e_retencao(client, auth_headers, transporte, app):
    numero = numero_cnj_novo()
    transporte.por_processo[numero] = [item_djen(990001, numero)]
    res = client.post(
        BASE + "/buscar",
        headers=auth_headers,
        json=dict(
            tipo="processo",
            valor=numero,
            de="2026-11-01",
            ate="2026-11-20",
            tribunais=["TJMG"],
        ),
    )
    assert res.status_code == 200, res.json
    assert res.json["data"][0]["encontradas"] == 1
    assert len(_linhas(a)) == 1
    with app.test_request_context(), contexto_tenant(TENANT_DAJ):
        service = DjenMonitoramentoService()
        service.session.execute(
            service.escopo(update(q), q).values(
                inicio=datetime.now() - timedelta(days=100)
            )
        )
        service.session.commit()
        service.limpar_logs()
    assert len(_linhas(q)) == 0
    assert len(_linhas(p)) == 1
    assert len(_linhas(a)) == 1
    assert (
        client.get("/api/djen/acervo", headers=auth_headers).json["data"]["total"] == 1
    )


def test_rotina_reconsulta_processo_e_recupera_periodo(
    client, auth_headers, transporte, app
):
    numero = numero_cnj_novo()
    cadastrar(client, auth_headers, "processo", numero)
    transporte.por_processo[numero] = [item_djen(990002, numero)]
    with app.test_request_context(), contexto_tenant(TENANT_DAJ):
        service = DjenMonitoramentoService()
        service.session.execute(
            service.escopo(update(m).where(m.c.valor == numero), m).values(
                ultimo_sucesso=datetime.now().date() - timedelta(days=15)
            )
        )
        service.session.commit()
        assert service.djen.sincronizar(3)["status"] == "ok"
        assert service.djen.sincronizar(3)["status"] == "ok"
    logs = [row for row in _linhas(q) if row["parametros"].get("valor") == numero]
    assert len(logs) == 2
    # Processo é consultado sem datas: o histórico inteiro cobre os 15 dias
    # perdidos e também o que veio antes do cadastro.
    assert all(log["parametros"]["historico_completo"] is True for log in logs)
    assert all(log["parametros"]["de"] is None for log in logs)
    chamadas = [c for c in transporte.chamadas if c.get("numeroProcesso") == numero]
    assert len(chamadas) == 2
    assert not any(
        {"dataDisponibilizacaoInicio", "dataDisponibilizacaoFim"} & c.keys()
        for c in chamadas
    )
    assert len(_linhas(p)) == 1


def test_rotina_processo_traz_historico_anterior_ao_cadastro(
    client, auth_headers, transporte, app
):
    numero = numero_cnj_novo()
    cadastrar(client, auth_headers, "processo", numero)
    transporte.por_processo[numero] = [
        item_djen(990010, numero, data="2025-01-15"),
        item_djen(990011, numero),
    ]
    with app.test_request_context(), contexto_tenant(TENANT_DAJ):
        assert DjenMonitoramentoService().djen.sincronizar(3)["status"] == "ok"
    # O transporte falso não filtra por data: o que prova o histórico é a
    # chamada ter saído sem período.
    chamadas = [c for c in transporte.chamadas if c.get("numeroProcesso") == numero]
    assert chamadas and all("dataDisponibilizacaoInicio" not in c for c in chamadas)
    assert {row["id_djen"] for row in _linhas(p)} == {990010, 990011}


def test_rotina_oab_continua_em_janelas(client, auth_headers, transporte, app):
    cadastrar(client, auth_headers)
    with app.test_request_context(), contexto_tenant(TENANT_DAJ):
        service = DjenMonitoramentoService()
        service.session.execute(
            service.escopo(update(m).where(m.c.valor == "123456/MG"), m).values(
                ultimo_sucesso=datetime.now().date() - timedelta(days=45)
            )
        )
        service.session.commit()
        assert service.djen.sincronizar(3)["status"] == "ok"
    chamadas = [c for c in transporte.chamadas if c.get("numeroOab") == "123456"]
    assert len(chamadas) == 2
    assert all(
        c["dataDisponibilizacaoInicio"] and c["dataDisponibilizacaoFim"]
        for c in chamadas
    )


def test_duas_unidades_compartilham_consulta_sem_duplicar(
    client, auth_headers, transporte, app
):
    cadastrar(client, auth_headers, unidade_id=1)
    cadastrar(client, auth_headers, unidade_id=2)
    transporte.por_oab[("123456", "MG")] = [item_djen(990003, numero_cnj_novo())]
    with app.test_request_context(), contexto_tenant(TENANT_DAJ):
        service = DjenMonitoramentoService()
        service.djen.sincronizar(7)
    assert len([c for c in transporte.chamadas if c.get("numeroOab") == "123456"]) == 1
    assert {row["unidade_id"] for row in _linhas(a)} == {1, 2}
    assert len(_linhas(p)) == 1
    assert {row["unidade_id"] for row in _linhas(q) if row["origem"] == "oab"} == {1, 2}


def test_recusa_unidade_de_outro_npj(client, auth_headers):
    res = client.post(
        BASE,
        headers=auth_headers,
        json=dict(tipo="oab", valor="123456/MG", unidade_id=3),
    )
    assert res.status_code == 400
    assert not _linhas(m)


def test_log_falha_e_repeticao_preserva_classificacao(
    client, auth_headers, transporte, app
):
    cadastrar(client, auth_headers)
    transporte.falhar.add("123456/MG")
    with app.test_request_context(), contexto_tenant(TENANT_DAJ):
        DjenMonitoramentoService().djen.sincronizar(7)
    log = next(row for row in _linhas(q) if row["origem"] == "oab")
    assert log["status"] == "erro" and log["mensagem"] and log["fim"]
    assert _linhas(m)[0]["ultimo_sucesso"] is None


def test_logs_manuais_isolados_entre_npjs(
    client, auth_headers, headers_outro, app, transporte
):
    from .conftest import TENANT_OUTRO
    from .djen_fixtures import ligar_djen

    with app.app_context():
        ligar_djen(TENANT_OUTRO)
    for headers, valor in [(auth_headers, "123456/MG"), (headers_outro, "654321/MG")]:
        res = client.post(
            BASE + "/buscar",
            headers=headers,
            json=dict(tipo="oab", valor=valor, de="2026-11-01", ate="2026-11-07"),
        )
        assert res.status_code == 200
    meus = client.get(BASE + "/logs", headers=auth_headers).json["data"]["items"]
    outros = client.get(BASE + "/logs", headers=headers_outro).json["data"]["items"]
    assert {i["tenant_id"] for i in meus} == {TENANT_DAJ}
    assert {i["tenant_id"] for i in outros} == {TENANT_OUTRO}
    assert {i["parametros"]["valor"] for i in meus} == {"123456/MG"}
    assert {i["parametros"]["valor"] for i in outros} == {"654321/MG"}


@pytest.mark.parametrize(
    "hora,esperado",
    [(0, None), (3, None), (4, 4), (9, 4), (10, 10), (15, 10), (16, 16), (23, 16)],
)
def test_agendamento_todos_os_dias(hora, esperado):
    from scripts.agendar_djen import horario_devido

    for dia in (14, 15, 16):  # sábado, domingo, segunda
        assert horario_devido(datetime(2026, 11, dia, hora)) == esperado


def test_gestor_ve_apenas_suas_unidades(client, auth_headers, app, transporte):
    from .conftest import criar_usuario, headers_para

    item = cadastrar(client, auth_headers, unidade_id=2)
    with app.app_context():
        criar_usuario(
            "prof.monitor@teste.br", "senha12345", "prof", "Professor monitor"
        )
    h = headers_para(client, "prof.monitor@teste.br", "senha12345")
    assert all(i["unidade_id"] == 1 for i in todos(client, h))
    assert (
        client.patch(
            f"{BASE}/{item['id']}", headers=h, json={"ativo": False}
        ).status_code
        == 404
    )
    res = client.post(
        BASE + "/buscar",
        headers=auth_headers,
        json=dict(
            tipo="oab",
            valor="123456/MG",
            de="2026-11-01",
            ate="2026-11-07",
            unidade_id=2,
        ),
    )
    assert res.status_code == 200
    assert client.get(BASE + "/logs", headers=h).json["data"]["items"] == []


@pytest.mark.parametrize('tipo', ['oab', 'parte', 'processo'])
def test_busca_manual_vincula_processo_sem_duplicar(client,auth_headers,app,transporte,tipo):
    from gestaolegal.database.tables import djen_comunicacoes, eventos, djen_classificacoes
    numero=numero_cnj_novo()
    processo=criar_processo(client,auth_headers,criar_caso(client,auth_headers),numero)
    item=item_djen(992001,numero)
    transporte.por_processo[numero]=[item]
    transporte.por_oab[('123456','MG')]=[item]
    transporte.por_parte['PARTE TESTE']=[item]
    valor={'processo':numero,'oab':'123456/MG','parte':'PARTE TESTE'}[tipo]
    for _ in range(2):
        res=client.post(BASE+'/buscar',headers=auth_headers,json=dict(tipo=tipo,valor=valor,de='2026-11-01',ate='2026-11-20'))
        assert res.status_code==200,res.json
        assert res.json['data'][0]['status']=='ok'
    comunicacoes=_linhas(djen_comunicacoes,id_djen=992001)
    assert len(comunicacoes)==1
    assert comunicacoes[0]['id_processo']==processo['id']
    assert comunicacoes[0]['situacao']=='vinculada'
    assert len(_linhas(eventos,origem='djen'))==1
    assert _linhas(djen_classificacoes)[0]['rotulo']=='relevante'


def test_busca_parte_original_vincula_processo_cadastrado(client,auth_headers,transporte):
    from gestaolegal.database.tables import djen_comunicacoes,eventos
    numero=numero_cnj_novo()
    processo=criar_processo(client,auth_headers,criar_caso(client,auth_headers),numero)
    transporte.por_parte['Parte original']=[item_djen(992002,numero)]
    for _ in range(2):
        res=client.get('/api/djen/busca-parte',headers=auth_headers,query_string=dict(nome='Parte original',de='2026-11-01',ate='2026-11-20'))
        assert res.status_code==200,res.json
        assert res.json['data']['items'][0]['ja_no_banco']
    assert _linhas(djen_comunicacoes,id_djen=992002)[0]['id_processo']==processo['id']
    assert len(_linhas(eventos,origem='djen'))==1


@pytest.mark.parametrize("origem", ["monitoramento", "detalhe"])
def test_historico_completo_todas_paginas(client, auth_headers, transporte, monkeypatch, origem):
    from gestaolegal.integrations.djen_client import DJENClient
    from .djen_fixtures import resposta
    init = DJENClient.__init__
    def pequeno(self, *args, **kwargs):
        init(self, *args, **kwargs)
        self.itens_por_pagina = 1
        self.max_paginas = 1
    monkeypatch.setattr(DJENClient, "__init__", pequeno)
    numero = numero_cnj_novo()
    processo = criar_processo(client, auth_headers, criar_caso(client, auth_headers), numero)
    transporte.extra = lambda filtros: resposta(
        [item_djen(997000 + int(filtros["pagina"]), numero, data="2020-01-02")],
        count=3,
    )
    if origem == "monitoramento":
        res = client.post(f"{BASE}/buscar", headers=auth_headers, json={
            "tipo": "processo", "valor": numero, "historico_completo": True,
            "de": "2026-11-01", "ate": "2026-11-02", "tribunais": ["TJMG"],
        })
        assert res.status_code == 200, res.json
        assert res.json["data"][0]["encontradas"] == 3
    else:
        res = client.post(f"/api/processos/{processo['id']}/djen/buscar", headers=auth_headers)
        assert res.status_code == 200, res.json
        assert res.json["data"]["novas"] == 3
    assert len(transporte.chamadas) == 3
    assert all(c["numeroProcesso"] == numero for c in transporte.chamadas)
    assert all(not ({"dataDisponibilizacaoInicio", "dataDisponibilizacaoFim", "siglaTribunal"} & c.keys()) for c in transporte.chamadas)
    assert len(_linhas(p)) == 3
    assert _linhas(q)[0]["parametros"]["historico_completo"] is True


def test_link_processo_mesmo_tenant_e_unidade(app, client, auth_headers, headers_outro):
    from .conftest import TENANT_OUTRO
    from .djen_fixtures import ligar_djen
    with app.app_context():
        ligar_djen(TENANT_OUTRO)
    numero = numero_cnj_novo()
    processo = criar_processo(client, auth_headers, criar_caso(client, auth_headers), numero)
    items = todos(client, auth_headers)
    assert next(i for i in items if i["valor"] == numero)["processo_id"] == processo["id"]
    outro = cadastrar(client, headers_outro, "processo", numero)
    assert outro["processo_id"] is None
    avulso = cadastrar(client, auth_headers, "processo", numero_cnj_novo())
    assert avulso["processo_id"] is None


@pytest.mark.parametrize("tipo,valor", [("oab", "123456/MG"), ("parte", "Parte Teste")])
def test_historico_completo_restrito_a_processo(client, auth_headers, tipo, valor):
    res = client.post(f"{BASE}/buscar", headers=auth_headers,
        json={"tipo": tipo, "valor": valor, "historico_completo": True})
    assert res.status_code == 400


def test_execucoes_listam_rotina_e_filtram_consultas(
    client, auth_headers, transporte, app
):
    numero = numero_cnj_novo()
    cadastrar(client, auth_headers, "processo", numero)
    transporte.por_processo[numero] = [item_djen(990301, numero)]
    with app.test_request_context(), contexto_tenant(TENANT_DAJ):
        assert DjenMonitoramentoService().djen.sincronizar(3)["status"] == "ok"
    dados = client.get(BASE + "/execucoes", headers=auth_headers).json["data"]
    execucao = dados["items"][0]
    assert dados["total"] >= 1 and dados["retencao_dias"] == 90
    assert execucao["status"] == "ok" and execucao["janela_dias"] == 3
    assert execucao["consultas"].get("ok", 0) >= 1
    assert execucao["duracao_segundos"] is not None
    logs = client.get(
        BASE + f"/logs?execucao_id={execucao['id']}&origem=processo&status=ok",
        headers=auth_headers,
    ).json["data"]
    assert logs["items"] and all(
        log["execucao_id"] == execucao["id"] for log in logs["items"]
    )
    todos = client.get(
        BASE + f"/logs?execucao_id={execucao['id']}", headers=auth_headers
    ).json["data"]
    assert todos["total"] == sum(execucao["consultas"].values())
    vazio = client.get(BASE + "/execucoes?status=erro", headers=auth_headers)
    assert all(i["status"] == "erro" for i in vazio.json["data"]["items"])
    assert (
        client.get(BASE + "/execucoes?de=ontem", headers=auth_headers).status_code
        == 400
    )


def test_execucoes_restringem_mensagem_e_consultas_do_gestor(
    client, auth_headers, transporte, app
):
    from .conftest import criar_usuario, headers_para

    cadastrar(client, auth_headers, "oab", "765432/MG", unidade_id=2)
    with app.test_request_context(), contexto_tenant(TENANT_DAJ):
        service = DjenMonitoramentoService()
        service.djen.sincronizar(3)
        execucao = service.session.execute(
            service.escopo(select(s.c.id), s).order_by(s.c.id.desc())
        ).scalar()
        service.session.execute(
            service.escopo(update(s).where(s.c.id == execucao), s).values(
                mensagem="OAB 765432/MG: falha"
            )
        )
        service.session.commit()
    with app.app_context():
        criar_usuario("prof.exec@teste.br", "senha12345", "prof", "Professor execuções")
    h = headers_para(client, "prof.exec@teste.br", "senha12345")
    admin = client.get(BASE + "/execucoes", headers=auth_headers).json["data"]
    gestor = client.get(BASE + "/execucoes", headers=h).json["data"]
    item_admin = next(i for i in admin["items"] if i["id"] == execucao)
    item_gestor = next(i for i in gestor["items"] if i["id"] == execucao)
    assert item_admin["mensagem"] == "OAB 765432/MG: falha"
    assert item_gestor["mensagem"] is None
    assert sum(item_admin["consultas"].values()) > sum(item_gestor["consultas"].values())


def test_execucoes_isoladas_entre_npjs(client, auth_headers, headers_outro, app, transporte):
    from .conftest import TENANT_OUTRO
    from .djen_fixtures import ligar_djen

    with app.app_context():
        ligar_djen(TENANT_OUTRO)
    with app.test_request_context(), contexto_tenant(TENANT_DAJ):
        DjenMonitoramentoService().djen.sincronizar(3)
    meus = client.get(BASE + "/execucoes", headers=auth_headers).json["data"]
    res = client.get(BASE + "/execucoes", headers=headers_outro)
    assert res.status_code == 200
    assert meus["total"] >= 1 and res.json["data"]["total"] == 0


def test_consulta_manual_antiga_e_interrompida(app):
    from datetime import timedelta

    from sqlalchemy import insert, select

    from gestaolegal.database.session import get_session
    from gestaolegal.database.tables import djen_consultas
    from gestaolegal.repositories.djen_monitoramento_repository import (
        DjenMonitoramentoRepository,
    )
    from gestaolegal.utils.request_context import contexto_tenant
    from gestaolegal.utils.tempo import agora_utc

    with app.test_request_context(), contexto_tenant(1):
        session = get_session()
        ids = []
        for minutos in (20, 1):
            ids.append(
                session.execute(
                    insert(djen_consultas).values(
                        tenant_id=1,
                        unidade_id=1,
                        origem="processo",
                        parametros={},
                        inicio=agora_utc() - timedelta(minutes=minutos),
                        status="executando",
                        modo="manual",
                    )
                ).lastrowid
            )
        session.commit()
        DjenMonitoramentoRepository().interromper_anteriores()
        session.commit()
        status = dict(
            session.execute(
                select(djen_consultas.c.id, djen_consultas.c.status).where(
                    djen_consultas.c.tenant_id == 1, djen_consultas.c.id.in_(ids)
                )
            ).all()
        )
    assert status == {ids[0]: "interrompida", ids[1]: "executando"}


def test_listagem_paginada_por_tipo_com_totais(client, auth_headers):
    oabs = [f"{n}/MG" for n in range(100001, 100006)]
    pausada = [cadastrar(client, auth_headers, "oab", valor) for valor in oabs][0]
    cadastrar(client, auth_headers, "parte", "PARTE PAGINADA", tribunais=["TJMG"])
    client.patch(f"{BASE}/{pausada['id']}", headers=auth_headers, json={"ativo": False})

    def pagina(**args):
        res = client.get(BASE, headers=auth_headers, query_string=args)
        assert res.status_code == 200, res.json
        return res.json["data"]

    p1, p3 = pagina(tipo="oab", per_page=2), pagina(tipo="oab", per_page=2, page=3)
    assert (p1["total"], p1["page"], p1["per_page"]) == (5, 1, 2)
    assert [i["valor"] for i in p1["items"]] == oabs[:2]
    assert [i["valor"] for i in p3["items"]] == oabs[4:]
    # "processo" recebe os processos automáticos de outros testes; não entra aqui.
    assert (p1["totais"]["oab"], p1["totais"]["parte"]) == (5, 1)
    assert (p1["ativos"]["oab"], p1["ativos"]["parte"]) == (4, 1)
    assert pagina(tipo="parte")["total"] == 1
    ativos = pagina(tipo="oab", ativo="true", per_page=100)
    assert ativos["total"] == 4 and all(i["ativo"] for i in ativos["items"])
    assert pagina(per_page=500)["per_page"] == 100
    for args in ({"tipo": "x"}, {"page": "a"}):
        assert client.get(BASE, headers=auth_headers, query_string=args).status_code == 400


def test_listagem_paginada_respeita_unidade_do_gestor(client, auth_headers, app):
    from .conftest import criar_usuario, headers_para

    cadastrar(client, auth_headers, "oab", "200001/MG", unidade_id=2)
    cadastrar(client, auth_headers, "oab", "200002/MG")
    with app.app_context():
        criar_usuario("prof.pagina@teste.br", "senha12345", "prof", "Professor página")
    h = headers_para(client, "prof.pagina@teste.br", "senha12345")
    dados = client.get(BASE, headers=h, query_string={"tipo": "oab"}).json["data"]
    assert [i["valor"] for i in dados["items"]] == ["200002/MG"]
    assert dados["total"] == 1 and dados["totais"]["oab"] == 1


@pytest.mark.parametrize("urole", ["admin", "prof", "orient"])
def test_listagem_segue_unidade_ativa_e_todas(client, auth_headers, app, urole):
    """Uma unidade no topo mostra só ela; "Todas as unidades", a soma das do usuário."""
    from .conftest import (
        UNIDADE_BH,
        UNIDADE_NL,
        criar_usuario,
        headers_para,
        vincular_unidades,
    )

    bh, nl = f"3{len(urole)}0001/MG", f"3{len(urole)}0002/MG"
    cadastrar(client, auth_headers, "oab", bh, unidade_id=UNIDADE_BH)
    cadastrar(client, auth_headers, "oab", nl, unidade_id=UNIDADE_NL)
    if urole == "admin":
        h = auth_headers
    else:
        email = f"{urole}.ativa@teste.br"
        with app.app_context():
            uid = criar_usuario(email, "senha12345", urole, f"Usuário {urole}")
        h = headers_para(client, email, "senha12345")

    def lista(unidade, usuario=None):
        res = client.get(
            BASE,
            headers={**(usuario or h), "X-Unidade-Id": str(unidade)},
            query_string={"tipo": "oab", "per_page": 100},
        )
        assert res.status_code == 200, res.json
        dados = res.json["data"]
        assert dados["total"] == len(dados["items"]) == dados["totais"]["oab"]
        return dados

    def valores(dados):
        return {i["valor"] for i in dados["items"]} & {bh, nl}

    if urole != "admin":
        # Só Belo Horizonte: Nova Lima e "todas" são recusadas.
        assert valores(lista(UNIDADE_BH)) == {bh}
        for unidade in (UNIDADE_NL, "todas"):
            res = client.get(BASE, headers={**h, "X-Unidade-Id": str(unidade)})
            assert res.status_code == 403
        with app.app_context():
            vincular_unidades(uid, [UNIDADE_BH, UNIDADE_NL])
        h = headers_para(client, email, "senha12345")

    for unidade, esperado in ((UNIDADE_BH, {bh}), (UNIDADE_NL, {nl})):
        dados = lista(unidade)
        assert valores(dados) == esperado
        assert {i["unidade_id"] for i in dados["items"]} == {unidade}
    todas = lista("todas")
    assert valores(todas) == {bh, nl}
    assert todas["total"] == lista(UNIDADE_BH)["total"] + lista(UNIDADE_NL)["total"]


def test_busca_avisa_teto_de_10_mil_resultados(client, auth_headers, transporte):
    from .djen_fixtures import resposta

    numero = numero_cnj_novo()
    transporte.extra = lambda params: (
        resposta([item_djen(990401, numero)], count=10_000)
        if params.get("numeroProcesso") == numero
        else None
    )
    res = client.post(
        BASE + "/buscar",
        headers=auth_headers,
        json=dict(tipo="processo", valor=numero, historico_completo=True),
    )
    assert res.status_code == 200
    [resultado] = res.json["data"]
    assert resultado["teto_atingido"] is True and resultado["status"] == "parcial"
    assert "10 mil" in resultado["mensagem"]
    log = next(r for r in _linhas(q) if r["parametros"].get("valor") == numero)
    assert log["status"] == "parcial" and "10 mil" in log["mensagem"]


def test_logs_filtram_pelo_dia_de_brasilia(client, auth_headers, app):
    from gestaolegal.database.tables import djen_consultas

    # 02h UTC de 02/12 ainda é 01/12 em Brasília (23h).
    with app.app_context(), contexto_tenant(TENANT_DAJ):
        sessao = db.get_session()
        sessao.execute(
            djen_consultas.insert().values(
                tenant_id=TENANT_DAJ, unidade_id=1, origem="oab", modo="manual",
                status="ok", parametros={"valor": "fuso"},
                inicio=datetime(2026, 12, 2, 2, 0), encontradas=0, novas=0,
            )
        )
        sessao.commit()

    def valores(dia):
        dados = client.get(
            BASE + "/logs", headers=auth_headers, query_string=dict(de=dia, ate=dia)
        ).json["data"]
        return [i["parametros"].get("valor") for i in dados["items"]]

    assert "fuso" in valores("2026-12-01")
    assert "fuso" not in valores("2026-12-02")


def test_busca_por_processo_ignora_tribunal(client, auth_headers, transporte):
    numero = numero_cnj_novo()
    res = client.post(
        BASE + "/buscar",
        headers=auth_headers,
        json=dict(tipo="processo", valor=numero, tribunais=["TJMG", "TRT3"],
                  de="2026-11-01", ate="2026-11-07"),
    )
    assert res.status_code == 200 and len(res.json["data"]) == 1
    chamadas = [c for c in transporte.chamadas if c.get("numeroProcesso") == numero]
    assert chamadas and all("siglaTribunal" not in c for c in chamadas)


def test_origem_da_publicacao_por_busca_e_rotina(
    client, auth_headers, headers_outro, transporte, app
):
    numero = numero_cnj_novo()
    transporte.por_processo[numero] = [item_djen(990020, numero)]
    transporte.por_oab[("123456", "MG")] = [item_djen(990020, numero)]
    res = client.post(
        BASE + "/buscar", headers=auth_headers,
        json=dict(tipo="oab", valor="123456/mg", de="2026-11-01", ate="2026-11-20"),
    )
    assert res.status_code == 200, res.json
    cadastrar(client, auth_headers, "processo", numero)
    with app.test_request_context(), contexto_tenant(TENANT_DAJ):
        assert DjenMonitoramentoService().djen.sincronizar(3)["status"] == "ok"
        # Repetir a rotina não duplica a origem.
        assert DjenMonitoramentoService().djen.sincronizar(3)["status"] == "ok"
    linhas = sorted(_linhas(o), key=lambda r: r["tipo"])
    assert [(r["tipo"], r["valor"], r["automatica"], r["estimada"]) for r in linhas] == [
        ("oab", "123456/MG", False, False),
        ("processo", numero, True, False),
    ]
    assert linhas[0]["id_monitor"] is None and linhas[1]["id_monitor"] is not None
    acervo = client.get("/api/djen/acervo", headers=auth_headers).json["data"]
    item = next(i for i in acervo["items"] if i["id_djen"] == 990020)
    assert {(x["tipo"], x["valor"]) for x in item["origens"]} == {
        ("oab", "123456/MG"), ("processo", numero)
    }
    assert {"tipo": "oab", "valor": "123456/MG"} in acervo["origens"]
    filtrar = lambda origem: client.get(  # noqa: E731
        "/api/djen/acervo", headers=auth_headers, query_string={"origem_item": origem}
    ).json["data"]["total"]
    assert filtrar("oab:123456/MG") == 1
    assert filtrar("oab:999/MG") == 0
    detalhe = client.get(f"/api/djen/acervo/{item['id']}", headers=auth_headers).json
    assert len(detalhe["data"]["origens"]) == 2
    # Outro NPJ não vê a origem nem a usa no filtro.
    ligar_djen(TENANT_OUTRO, True)
    outro = client.get(
        "/api/djen/acervo", headers=headers_outro, query_string={"origem_item": "oab:123456/MG"}
    )
    assert outro.status_code == 200, outro.json
    assert outro.json["data"]["total"] == 0 and outro.json["data"]["origens"] == []


def test_captura_real_substitui_origem_estimada(client, auth_headers, transporte, app):
    numero = numero_cnj_novo()
    transporte.por_processo[numero] = [item_djen(990021, numero)]
    buscar = dict(tipo="processo", valor=numero, de="2026-11-01", ate="2026-11-20")
    assert client.post(BASE + "/buscar", headers=auth_headers, json=buscar).status_code == 200
    session = db.get_session()
    with sem_tenant("teste: origem estimada"):
        session.execute(update(o).values(estimada=True, automatica=True))
        session.commit()
    assert client.post(BASE + "/buscar", headers=auth_headers, json=buscar).status_code == 200
    [linha] = _linhas(o)
    assert (linha["estimada"], linha["automatica"]) == (False, False)


def _monitor(client, h, tipo, valor, unidade):
    """O monitor pelo filtro `valor` (normalização do servidor), na unidade dada."""
    res = client.get(
        BASE,
        headers={**h, "X-Unidade-Id": str(unidade)},
        query_string={"tipo": tipo, "valor": valor},
    )
    assert res.status_code == 200, res.json
    return res.json["data"]["items"]


@pytest.mark.parametrize("ativo", [True, False])
def test_incluir_existente_recusa_sem_alterar_pausa_nem_tribunais(
    client, auth_headers, ativo
):
    """Incluir de novo (grafia equivalente) não reativa nem troca tribunais em silêncio."""
    from .conftest import UNIDADE_BH

    valor = f"Maria Inclusao {'Ativa' if ativo else 'Pausada'}"
    item = cadastrar(
        client, auth_headers, "parte", valor.upper(),
        tribunais=["TJMG", "TRF6"], unidade_id=UNIDADE_BH,
    )
    if not ativo:
        client.patch(f"{BASE}/{item['id']}", headers=auth_headers, json={"ativo": False})
    res = client.post(
        BASE,
        headers=auth_headers,
        json={"tipo": "parte", "valor": f"  {valor.lower()}  ", "tribunais": ["TJMG"],
              "unidade_id": UNIDADE_BH},
    )
    assert res.status_code == 409, res.json
    assert res.json["error"]["message"] == "Já monitorado nesta unidade"
    [depois] = _monitor(client, auth_headers, "parte", valor, UNIDADE_BH)
    assert depois["id"] == item["id"]
    assert depois["ativo"] is ativo
    assert depois["tribunais"] == ["TJMG", "TRF6"]


def test_incluir_removido_reativa_e_outra_unidade_inclui(client, auth_headers):
    from .conftest import UNIDADE_BH, UNIDADE_NL

    item = cadastrar(client, auth_headers, "oab", "765432/MG", unidade_id=UNIDADE_BH)
    client.delete(f"{BASE}/{item['id']}", headers=auth_headers)
    assert _monitor(client, auth_headers, "oab", "765432/MG", UNIDADE_BH) == []
    novo = cadastrar(client, auth_headers, "oab", "765432/MG", unidade_id=UNIDADE_BH)
    assert novo["id"] == item["id"] and novo["ativo"] is True
    # O mesmo item em outra unidade é outro monitor.
    outro = cadastrar(client, auth_headers, "oab", "765432/MG", unidade_id=UNIDADE_NL)
    assert outro["id"] != item["id"]


def test_listagem_por_valor_usa_normalizacao_do_servidor(client, auth_headers):
    from .conftest import UNIDADE_BH, UNIDADE_NL

    numero = numero_cnj_novo()
    cadastrar(client, auth_headers, "processo", numero, unidade_id=UNIDADE_BH)
    cadastrar(client, auth_headers, "oab", "4321/MG", unidade_id=UNIDADE_BH)
    mascarado = f"{numero[:7]}-{numero[7:9]}.{numero[9:13]}.{numero[13]}.{numero[14:16]}.{numero[16:]}"
    for entrada in (numero, mascarado):
        assert [i["valor"] for i in _monitor(client, auth_headers, "processo", entrada, UNIDADE_BH)] == [numero]
    assert _monitor(client, auth_headers, "processo", numero, UNIDADE_NL) == []
    for entrada in ("0004321/MG", "4.321/mg", " 4321 / MG "):
        assert [i["valor"] for i in _monitor(client, auth_headers, "oab", entrada, UNIDADE_BH)] == ["4321/MG"]
    # Entrada que o cadastro recusa não é reconhecida como monitorada.
    for tipo, entrada in (("oab", "4321/M.G"), ("oab", "4321/XX"), ("processo", numero[:-1])):
        res = client.get(BASE, headers=auth_headers, query_string={"tipo": tipo, "valor": entrada})
        assert res.status_code == 400, (tipo, entrada)


def test_retomar_nome_pode_trocar_tribunais(client, auth_headers):
    item = cadastrar(client, auth_headers, "parte", "NOME RETOMADO", tribunais=["TJMG"])
    url = f"{BASE}/{item['id']}"
    client.patch(url, headers=auth_headers, json={"ativo": False})
    res = client.patch(url, headers=auth_headers, json={"ativo": True, "tribunais": []})
    assert res.status_code == 400
    res = client.patch(url, headers=auth_headers, json={"ativo": True, "tribunais": ["trf6"]})
    assert res.status_code == 200, res.json
    [depois] = _monitor(client, auth_headers, "parte", "nome retomado", 1)
    assert depois["ativo"] is True and depois["tribunais"] == ["TRF6"]


@pytest.mark.parametrize(
    "tribunais",
    [["TRIBUNAL_INEXISTENTE"], ["T" * 40], ["TJMG", "XYZ"], [1], "TJMG;TRF6",
     [f"TRT{i}" for i in range(1, 12)], []],
)
def test_tribunais_do_monitor_so_siglas_do_djen(client, auth_headers, tribunais):
    """POST e PATCH recusam sigla desconhecida, longa, tipo errado, excesso e vazio,
    sem truncar nem trocar a lista que estava valendo."""
    item = cadastrar(client, auth_headers, "parte", "NOME TRIBUNAL VALIDO", tribunais=["TJMG"])
    res = client.post(BASE, headers=auth_headers,
                      json={"tipo": "parte", "valor": "Nome Tribunal Novo", "tribunais": tribunais})
    assert res.status_code == 400, res.json
    url = f"{BASE}/{item['id']}"
    res = client.patch(url, headers=auth_headers, json={"ativo": True, "tribunais": tribunais})
    assert res.status_code == 400, res.json
    [depois] = _monitor(client, auth_headers, "parte", "Nome Tribunal Valido", 1)
    assert depois["tribunais"] == ["TJMG"]
    assert _monitor(client, auth_headers, "parte", "Nome Tribunal Novo", 1) == []


def test_tribunais_do_monitor_aceita_as_siglas_da_tela(client, auth_headers):
    item = cadastrar(client, auth_headers, "parte", "NOME SIGLAS TELA",
                     tribunais=["tre-mg", " PJeCor ", "TJDFT", "TRT24"])
    assert item["tribunais"] == ["TRE-MG", "PJECOR", "TJDFT", "TRT24"]


@pytest.mark.parametrize("metodo", ["patch", "delete"])
def test_alterar_so_monitor_da_unidade_ativa(client, auth_headers, metodo):
    """O ID não escolhe a unidade: com outra unidade ativa, nada muda."""
    from .conftest import UNIDADE_BH, UNIDADE_NL

    item = cadastrar(client, auth_headers, "parte", "NOME DA UNIDADE A",
                     tribunais=["TJMG"], unidade_id=UNIDADE_BH)
    client.patch(f"{BASE}/{item['id']}", headers=auth_headers, json={"ativo": False})
    corpo = {"json": {"ativo": True, "tribunais": ["TRF6"]}} if metodo == "patch" else {}
    for unidade, status in ((UNIDADE_NL, 409), ("todas", 400)):
        res = getattr(client, metodo)(
            f"{BASE}/{item['id']}", headers={**auth_headers, "X-Unidade-Id": str(unidade)}, **corpo
        )
        assert res.status_code == status, res.json
    assert "outra unidade" in client.patch(
        f"{BASE}/{item['id']}", headers={**auth_headers, "X-Unidade-Id": str(UNIDADE_NL)},
        json={"ativo": True},
    ).json["error"]["message"]
    [depois] = _monitor(client, auth_headers, "parte", "Nome da Unidade A", UNIDADE_BH)
    assert depois["ativo"] is False and depois["tribunais"] == ["TJMG"]
    res = getattr(client, metodo)(
        f"{BASE}/{item['id']}", headers={**auth_headers, "X-Unidade-Id": str(UNIDADE_BH)}, **corpo
    )
    assert res.status_code == 200, res.json


def test_editar_nome_normaliza_e_preserva_estado(client, auth_headers):
    """Editar a grafia mantém id, pausa e tribunais; normaliza como a criação."""
    item = cadastrar(client, auth_headers, "parte", "NOME EDITADO ANTES", tribunais=["TJMG"])
    url = f"{BASE}/{item['id']}"
    client.patch(url, headers=auth_headers, json={"ativo": False})
    res = client.patch(url, headers=auth_headers, json={"valor": "  nome   editado depois "})
    assert res.status_code == 200, res.json
    [depois] = _monitor(client, auth_headers, "parte", "Nome Editado Depois", 1)
    assert depois["id"] == item["id"] and depois["valor"] == "NOME EDITADO DEPOIS"
    assert depois["ativo"] is False and depois["tribunais"] == ["TJMG"]
    assert _monitor(client, auth_headers, "parte", "Nome Editado Antes", 1) == []
    for valor in ("ab", 1, "x" * 151):
        assert client.patch(url, headers=auth_headers, json={"valor": valor}).status_code == 400
    oab = cadastrar(client, auth_headers, "oab", "556677/MG")
    res = client.patch(f"{BASE}/{oab['id']}", headers=auth_headers, json={"valor": "1/MG"})
    assert res.status_code == 400, res.json


def test_editar_nome_duplicado_recusa_e_removido_da_lugar(client, auth_headers):
    a = cadastrar(client, auth_headers, "parte", "NOME DUPLICADO A", tribunais=["TJMG"])
    b = cadastrar(client, auth_headers, "parte", "NOME DUPLICADO B", tribunais=["TJMG"])
    res = client.patch(f"{BASE}/{a['id']}", headers=auth_headers, json={"valor": "nome duplicado b"})
    assert res.status_code == 409, res.json
    assert res.json["error"]["message"] == "Já monitorado nesta unidade"
    assert _monitor(client, auth_headers, "parte", "NOME DUPLICADO A", 1)[0]["id"] == a["id"]
    # Removido com a grafia nova não impede: só ocupava a UNIQUE.
    client.delete(f"{BASE}/{b['id']}", headers=auth_headers)
    res = client.patch(f"{BASE}/{a['id']}", headers=auth_headers, json={"valor": "NOME DUPLICADO B"})
    assert res.status_code == 200, res.json
    [depois] = _monitor(client, auth_headers, "parte", "NOME DUPLICADO B", 1)
    assert depois["id"] == a["id"]


def test_editar_nome_so_na_unidade_ativa(client, auth_headers):
    from .conftest import UNIDADE_BH, UNIDADE_NL

    item = cadastrar(client, auth_headers, "parte", "NOME EDITAR UNIDADE",
                     tribunais=["TJMG"], unidade_id=UNIDADE_BH)
    for unidade, status in ((UNIDADE_NL, 409), ("todas", 400)):
        for corpo in ({"valor": "NOME EDITAR OUTRA"}, {"id_parte": None}):
            res = client.patch(f"{BASE}/{item['id']}", json=corpo,
                               headers={**auth_headers, "X-Unidade-Id": str(unidade)})
            assert res.status_code == status, res.json
    [depois] = _monitor(client, auth_headers, "parte", "NOME EDITAR UNIDADE", UNIDADE_BH)
    assert depois["id"] == item["id"]


def test_origem_manual_so_e_do_monitor_no_tribunal_dele(client, auth_headers, transporte):
    """Busca manual sem tribunal pelo nome monitorado só no TRF6: a publicação do
    TRT3 fica como busca manual sem monitor; a do TRF6, com o monitor."""
    item = cadastrar(client, auth_headers, "parte", "NOME ORIGEM TRIBUNAL", tribunais=["TRF6"])
    transporte.por_parte["NOME ORIGEM TRIBUNAL"] = [
        item_djen(990301, numero_cnj_novo(), tribunal="TRT3"),
        item_djen(990302, numero_cnj_novo(), tribunal="TRF6"),
    ]
    res = client.post(BASE + "/buscar", headers=auth_headers, json=dict(
        tipo="parte", valor="Nome Origem Tribunal", de="2026-11-01", ate="2026-11-20"))
    assert res.status_code == 200, res.json
    pubs = {r["id_djen"]: r["id"] for r in _linhas(p) if r["id_djen"] in (990301, 990302)}
    origens = {r["id_publicacao"]: r for r in _linhas(o) if r["id_publicacao"] in pubs.values()}
    assert origens[pubs[990301]]["id_monitor"] is None
    assert origens[pubs[990302]]["id_monitor"] == item["id"]
    assert not origens[pubs[990301]]["automatica"]
