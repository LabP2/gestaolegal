# ruff: noqa: F811
"""Sugestão de relevância do DJEN (docs/plano-djen-sugestao-relevancia.md).

Dados sintéticos: textos, nomes e números inventados.
"""

import json
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import func, insert, select, update

from gestaolegal.database.session import get_session
from gestaolegal.database.tables import (
    djen_classificacao_historico,
    djen_comunicacoes,
    djen_monitoramentos,
    djen_publicacao_origens,
    djen_sugestao_modelos,
    djen_sugestao_treinos,
    djen_sugestoes,
)
from gestaolegal.repositories.djen_acervo_repository import DjenAcervoRepository
from gestaolegal.services import djen_sugestao_service as svc
from gestaolegal.services.djen_sugestao_service import DjenSugestaoService
from gestaolegal.utils.request_context import contexto_tenant
from scripts import processar_djen_modelos as worker

from .conftest import TENANT_DAJ, UNIDADE_BH, UNIDADE_NL, get_success_data
from .test_djen_api import djen  # noqa: F401
from .test_partes_processo import papeis  # noqa: F401

NOME = "Fulana de Tal Ficticia"
POSITIVO = "intimacao audiencia conciliacao assistida prazo contestacao pensao alimenticia"
NEGATIVO = "licitacao pregao fornecedor contrato aditivo empenho tomada precos"


def cnj(n):
    return f"{n:020d}"


class Banco:
    """Atalho para gravar no tenant da DAJ dentro de um contexto de request."""

    def __init__(self, app):
        self.app = app

    def __enter__(self):
        self._ctx = self.app.test_request_context()
        self._ctx.__enter__()
        self._tenant = contexto_tenant(TENANT_DAJ)
        self._tenant.__enter__()
        return get_session()

    def __exit__(self, *exc):
        get_session().commit()
        self._tenant.__exit__(*exc)
        self._ctx.__exit__(*exc)


def publicar(sessao, id_djen, processo, texto, unidade=UNIDADE_BH, data=date(2026, 11, 1), destinatario=NOME,
             via="nome", estimada=False):
    acervo = DjenAcervoRepository()
    pid = acervo.guardar(dict(
        id_djen=id_djen, numero_processo=cnj(processo), data_disponibilizacao=data, texto_plano=texto,
        destinatarios=[{"nome": destinatario, "polo": "A"}], sigla_tribunal="TJMG", capturada_em=datetime.now(),
        ativo=True,
    ))
    acervo.dar_acesso(pid, unidade, "parte")
    if via:
        sessao.execute(insert(djen_publicacao_origens).values(
            id_publicacao=pid, tipo=via, valor=NOME if via == "nome" else ("123456MG" if via == "oab" else cnj(processo)),
            automatica=True, estimada=estimada, registrada_em=datetime.now(), unidade_id=unidade, tenant_id=TENANT_DAJ,
        ))
    return pid


def decidir(sessao, pid, rotulo, origem, unidade=UNIDADE_BH):
    situacao = "vinculada" if rotulo == "relevante" else "descartada"
    sessao.execute(insert(djen_comunicacoes).values(
        id_publicacao=pid, situacao=situacao, unidade_id=unidade, tenant_id=TENANT_DAJ,
    ))
    DjenAcervoRepository().classificar(pid, rotulo, origem, None)


def monitorar(sessao, unidade=UNIDADE_BH):
    sessao.execute(insert(djen_monitoramentos).values(
        tipo="parte", valor=NOME.upper(), tribunais=["TJMG"], criado_em=datetime.now(),
        unidade_id=unidade, tenant_id=TENANT_DAJ,
    ))


def semear_suficiente(app, processos=40, por_processo=6, base=700000):
    """Processos pares interessam, ímpares não; 1 em 6 por OAB automática.

    Datas crescentes por processo: o teste por data tem processos novos das duas classes.
    """
    with Banco(app) as sessao:
        monitorar(sessao)
        for k in range(processos):
            relevante = k % 2 == 0
            for j in range(por_processo):
                i = k * por_processo + j
                texto = f"{POSITIVO if relevante else NEGATIVO} ref{i} lote{k}"
                automatico = relevante and j == 0
                pid = publicar(sessao, base + i, k + 1, texto, data=date(2026, 6, 1) + timedelta(days=k),
                               via="oab" if automatico else "nome")
                origem = "vinculo_automatico" if automatico else ("busca_parte" if relevante else "descarte")
                decidir(sessao, pid, "relevante" if relevante else "irrelevante", origem)


def treinar_api(client, headers):
    r = client.post("/api/djen/sugestao/treinar", headers=headers, json={})
    assert r.status_code == 202, r.json
    return get_success_data(r)


def executar_fila(app):
    """Treina o próximo da fila no próprio processo e pontua até acabar."""
    with Banco(app):
        item = DjenSugestaoService().proximo_na_fila()
        treino = dict(item) if item else None
    if treino:
        worker.executar_item(app, TENANT_DAJ, treino["unidade_id"], treino["id"], treino["token"])
    while worker.executar_item(app, TENANT_DAJ, UNIDADE_BH):
        pass
    return treino


def situacao(client, headers):
    r = client.get("/api/djen/sugestao", headers=headers)
    assert r.status_code == 200, r.json
    return r


def acervo(client, headers, **filtros):
    r = client.get("/api/djen/acervo", headers=headers, query_string={"per_page": 100, **filtros})
    assert r.status_code == 200, r.json
    return get_success_data(r)


def contar(app, tabela):
    with Banco(app) as sessao:
        return sessao.execute(select(func.count()).select_from(tabela).where(tabela.c.tenant_id == TENANT_DAJ)).scalar_one()


# --- regras puras -----------------------------------------------------------


def _linha(i, rotulo="relevante", origem="busca_parte", texto=None, processo=None, destinatario=NOME):
    return dict(
        id=i, texto_plano=texto if texto is not None else f"texto {i}", numero_processo=cnj(processo or i),
        data_disponibilizacao=date(2026, 11, 1), destinatarios=[{"nome": destinatario}],
        rotulo=rotulo, origem=origem, rotulado_em=None,
    )


def test_regras_de_rotulo_e_elegibilidade():
    retrato = dict(
        monitores=[dict(id=1, valor="  fulana DE tal fictícia ")],
        rotulos=[
            _linha(1),  # nome, exata
            _linha(2, origem="classificacao"),  # tela antiga: fora
            _linha(3, texto="   "),  # sem texto
            _linha(4, rotulo="irrelevante", origem="descarte"),  # só processo, cita o nome
            _linha(5, rotulo="relevante", origem="vinculo_manual"),  # só processo, cita o nome
            _linha(6, rotulo="irrelevante", origem="descarte", destinatario="Outra Pessoa"),  # processo sem o nome
            _linha(7, origem="vinculo_automatico"),  # OAB estimada ("contém")
            _linha(8, texto="texto 1", processo=99),  # texto idêntico ao 1 noutro processo
            _linha(9),  # sem origem nenhuma
        ],
        origens={
            1: [dict(tipo="nome", estimada=False)],
            2: [dict(tipo="nome", estimada=False)],
            3: [dict(tipo="nome", estimada=False)],
            4: [dict(tipo="processo", estimada=False)],
            5: [dict(tipo="processo", estimada=False)],
            6: [dict(tipo="processo", estimada=False)],
            7: [dict(tipo="oab", estimada=True)],
            8: [dict(tipo="nome", estimada=False)],
        },
    )
    exemplos, excluidos, _ = svc.preparar_exemplos(retrato)
    por_id = {x["id"]: x for x in exemplos}
    assert set(por_id) == {1, 4, 5, 7}
    assert por_id[4]["via"] == por_id[5]["via"] == "processo_cita_nome"  # simétrico nas duas classes
    assert (por_id[1]["exatidao"], por_id[7]["exatidao"]) == ("exata", "estimada")
    assert (por_id[1]["humana"], por_id[7]["humana"]) == (True, False)
    assert excluidos == dict(rotulo_tela_antiga=1, sem_texto=1, processo_sem_nome_monitorado=1,
                             texto_repetido=1, sem_origem=1)


def test_um_processo_nao_passa_de_dez_por_cento_e_so_perde_automaticos():
    rotulos = [_linha(i, processo=1 + (i % 20)) for i in range(100)]
    # Processo 500: 30 automáticos e 5 humanos.
    rotulos += [_linha(1000 + i, origem="vinculo_automatico", processo=500) for i in range(30)]
    rotulos += [_linha(2000 + i, processo=500) for i in range(5)]
    origens = {x["id"]: [dict(tipo="nome", estimada=False)] for x in rotulos}
    exemplos, excluidos, fatias = svc.preparar_exemplos(dict(monitores=[], rotulos=rotulos, origens=origens))
    do_500 = [x for x in exemplos if x["grupo"] == cnj(500)]
    assert len(do_500) == int(135 * svc.FATIA_MAXIMA)
    assert sum(x["humana"] for x in do_500) == 5
    assert excluidos["limite_por_processo"] == 35 - len(do_500)
    assert fatias["maior_processo_antes"] > fatias["maior_processo_depois"]
    # Determinístico: mesma entrada, mesma amostra.
    de_novo, _, _ = svc.preparar_exemplos(dict(monitores=[], rotulos=rotulos, origens=origens))
    assert [x["id"] for x in de_novo] == [x["id"] for x in exemplos]


def test_artefato_json_pontua_igual_ao_pipeline():
    textos = [f"{POSITIVO} {i}" for i in range(30)] + [f"{NEGATIVO} {i}" for i in range(30)]
    y = [1] * 30 + [0] * 30
    modelo = svc.pipeline().fit(textos, y)
    artefato = json.loads(json.dumps(svc.artefato_de(modelo)))  # só JSON, nada de pickle
    novos = ["audiencia de conciliacao marcada", "pregao eletronico do fornecedor", "palavra inedita"]
    esperado = modelo.predict_proba(novos)[:, 1]
    assert svc.pontuar(artefato, novos) == pytest.approx(list(esperado), abs=1e-9)
    # Mesma base, mesmo modelo; o vocabulário vem só dos textos de treino.
    assert svc.artefato_de(svc.pipeline().fit(textos, y)) == artefato
    assert "inedita" not in artefato["vocabulario"]


# --- fila, treino e métricas -----------------------------------------------


def test_insuficiente_mostra_o_que_falta_e_nao_reenfileira(app, client, auth_headers, djen):
    with Banco(app) as sessao:
        for i in range(30):
            pid = publicar(sessao, 600000 + i, i + 1, f"{POSITIVO} {i}")
            decidir(sessao, pid, "relevante", "busca_parte")
    faltam = {f["chave"] for f in get_success_data(situacao(client, auth_headers))["faltam"]}
    assert {"exemplos", "nao_interessa", "humanos_nao_interessa"} <= faltam
    treinar_api(client, auth_headers)
    executar_fila(app)
    dados = get_success_data(situacao(client, auth_headers))
    [ultimo] = dados["treinos"]
    assert ultimo["status"] == "insuficiente" and ultimo["etapa"] == "Exemplos insuficientes"
    assert ultimo["metricas"]["insuficiente"]["faltam"]
    assert dados["modelo"] is None and dados["treino_ativo"] is None
    assert contar(app, djen_sugestao_modelos) == 0
    # O gatilho automático não entra em laço depois do insuficiente.
    with Banco(app):
        assert DjenSugestaoService().avaliar_gatilho(UNIDADE_BH) is None


def test_treino_completo_metricas_e_resposta_sem_manifesto(app, client, auth_headers, djen):
    semear_suficiente(app)
    assert get_success_data(situacao(client, auth_headers))["faltam"] == []
    pedido = treinar_api(client, auth_headers)
    assert "token" not in pedido and "manifesto" not in pedido
    # Um treino por unidade: o segundo pedido é recusado.
    r = client.post("/api/djen/sugestao/treinar", headers=auth_headers, json={})
    assert r.status_code == 409, r.json
    executar_fila(app)

    r = situacao(client, auth_headers)
    assert "manifesto" not in r.get_data(as_text=True) and "token" not in r.get_data(as_text=True)
    dados = get_success_data(r)
    assert dados["modelo"] and dados["treino_ativo"] is None
    metricas = dados["modelo"]["metricas"]
    cont = metricas["contagens"]
    assert cont["exemplos"] == 240 and cont["processos"] == 40
    avaliacao = metricas["avaliacao"]
    automaticos = 20  # um por processo par
    # Nota principal: só decisões de pessoas, por nome/OAB.
    assert avaliacao["principal"]["n"] == 240 - automaticos
    assert avaliacao["automatico"]["n"] == automaticos
    assert avaliacao["por_origem"]["vinculo_automatico"]["n"] == automaticos
    assert avaliacao["por_via"]["oab"]["n"] == automaticos
    ref = avaliacao["referencia_sempre_interessa"]
    assert ref["precisao"]["de"] == avaliacao["principal"]["n"]
    assert metricas["por_data"]["disponivel"] is True, metricas["por_data"]
    assert metricas["por_data"]["teste"] >= 40
    assert avaliacao["principal"]["precisao"]["acertos"] == avaliacao["principal"]["precisao"]["de"]
    # Manifesto interno: cada exemplo com a dobra; processos não se repartem entre dobras.
    with Banco(app) as sessao:
        manifesto = sessao.execute(select(djen_sugestao_treinos.c.manifesto).where(djen_sugestao_treinos.c.tenant_id == TENANT_DAJ)).scalar_one()
    dobras = {}
    for x in manifesto["exemplos"]:
        dobras.setdefault(x["grupo"], set()).add(x["dobra"])
    assert all(len(v) == 1 for v in dobras.values())
    assert manifesto["versoes"]["scikit_learn"]


def test_inferencia_selo_filtro_ordem_e_texto_alterado(app, client, auth_headers, auth_headers_nl, djen):
    semear_suficiente(app)
    with Banco(app) as sessao:
        boa = publicar(sessao, 1, 9001, f"{POSITIVO} nova", data=date(2026, 12, 1))
        ruim = publicar(sessao, 2, 9002, f"{NEGATIVO} nova", data=date(2026, 12, 2))
        vazia = publicar(sessao, 3, 9003, "", data=date(2026, 12, 3))
        # Decidida em Nova Lima: em BH não recebe sugestão.
        alheia = publicar(sessao, 4, 9004, f"{POSITIVO} alheia", data=date(2026, 12, 4))
        DjenAcervoRepository().dar_acesso(alheia, UNIDADE_NL, "parte")
        decidir(sessao, alheia, "irrelevante", "descarte", unidade=UNIDADE_NL)
    # Sem modelo: filtro e ordem ignorados, item sem selo.
    pagina = acervo(client, auth_headers, sugestao="interessa", ordem="sugestao")
    assert pagina["sugestao"] == {"ativa": False, "atualizando": False}
    assert "sugestao" not in pagina["items"][0]
    assert pagina["total"] == 244

    treinar_api(client, auth_headers)
    executar_fila(app)
    pagina = acervo(client, auth_headers)
    assert pagina["sugestao"] == {"ativa": True, "atualizando": False}
    selo = {x["id"]: x["sugestao"] for x in pagina["items"]}
    assert (selo[boa], selo[ruim], selo[vazia], selo[alheia]) == ("interessa", "nao_interessa", None, None)
    # Decididas nunca recebem sugestão gravada.
    with Banco(app) as sessao:
        pontuadas = set(sessao.execute(select(djen_sugestoes.c.id_publicacao).where(djen_sugestoes.c.tenant_id == TENANT_DAJ)).scalars())
    assert pontuadas == {boa, ruim, vazia}

    ids = lambda **f: [x["id"] for x in acervo(client, auth_headers, **f)["items"]]  # noqa: E731
    assert ids(sugestao="interessa") == [boa]
    assert ids(sugestao="nao_interessa") == [ruim]
    sem = acervo(client, auth_headers, sugestao="sem")
    assert sem["total"] == 244 - 2 and vazia in {x["id"] for x in sem["items"]}
    assert ids(ordem="sugestao")[:2] == [boa, ruim]
    r = client.get("/api/djen/acervo", headers=auth_headers, query_string={"sugestao": "talvez"})
    assert r.status_code == 400
    # Outra unidade, sem modelo próprio: nada de sugestão.
    assert acervo(client, auth_headers_nl)["sugestao"]["ativa"] is False

    # Texto alterado na recaptura: a sugestão some até o worker refazer.
    with Banco(app):
        DjenAcervoRepository().guardar(dict(id_djen=1, numero_processo=cnj(9001), data_disponibilizacao=date(2026, 12, 1), texto_plano=f"{NEGATIVO} trocado"))
    assert {x["id"]: x["sugestao"] for x in acervo(client, auth_headers)["items"]}[boa] is None
    assert acervo(client, auth_headers)["sugestao"]["atualizando"] is True
    executar_fila(app)
    assert {x["id"]: x["sugestao"] for x in acervo(client, auth_headers)["items"]}[boa] == "nao_interessa"

    # Decidir a publicação tira o selo.
    with Banco(app) as sessao:
        decidir(sessao, ruim, "irrelevante", "descarte")
    assert {x["id"]: x["sugestao"] for x in acervo(client, auth_headers)["items"]}[ruim] is None


def test_upsert_nao_rebaixa_sugestao_de_modelo_mais_novo(app, djen):
    with Banco(app) as sessao:
        pid = publicar(sessao, 5, 9005, POSITIVO)
        for mid in (1, 2):
            sessao.execute(insert(djen_sugestao_treinos).values(
                id=mid, token=str(mid), motivo="manual", status="concluido", etapa="Concluído", logs=[],
                solicitado_em=datetime.now(), unidade_id=UNIDADE_BH, tenant_id=TENANT_DAJ))
            sessao.execute(insert(djen_sugestao_modelos).values(
                id=mid, treino_id=mid, criado_em=datetime.now(), artefato={}, metricas={}, unidade_id=UNIDADE_BH, tenant_id=TENANT_DAJ))
    with Banco(app):
        repo = DjenSugestaoService()
        repo.gravar_sugestoes(UNIDADE_BH, 2, [dict(id_publicacao=pid, score=0.9, texto_hash="b")])
        repo.gravar_sugestoes(UNIDADE_BH, 1, [dict(id_publicacao=pid, score=0.1, texto_hash="a")])
    with Banco(app) as sessao:
        assert sessao.execute(select(djen_sugestoes.c.modelo_id, djen_sugestoes.c.score).where(djen_sugestoes.c.tenant_id == TENANT_DAJ)).one() == (2, 0.9)


def test_fencing_expiracao_e_fila_liberada(app, djen):
    with Banco(app):
        servico = DjenSugestaoService()
        tid = servico.solicitar(UNIDADE_BH, "manual")
        token = servico.treino(tid)["token"]
        assert servico.assumir(tid, "outro-token") is False
        assert servico.assumir(tid, token) is True
        assert servico.assumir(tid, token) is False  # já executando
        with pytest.raises(Exception):
            servico.registrar_etapa(tid, "outro-token", "x", 1, "x")
    with Banco(app) as sessao:
        sessao.execute(update(djen_sugestao_treinos).where(djen_sugestao_treinos.c.tenant_id == TENANT_DAJ).values(iniciado_em=datetime.now() - timedelta(minutes=16)))
    with Banco(app):
        servico = DjenSugestaoService()
        assert servico.expirar() == 1
        treino = servico.treino(tid)
        assert treino["status"] == "erro" and treino["ativo"] is None
        # A execução antiga não escreve mais nada.
        with pytest.raises(Exception):
            servico.registrar_etapa(tid, token, "x", 1, "x")
        assert servico.finalizar(tid, token, "erro", "x") is False
        # A unidade aceita novo pedido.
        assert servico.solicitar(UNIDADE_BH, "manual") != tid


def test_gatilho_conta_cem_decisoes_distintas(app, djen):
    with Banco(app) as sessao:
        sessao.execute(insert(djen_sugestao_treinos).values(
            token="t", ativo=None, motivo="manual", status="concluido", etapa="Concluído", solicitado_em=datetime.now(),
            corte_historico_id=0, logs=[], unidade_id=UNIDADE_BH, tenant_id=TENANT_DAJ))
        pids = [publicar(sessao, 10 + i, 9100 + i, f"{POSITIVO} {i}") for i in range(svc.N_RETREINO)]
        for pid in pids[:-1]:
            decidir(sessao, pid, "relevante", "busca_parte")
        # A mesma publicação decidida duas vezes conta uma.
        DjenAcervoRepository().classificar(pids[0], "irrelevante", "descarte", None)
    with Banco(app):
        servico = DjenSugestaoService()
        assert servico.decisoes_humanas_desde(UNIDADE_BH, 0) == svc.N_RETREINO - 1
    with Banco(app) as sessao:
        decidir(sessao, pids[-1], "relevante", "busca_parte")
        historico = sessao.execute(select(func.count()).select_from(djen_classificacao_historico).where(djen_classificacao_historico.c.tenant_id == TENANT_DAJ)).scalar_one()
    assert historico == svc.N_RETREINO + 1
    with Banco(app):
        servico = DjenSugestaoService()
        assert servico.decisoes_humanas_desde(UNIDADE_BH, 0) == svc.N_RETREINO
        # Faltam exemplos para os mínimos: o gatilho espera mesmo com 100 decisões.
        assert servico.avaliar_gatilho(UNIDADE_BH) is None


def test_worker_treina_a_fila_e_pontua(app, client, auth_headers, djen, monkeypatch):
    semear_suficiente(app)
    with Banco(app) as sessao:
        nova = publicar(sessao, 6, 9006, f"{POSITIVO} nova")
    chamadas = []

    def executar(comando, check, timeout):
        args = dict(zip(comando[3::2], comando[4::2]))
        chamadas.append((args.get("--treino") is not None, timeout))
        worker.executar_item(app, int(args["--tenant"]), int(args["--unidade"]),
                             int(args["--treino"]) if "--treino" in args else None, args.get("--token"))

    # Sem treino anterior e com os mínimos: o gatilho enfileira e o worker treina.
    worker.ciclo(app, executar=executar)
    assert chamadas == [(True, 600)]
    [treino] = get_success_data(situacao(client, auth_headers))["treinos"]
    assert treino["motivo"] == "automatico" and treino["status"] == "concluido"
    worker.ciclo(app, executar=executar)
    assert chamadas[1:] == [(False, 60)]
    assert {x["id"]: x["sugestao"] for x in acervo(client, auth_headers)["items"]}[nova] == "interessa"
    # Sem decisões novas, nada mais acontece.
    worker.ciclo(app, executar=executar)
    assert len(chamadas) == 2


def test_permissoes_e_unidade(client, auth_headers, papeis, djen):
    for metodo, url in (("get", "/api/djen/sugestao"), ("post", "/api/djen/sugestao/treinar")):
        r = getattr(client, metodo)(url, headers=papeis["estag_direito"]["h"])
        assert r.status_code == 403, r.json
    todas = {**auth_headers, "X-Unidade-Id": "todas"}
    assert client.post("/api/djen/sugestao/treinar", headers=todas, json={}).status_code == 400
    assert client.get("/api/djen/sugestao", headers=papeis["orient"]["h"]).status_code == 200
