"""Sugestões exatas e importação explícita sem parte, sem consultas externas."""

# ruff: noqa: F811

import pytest
from sqlalchemy import func, insert, select, update
from gestaolegal.database.session import get_session
from gestaolegal.database.tables import (
    atendidos,
    parte_nomes,
    partes,
    processo_partes,
    processos,
)
from gestaolegal.utils.tempo import agora_utc
from gestaolegal.utils.request_context import contexto_tenant, sem_tenant
from .conftest import (
    TENANT_DAJ,
    TENANT_OUTRO,
    UNIDADE_OUTRO,
    UNIDADE_BH,
    UNIDADE_NL,
    get_success_data,
)
from .test_djen_exemplos import buscar, lote, djen, transporte  # noqa: F401
from .djen_fixtures import item_djen
from .test_djen_api import numero_cnj_novo


def test_sugestoes_nomes_variacoes_homonimos_e_unidade(client, auth_headers, lote):
    session = get_session()
    with contexto_tenant(TENANT_DAJ):
        ids = []
        for nome, unidade, status in [
            ("  FULANA DE TAL FICTICIA  ", UNIDADE_BH, 1),
            ("Outra grafia", UNIDADE_BH, 1),
            ("Fulana de Tal Fictícia", UNIDADE_NL, 1),
            ("Fulana de Tal Fictícia", UNIDADE_BH, 0),
            ("Fulana de Tal", UNIDADE_BH, 1),
        ]:
            ids.append(
                session.execute(
                    insert(atendidos).values(
                        nome=nome,
                        unidade_id=unidade,
                        tenant_id=TENANT_DAJ,
                        status=status,
                        sem_triagem=True,
                    )
                ).lastrowid
            )
        # Variação do nome: agora em `parte_nomes`, na parte do atendido.
        parte = session.execute(
            insert(partes).values(
                tipo="fisica", id_atendido=ids[1], criado_em=agora_utc(), tenant_id=TENANT_DAJ
            )
        ).lastrowid
        session.execute(
            insert(parte_nomes).values(
                id_parte=parte,
                nome="Fulana de Tal Fictícia",
                nome_normalizado="fulana de tal ficticia",
                tenant_id=TENANT_DAJ,
            )
        )
        session.commit()
    with contexto_tenant(TENANT_OUTRO):
        session.execute(
            insert(atendidos).values(
                nome="Fulana de Tal Fictícia",
                unidade_id=UNIDADE_OUTRO,
                tenant_id=TENANT_OUTRO,
                status=1,
                sem_triagem=True,
            )
        )
        session.commit()
    resposta = client.get("/api/djen/acervo", headers=auth_headers)
    assert resposta.status_code == 200, resposta.json
    for item in get_success_data(resposta)["items"]:
        assert "Fulana de Tal Fictícia" in item["partes"]
        assert {a["id"] for a in item["atendidos_sugeridos"]} == set(ids[:2])
    with contexto_tenant(TENANT_DAJ):
        session.execute(
            update(atendidos)
            .where(atendidos.c.tenant_id == TENANT_DAJ, atendidos.c.id.in_(ids))
            .values(status=0)
        )
        session.commit()


def test_importar_sem_parte_cria_processo_e_reimportar_nao_duplica(
    client, auth_headers, lote
):
    corpo = {"ids": [91002], "sem_parte": True, "contexto_ids": []}
    resposta = client.post(
        "/api/djen/busca-parte/importar", headers=auth_headers, json=corpo
    )
    assert resposta.status_code == 200, resposta.json
    [pid] = get_success_data(resposta)["processos_criados"]
    detalhe = get_success_data(
        client.get(f"/api/processos/{pid}", headers=auth_headers)
    )
    assert detalhe["partes"] == [] and detalhe["id_caso"] is None
    assert detalhe["total_publicacoes"] == 1
    repetida = client.post(
        "/api/djen/busca-parte/importar", headers=auth_headers, json=corpo
    )
    assert repetida.status_code == 200, repetida.json
    assert get_success_data(repetida)["processos_criados"] == []


def test_filtro_multiplos_tribunais_no_acervo_e_operacao(client, auth_headers, lote):
    from gestaolegal.database.tables import djen_publicacoes

    with contexto_tenant(TENANT_DAJ):
        session = get_session()
        session.execute(update(djen_publicacoes).where(
            djen_publicacoes.c.tenant_id == TENANT_DAJ,
            djen_publicacoes.c.id_djen == 91002,
        ).values(sigla_tribunal="TRT3"))
        session.commit()
    resposta = client.post('/api/djen/busca-parte/importar', headers=auth_headers,
                          json={'ids': [91001, 91002], 'sem_parte': True, 'contexto_ids': []})
    assert resposta.status_code == 200, resposta.json
    for rota in ['/api/djen/acervo', '/api/djen/publicacoes']:
        for query, esperado in [
            ('tribunal=TJMG', {91001}),
            ('tribunal=TRT3', {91002}),
            ('tribunal=TJMG&tribunal=TRT3', {91001, 91002}),
            ('tribunal=TJMG,TRT3', {91001, 91002}),
            ('tribunal=TRF6', set()),
            ('tribunal=', {91001, 91002}),
        ]:
            r = client.get(f'{rota}?{query}', headers=auth_headers)
            assert r.status_code == 200, r.json
            itens = get_success_data(r)['items']
            assert len(itens) == len(esperado)
            assert {item['sigla_tribunal'] for item in itens} == {
                {91001: 'TJMG', 91002: 'TRT3'}[id_djen] for id_djen in esperado
            }


def test_polo_filtra_a_mesma_parte_no_acervo_e_operacao(client, auth_headers, lote):
    from sqlalchemy import select
    from gestaolegal.database.tables import djen_publicacoes

    with contexto_tenant(TENANT_DAJ):
        session = get_session()
        for id_djen, polo in [(91001, 'A'), (91002, 'P')]:
            session.execute(update(djen_publicacoes).where(
                djen_publicacoes.c.tenant_id == TENANT_DAJ,
                djen_publicacoes.c.id_djen == id_djen,
            ).values(destinatarios=[{'nome': 'UFMG', 'polo': polo},
                                    {'nome': 'Outra parte', 'polo': 'P' if polo == 'A' else 'A'}]))
        session.commit()
        numeros = dict(session.execute(select(djen_publicacoes.c.id_djen, djen_publicacoes.c.numero_processo).where(
            djen_publicacoes.c.tenant_id == TENANT_DAJ,
            djen_publicacoes.c.id_djen.in_([91001, 91002]),
        )).all())
    r = client.post('/api/djen/busca-parte/importar', headers=auth_headers,
                    json={'ids': [91001, 91002], 'sem_parte': True, 'contexto_ids': []})
    assert r.status_code == 200, r.json
    for rota in ['/api/djen/acervo', '/api/djen/publicacoes']:
        for query, ids in [
            ('nome_parte=UFMG&polo=A', [91001]),
            ('nome_parte=UFMG&polo=P', [91002]),
            ('nome_parte=Outra&polo=P', [91001]),
            ('nome_parte=UFMG', [91001, 91002]),
            ('polo=A', [91001, 91002]),
        ]:
            r = client.get(f'{rota}?{query}', headers=auth_headers)
            assert r.status_code == 200, r.json
            assert {i['numero_processo'] for i in get_success_data(r)['items']} == {numeros[i] for i in ids}
        assert client.get(f'{rota}?polo=X', headers=auth_headers).status_code == 400


# --- parte escolhida nos modais de importação --------------------------------


def _importar(client, h, **corpo):
    return client.post(
        "/api/djen/busca-parte/importar",
        headers=h,
        json={"ids": [91002], "contexto_ids": [], **corpo},
    )


def test_parte_nova_nasce_na_importacao_com_variacao_e_uma_so_vez(client, auth_headers, lote):
    nova = {"tipo": "orgao_publico", "nome": "Órgão Fictício de Teste"}
    variacao = "ORGAO FICTICIO DE TESTE - OFT - BH"
    # 91001 é de processo já cadastrado: nada a criar, a parte não nasce.
    r = _importar(client, auth_headers, ids=[91001], parte_nova=nova, variacoes=[variacao], lado="representado")
    assert r.status_code == 200, r.json
    assert get_success_data(r)["id_parte"] is None
    assert get_success_data(client.get("/api/partes?q=Órgão Fictício", headers=auth_headers)) == []

    r = _importar(client, auth_headers, parte_nova=nova, variacoes=[variacao], lado="representado")
    assert r.status_code == 200, r.json
    dados = get_success_data(r)
    [pid] = dados["processos_criados"]
    parte = get_success_data(client.get(f"/api/partes/{dados['id_parte']}", headers=auth_headers))
    assert parte["id_atendido"] is None and parte["tipo"] == "orgao_publico"
    assert [n["nome"] for n in parte["nomes"]] == [variacao]
    # A variação acha a parte na busca do seletor.
    achadas = get_success_data(client.get("/api/partes?q=OFT - BH", headers=auth_headers))
    assert [c["id_parte"] for c in achadas] == [parte["id"]]
    detalhe = get_success_data(client.get(f"/api/processos/{pid}", headers=auth_headers))
    assert [(p["id_parte"], p["lado"]) for p in detalhe["partes"]] == [
        (parte["id"], "representado")
    ]


def test_parte_nova_invalida_ou_com_outra_parte_e_recusada(client, auth_headers, lote):
    nova = {"tipo": "juridica", "nome": "Empresa Fictícia Ltda"}
    for corpo in [
        {"parte_nova": {**nova, "tipo": "outro"}, "lado": "representado"},
        {"parte_nova": nova, "id_parte": 1, "lado": "representado"},
        {"parte_nova": nova, "variacoes": ["x" * 151], "lado": "representado"},
        {"parte_nova": nova, "variacoes": "Solta", "lado": "representado"},
        {"parte_nova": nova, "variacoes": [f"V{i}" for i in range(21)], "lado": "representado"},
        {"sem_parte": True, "variacoes": ["Solta"]},
        {"parte_nova": nova},
        # Uma parte tem CPF ou CNPJ, nunca os dois.
        {"parte_nova": {**nova, "cpf": "52998224725", "cnpj": "11222333000181"}, "lado": "representado"},
    ]:
        assert _importar(client, auth_headers, **corpo).status_code == 400, corpo
    assert get_success_data(client.get("/api/partes?q=Empresa Fictícia", headers=auth_headers)) == []


def test_variacao_igual_ao_nome_nao_duplica(client, auth_headers, lote):
    r = _importar(
        client, auth_headers, lado="representado",
        parte_nova={"tipo": "juridica", "nome": "Empresa Fictícia Ltda"},
        variacoes=["  EMPRESA  FICTICIA LTDA ", "Empresa Ficticia - EF", "EMPRESA FICTÍCIA - EF"],
    )
    assert r.status_code == 200, r.json
    id_parte = get_success_data(r)["id_parte"]
    nomes = get_success_data(client.get(f"/api/partes/{id_parte}", headers=auth_headers))["nomes"]
    # Igual ao nome não entra; grafias equivalentes entre si entram uma vez.
    assert [n["nome"] for n in nomes] == ["Empresa Ficticia - EF"]


def test_importar_recusa_parte_de_outro_tenant_e_atendido_de_outra_unidade(
    client, auth_headers, lote
):
    session = get_session()
    with contexto_tenant(TENANT_OUTRO):
        alheia = session.execute(
            insert(partes).values(
                tipo="orgao_publico", nome="Órgão Alheio Fictício",
                criado_em=agora_utc(), tenant_id=TENANT_OUTRO,
            )
        ).lastrowid
        session.commit()
    with contexto_tenant(TENANT_DAJ):
        de_nl = session.execute(
            insert(atendidos).values(
                nome="Atendida de Nova Lima Fictícia", unidade_id=UNIDADE_NL,
                tenant_id=TENANT_DAJ, status=1, sem_triagem=True,
            )
        ).lastrowid
        session.commit()
    assert get_success_data(
        client.get("/api/partes?q=Órgão Alheio", headers=auth_headers)
    ) == []
    r = _importar(client, auth_headers, id_parte=alheia, lado="representado")
    assert r.status_code == 400 and r.json["error"]["details"]["field"] == "id_parte", r.json
    r = _importar(client, auth_headers, id_atendido=de_nl, lado="representado")
    assert r.status_code == 400 and r.json["error"]["details"]["field"] == "id_atendido", r.json
    with contexto_tenant(TENANT_DAJ):
        propria = session.execute(
            insert(partes).values(
                tipo="orgao_publico", nome="Órgão Próprio Fictício",
                criado_em=agora_utc(), tenant_id=TENANT_DAJ,
            )
        ).lastrowid
        session.commit()
    r = _importar(client, auth_headers, id_parte=propria, lado="representado")
    assert r.status_code == 200, r.json
    [pid] = get_success_data(r)["processos_criados"]
    detalhe = get_success_data(client.get(f"/api/processos/{pid}", headers=auth_headers))
    assert [p["id_parte"] for p in detalhe["partes"]] == [propria]
    with contexto_tenant(TENANT_OUTRO):
        session.execute(
            partes.delete().where(partes.c.tenant_id == TENANT_OUTRO, partes.c.id == alheia)
        )
        session.commit()
    with contexto_tenant(TENANT_DAJ):
        session.execute(
            update(atendidos)
            .where(atendidos.c.tenant_id == TENANT_DAJ, atendidos.c.id == de_nl)
            .values(status=0)
        )
        session.commit()


def test_publicacao_de_processo_existente_importa_sem_parte(client, auth_headers, lote):
    # 91001 foi capturada antes do cadastro do processo: o acervo sabe pelo número.
    itens = get_success_data(client.get("/api/djen/acervo", headers=auth_headers))["items"]
    assert {i["id_djen"]: (i["processo_cadastrado"], i["id_processo"]) for i in itens} == {
        91001: (True, None),
        91002: (False, None),
    }
    # 91001 é de processo já cadastrado: o lote manda sem parte e sem `sem_parte`.
    r = client.post(
        "/api/djen/busca-parte/importar", headers=auth_headers,
        json={"ids": [91001], "contexto_ids": []},
    )
    assert r.status_code == 200, r.json
    assert get_success_data(r)["processos_criados"] == []


@pytest.fixture
def lote_novos(client, auth_headers, djen, transporte):
    """Três publicações de três processos que ainda não existem."""
    transporte.por_parte["Parte Teste"] = [item_djen(93000 + i, numero_cnj_novo()) for i in range(3)]
    assert buscar(client, auth_headers).status_code == 200


def _partes_com_nome(nome):
    with sem_tenant("teste: conferir partes"):
        session = get_session()
        ids = [r.id for r in session.execute(select(partes.c.id).where(partes.c.nome == nome))]
        nomes = session.execute(
            select(parte_nomes.c.nome).where(parte_nomes.c.id_parte.in_(ids))
        ).scalars().all()
        vinculos = session.execute(
            select(processo_partes.c.id_processo).where(processo_partes.c.id_parte.in_(ids))
        ).scalars().all()
    return ids, list(nomes), list(vinculos)


def test_parte_nova_uma_vez_para_varios_processos_novos(client, auth_headers, lote_novos):
    nome = "Autarquia Fictícia Múltipla"
    r = _importar(
        client, auth_headers, ids=[93000, 93001, 93002], lado="representado",
        parte_nova={"tipo": "orgao_publico", "nome": nome},
        variacoes=["AUTARQUIA FICTICIA - AF", "AF - AUTARQUIA"],
    )
    assert r.status_code == 200, r.json
    dados = get_success_data(r)
    assert len(dados["processos_criados"]) == 3
    ids, nomes, vinculos = _partes_com_nome(nome)
    assert ids == [dados["id_parte"]]
    assert sorted(nomes) == ["AF - AUTARQUIA", "AUTARQUIA FICTICIA - AF"]
    assert sorted(vinculos) == sorted(dados["processos_criados"])


def test_falha_depois_de_criar_parte_desfaz_tudo(client, auth_headers, lote_novos, monkeypatch):
    from gestaolegal.exceptions import ValidationException
    from gestaolegal.services.processo_service import ProcessoService

    original = ProcessoService.criar_sem_caso
    chamadas = []

    def falha_no_segundo(self, *args, **kwargs):
        chamadas.append(1)
        if len(chamadas) == 2:  # parte, variação e o primeiro processo já gravados
            raise ValidationException("Falha simulada", field="ids")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(ProcessoService, "criar_sem_caso", falha_no_segundo)
    with sem_tenant("teste: processos antes"):
        antes = get_session().execute(select(func.count()).select_from(processos)).scalar()
    nome = "Autarquia Fictícia Desfeita"
    r = _importar(
        client, auth_headers, ids=[93000, 93001, 93002], lado="representado",
        parte_nova={"tipo": "orgao_publico", "nome": nome}, variacoes=["AUTARQUIA DESFEITA"],
    )
    assert r.status_code == 400, r.json
    assert len(chamadas) == 2
    assert _partes_com_nome(nome) == ([], [], [])
    with sem_tenant("teste: processos depois"):
        session = get_session()
        assert session.execute(select(func.count()).select_from(processos)).scalar() == antes
        assert session.execute(
            select(func.count()).select_from(parte_nomes).where(
                parte_nomes.c.nome == "AUTARQUIA DESFEITA"
            )
        ).scalar() == 0
