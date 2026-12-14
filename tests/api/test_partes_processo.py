"""Cadastro de partes do processo (docs/plano-partes-processo.md, §10).

Catálogo do tenant, fonte única no atendido, documento único com ligação
automática, lado obrigatório, autorização por papel, auditoria e isolamento.
Nomes e documentos inventados.
"""

import itertools

import pytest
from flask import Flask
from sqlalchemy import select

from gestaolegal.database import session as db_session_module
from gestaolegal.database.tables import (
    atendidos,
    auditoria_cadastro,
    djen_monitoramentos,
    parte_nomes,
    partes,
    processo_partes,
    usuarios,
    usuarios_unidades,
)
from gestaolegal.utils.request_context import sem_tenant

from .conftest import (
    TENANT_OUTRO,
    UNIDADE_BH,
    UNIDADE_NL,
    criar_usuario,
    get_success_data,
    headers_para,
)
from .test_djen_api import criar_caso, djen, mascara, numero_cnj_novo  # noqa: F401

SENHA = "senha12345"
_seq = itertools.count(1)


def _unico(prefixo: str) -> str:
    return f"{prefixo} {next(_seq):04d}"


def cpf_novo() -> str:
    """CPF válido e inédito (dígitos verificadores calculados)."""
    base = f"{next(_seq) + 600000000:09d}"  # faixa própria: a do conftest é 700 milhões
    for tamanho in (9, 10):
        soma = sum(int(base[i]) * (tamanho + 1 - i) for i in range(tamanho))
        base += str(soma * 10 % 11 % 10)
    return base


def cnpj_novo() -> str:
    return f"{next(_seq) + 10000000:08d}000199"


@pytest.fixture(scope="module", autouse=True)
def _sem_sobras(app: Flask):
    tabelas = (auditoria_cadastro, parte_nomes, processo_partes, partes)
    session = db_session_module.get_session()
    try:
        with sem_tenant("teste: registros anteriores"):
            # Outros módulos apagam atendidos direto; no SQLite (sem FK) a
            # parte ligada fica órfã e grudaria no atendido com o id reaproveitado.
            orfas = select(partes.c.id).where(
                partes.c.id_atendido.is_not(None),
                partes.c.id_atendido.not_in(select(atendidos.c.id)),
            )
            for dependente in (parte_nomes, processo_partes):
                session.execute(dependente.delete().where(dependente.c.id_parte.in_(orfas)))
            session.execute(partes.delete().where(partes.c.id.in_(orfas)))
            session.commit()
            anteriores = {t.name: set(session.execute(select(t.c.id)).scalars()) for t in tabelas}
    finally:
        session.close()
    yield
    session = db_session_module.get_session()
    try:
        with sem_tenant("teste: limpeza das partes"):
            for tabela in tabelas:
                session.execute(tabela.delete().where(tabela.c.id.not_in(anteriores[tabela.name])))
            session.commit()
    finally:
        session.close()


@pytest.fixture
def papeis(client, app: Flask) -> dict[str, dict]:
    resultado = {}
    with app.app_context():
        for papel in ("orient", "estag_direito"):
            email = f"{papel}.partes@gl.com"
            uid = criar_usuario(email, SENHA, papel, f"Usuário {papel} partes")
            resultado[papel] = {"id": uid, "h": headers_para(client, email, SENHA)}
    return resultado


def atendido(client, h, **extra) -> dict:
    r = client.post(
        "/api/atendido/simplificado", json={"nome": _unico("Atendido Fictício"), **extra}, headers=h
    )
    assert r.status_code == 201, r.get_json()
    return get_success_data(r)


def conferir_parte(client, h, status=200, **corpo) -> dict:
    """Consulta do diálogo "Cadastrar parte": não grava nada."""
    corpo = {"tipo": "fisica", "nome": _unico("Adversário Fictício"), **corpo}
    r = client.post("/api/partes/conferir", json=corpo, headers=h)
    assert r.status_code == status, r.get_json()
    return r.get_json()["data"] if status == 200 else r.get_json()


def criar_parte(client, h, **corpo) -> dict:
    """Parte sem atendido: só nasce com um processo (`partes[].nova`)."""
    nova = {"tipo": "fisica", "nome": _unico("Adversário Fictício"), **corpo}
    proc = processo_sem_caso(client, h, [{"nova": nova, "lado": "adversario"}])
    [vinculo] = proc["partes"]
    return {"parte": get_success_data(client.get(f"/api/partes/{vinculo['id_parte']}", headers=h)),
            "processo": proc}


def processo_sem_caso(client, h, partes_: list[dict], status=201, **extra):
    corpo = {"especie": "Ação", "numero": mascara(numero_cnj_novo()), "partes": partes_, **extra}
    r = client.post("/api/processos", json=corpo, headers=h)
    assert r.status_code == status, r.get_json()
    return get_success_data(r) if status == 201 else r.get_json()


def _linhas(tabela, **filtro):
    session = db_session_module.get_session()
    try:
        with sem_tenant("teste: leitura"):
            stmt = select(tabela).filter_by(**filtro).order_by(tabela.c.id)
            return [dict(r) for r in session.execute(stmt).mappings()]
    finally:
        session.close()


# --- catálogo e documento único ---------------------------------------------


def test_parte_sem_atendido_nao_cria_atendido_e_documento_e_unico(client, auth_headers):
    antes = len(_linhas(atendidos))
    cpf = cpf_novo()
    assert conferir_parte(client, auth_headers, cpf=cpf) == {"candidata": None, "aviso": None}
    parte = criar_parte(client, auth_headers, cpf=cpf, obs="contrária")["parte"]
    assert parte["id_atendido"] is None and parte["cpf"] == cpf and parte["pode_editar"]
    assert len(_linhas(atendidos)) == antes  # adversário nunca vira atendido

    # Mesmo CPF (com máscara): a consulta devolve a parte existente, para reaproveitar.
    mascarado = f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"
    de_novo = conferir_parte(client, auth_headers, cpf=mascarado)
    assert de_novo["candidata"]["id_parte"] == parte["id"]
    assert de_novo["candidata"]["nome"] == parte["nome"]
    assert de_novo["aviso"]["codigo"] == "parte_existente"
    assert len(_linhas(partes, cpf=cpf)) == 1


def test_conferir_nao_grava_e_cancelar_nao_deixa_parte(client, auth_headers):
    """O diálogo só consulta; sem salvar o processo, nada fica no catálogo."""
    antes = len(_linhas(partes))
    nome = _unico("Adversário Cancelado")
    assert conferir_parte(client, auth_headers, nome=nome, cpf=cpf_novo())["candidata"] is None
    assert len(_linhas(partes)) == antes
    assert get_success_data(
        client.get("/api/partes", query_string={"q": nome}, headers=auth_headers)
    ) == []
    # A rota que gravava a parte avulsa sozinha não existe mais.
    r = client.post("/api/partes", json={"tipo": "fisica", "nome": nome}, headers=auth_headers)
    assert r.status_code == 405
    assert len(_linhas(partes)) == antes


def test_salvar_processo_cria_parte_nova_e_vinculo_com_auditoria(client, auth_headers):
    cnpj = cnpj_novo()
    nome = _unico("Empresa Fictícia")
    criada = criar_parte(client, auth_headers, tipo="juridica", nome=nome, cnpj=cnpj)
    parte, proc = criada["parte"], criada["processo"]
    assert (parte["nome"], parte["tipo"], parte["cnpj"]) == (nome, "juridica", cnpj)
    [vinculo] = _linhas(processo_partes, id_processo=proc["id"])
    assert (vinculo["id_parte"], vinculo["lado"]) == (parte["id"], "adversario")
    acoes = [(a["entidade"], a["acao"]) for a in _linhas(auditoria_cadastro, id_parte=parte["id"])]
    assert ("parte", "criar") in acoes


def test_falha_ao_salvar_processo_nao_deixa_parte_nova(client, auth_headers, auth_headers_nl):
    antes = len(_linhas(partes))
    cpf = cpf_novo()
    outra_unidade = atendido(client, auth_headers_nl)
    # A parte nova é gravada antes da recusa do segundo vínculo: tudo volta.
    erro = processo_sem_caso(client, auth_headers, [
        {"nova": {"tipo": "fisica", "nome": _unico("Adversário"), "cpf": cpf}, "lado": "adversario"},
        {"id_atendido": outra_unidade["id"], "lado": "representado"},
    ], status=400)
    assert erro["success"] is False
    assert _linhas(partes, cpf=cpf) == []
    assert len(_linhas(partes)) == antes
    # Regras do cadastro valem no salvamento: documento inválido, CPF com CNPJ, tipo.
    for nova in (
        {"tipo": "fisica", "nome": "X", "cpf": "111.111.111-11"},
        {"tipo": "fisica", "nome": "X", "cpf": cpf_novo(), "cnpj": cnpj_novo()},
        {"tipo": "outro", "nome": "X"},
        {"tipo": "fisica", "nome": ""},
    ):
        processo_sem_caso(client, auth_headers, [{"nova": nova, "lado": "adversario"}], status=400)
    # Exatamente uma origem por vínculo.
    processo_sem_caso(client, auth_headers, [
        {"nova": {"tipo": "fisica", "nome": "X"}, "id_atendido": outra_unidade["id"], "lado": "adversario"}
    ], status=400)
    assert len(_linhas(partes)) == antes


def test_documento_cadastrado_no_meio_tempo_da_409_no_salvamento(client, auth_headers):
    """Conferido livre no diálogo; outra pessoa cadastra antes do salvamento."""
    cpf = cpf_novo()
    assert conferir_parte(client, auth_headers, cpf=cpf)["candidata"] is None
    criar_parte(client, auth_headers, cpf=cpf)  # a outra pessoa
    nova = {"tipo": "fisica", "nome": _unico("Adversário Atrasado"), "cpf": cpf}
    erro = processo_sem_caso(client, auth_headers, [{"nova": nova, "lado": "adversario"}], status=409)
    assert "CPF" in erro["error"]["message"] and nova["nome"] in erro["error"]["message"]
    assert erro["error"]["details"]["field"] == "cpf"
    assert len(_linhas(partes, cpf=cpf)) == 1
    # Documento de atendido também conta.
    cpf_atendido = cpf_novo()
    atendido(client, auth_headers, cpf=cpf_atendido)
    nova = {"tipo": "fisica", "nome": _unico("Adversário"), "cpf": cpf_atendido}
    processo_sem_caso(client, auth_headers, [{"nova": nova, "lado": "adversario"}], status=409)


def test_processo_de_caso_cria_parte_nova_so_ao_salvar(client, auth_headers, auth_headers_nl):
    a = atendido(client, auth_headers)
    # Atendido de outra unidade sem documento: recusado depois da parte nova.
    recusado = {"id_atendido": atendido(client, auth_headers_nl)["id"], "lado": "representado"}
    caso = criar_caso(client, auth_headers, ids_clientes=[a["id"]])
    cpf = cpf_novo()
    nova = {"tipo": "fisica", "nome": _unico("Adversário do Caso"), "cpf": cpf}
    # Falha no salvamento: a parte nova não fica.
    r = client.post(f"/api/caso/{caso}/processos", headers=auth_headers, json={
        "especie": "Ação", "partes": [{"nova": nova, "lado": "adversario"}, recusado]})
    assert r.status_code == 400, r.get_json()
    assert _linhas(partes, cpf=cpf) == []
    # Salvar cria a parte e o vínculo.
    r = client.post(f"/api/caso/{caso}/processos", headers=auth_headers, json={
        "especie": "Ação", "partes": [{"id_atendido": a["id"], "lado": "representado"},
                                      {"nova": nova, "lado": "adversario"}]})
    assert r.status_code == 201, r.get_json()
    pid = get_success_data(r)["id"]
    [parte] = _linhas(partes, cpf=cpf)
    assert {v["id_parte"] for v in _linhas(processo_partes, id_processo=pid)} >= {parte["id"]}
    # Edição (PUT) de processo de caso com outra parte nova; recusada não grava.
    cpf2 = cpf_novo()
    nova2 = {"tipo": "fisica", "nome": _unico("Outro Adversário"), "cpf": cpf2}
    r = client.put(f"/api/processos/{pid}", headers=auth_headers, json={
        "partes": [{"nova": nova2, "lado": "adversario"}, recusado]})
    assert r.status_code == 400
    assert _linhas(partes, cpf=cpf2) == []
    r = client.put(f"/api/processos/{pid}", headers=auth_headers, json={
        "partes": [{"id_parte": parte["id"], "lado": "adversario"},
                   {"nova": nova2, "lado": "interessado"}]})
    assert r.status_code == 200, r.get_json()
    assert {p["lado"] for p in get_success_data(r)["partes"]} == {"adversario", "interessado"}
    assert len(_linhas(partes, cpf=cpf2)) == 1


def test_cpf_invalido_e_cpf_com_cnpj_recusados(client, auth_headers):
    assert conferir_parte(client, auth_headers, status=400, cpf="111.111.111-11")["error"]
    assert conferir_parte(client, auth_headers, status=400, cpf=cpf_novo(), cnpj=cnpj_novo())


def test_documento_de_atendido_de_outra_unidade_liga_e_avisa(
    client, auth_headers, auth_headers_nl
):
    cpf = cpf_novo()
    a = atendido(client, auth_headers_nl, cpf=cpf)  # atendido de Nova Lima
    criada = conferir_parte(client, auth_headers, cpf=cpf, lado="adversario")
    aviso = criada["aviso"]
    assert aviso["codigo"] == "documento_de_atendido" and aviso["id_atendido"] == a["id"]
    assert "adversário" in aviso["mensagem"]
    # O atendido só vira parte quando entra num processo: cancelar o
    # formulário depois do cadastro não deixa parte gravada (F1).
    assert criada["candidata"] == {
        "id_parte": None, "id_atendido": a["id"], "nome": a["nome"],
        "tipo": "fisica", "sem_triagem": a["sem_triagem"],
    }
    assert _linhas(partes, id_atendido=a["id"]) == []
    # Sem o documento, BH não inclui atendido de Nova Lima pelo id.
    vinculo = {"id_atendido": a["id"], "lado": "adversario"}
    processo_sem_caso(client, auth_headers, [vinculo], status=400)
    assert _linhas(partes, id_atendido=a["id"]) == []
    errado = processo_sem_caso(client, auth_headers, [{**vinculo, "documento": cpf_novo()}], status=400)
    assert errado["success"] is False
    # Com o documento do cadastro, a parte nasce junto com o vínculo.
    proc = processo_sem_caso(client, auth_headers, [{**vinculo, "documento": cpf}])
    [vinculada] = proc["partes"]
    assert vinculada["id_atendido"] == a["id"] and vinculada["lado"] == "adversario"
    # Fonte única: a parte não copia nome nem documento.
    [linha] = _linhas(partes, id_atendido=a["id"])
    assert linha["nome"] is None and linha["cpf"] is None
    assert _linhas(processo_partes, id_parte=linha["id"])
    # Unidade BH não vê a ficha de Nova Lima.
    assert vinculada["ficha_visivel"] is False
    # Agora que é parte, o mesmo documento devolve a parte existente.
    de_novo = conferir_parte(client, auth_headers, cpf=cpf, lado="adversario")
    assert de_novo["candidata"]["id_parte"] == linha["id"]


def test_cadastro_por_documento_cancelado_nao_grava_parte(client, auth_headers):
    """F1: escolher atendido pelo documento e cancelar o processo não cria parte."""
    cpf = cpf_novo()
    a = atendido(client, auth_headers, cpf=cpf)
    antes = len(_linhas(partes))
    criada = conferir_parte(client, auth_headers, cpf=cpf, lado="representado")
    assert criada["candidata"]["id_atendido"] == a["id"]
    assert criada["candidata"]["id_parte"] is None
    assert len(_linhas(partes)) == antes


def test_dois_atendidos_com_o_mesmo_cpf_dao_409_com_candidatos(
    client, auth_headers, auth_headers_nl
):
    cpf = cpf_novo()
    a1 = atendido(client, auth_headers, cpf=cpf)
    a2 = atendido(client, auth_headers_nl, cpf=cpf)  # legado: CPF repetido entre unidades
    erro = conferir_parte(client, auth_headers, status=409, cpf=cpf)
    candidatos = {c["id_atendido"] for c in erro["error"]["details"]["candidatos"]}
    assert candidatos == {a1["id"], a2["id"]}


def test_busca_por_nome_e_variacao_sem_duplicar(client, auth_headers):
    nome = _unico("Construtora Imaginária")
    parte = criar_parte(client, auth_headers, tipo="juridica", nome=nome)["parte"]
    r = client.post(f"/api/partes/{parte['id']}/nomes", json={"nome": "CI Ltda Fictícia"},
                    headers=auth_headers)
    assert r.status_code == 201, r.get_json()
    a = atendido(client, auth_headers, nome=f"{nome} Filial")
    achadas = get_success_data(client.get("/api/partes", query_string={"q": nome}, headers=auth_headers))
    assert {(c["id_parte"], c["id_atendido"]) for c in achadas} == {
        (parte["id"], None), (None, a["id"])
    }
    # Homônimos se distinguem pela unidade do atendido; parte sem atendido não tem.
    assert {c["id_atendido"]: c["unidade"] for c in achadas}[a["id"]]
    assert {c["id_parte"]: c["unidade"] for c in achadas}[parte["id"]] is None
    por_variacao = get_success_data(
        client.get("/api/partes", query_string={"q": "ci ltda ficticia"}, headers=auth_headers)
    )
    assert [c["id_parte"] for c in por_variacao] == [parte["id"]]


# --- processo: lado obrigatório, sob demanda, filtros ------------------------


def test_processo_exige_lado_e_cria_parte_do_atendido_sob_demanda(client, auth_headers):
    a = atendido(client, auth_headers)
    criada = criar_parte(client, auth_headers)
    adv = criada["parte"]
    sem_lado = processo_sem_caso(client, auth_headers, [{"id_atendido": a["id"]}], status=400)
    assert sem_lado["success"] is False
    proc = processo_sem_caso(client, auth_headers, [
        {"id_atendido": a["id"], "polo": "ativo", "lado": "representado"},
        {"id_parte": adv["id"], "polo": "passivo", "lado": "adversario"},
    ])
    vinculos = {p["nome"]: p for p in proc["partes"]}
    assert vinculos[a["nome"]]["lado"] == "representado"
    assert vinculos[a["nome"]]["id_atendido"] == a["id"]
    assert vinculos[adv["nome"]]["lado"] == "adversario"
    assert vinculos[adv["nome"]]["id_atendido"] is None
    assert all(p["origem"] == "processo" and p["pode_editar"] for p in proc["partes"])
    # Legado em dia: processo_partes.id_atendido acompanha a parte.
    linhas = {r["id_parte"]: r for r in _linhas(processo_partes, id_processo=proc["id"])}
    assert linhas[adv["id"]]["id_atendido"] is None
    assert len(_linhas(partes, id_atendido=a["id"])) == 1

    lista = get_success_data(client.get(
        "/api/processos", query_string={"parte": adv["nome"], "per_page": 100}, headers=auth_headers
    ))
    # A parte nova nasceu com o seu próprio processo (`criada`).
    assert [p["id"] for p in lista["items"]] == [proc["id"], criada["processo"]["id"]]
    assert set(lista["items"][0]["partes"]) == {a["nome"], adv["nome"]}


def test_parte_de_outro_tenant_e_invisivel(client, auth_headers, app):
    parte = criar_parte(client, auth_headers)["parte"]
    with app.app_context():
        criar_usuario("orient.outro@gl.com", SENHA, "orient", "Outro NPJ", tenant_id=TENANT_OUTRO)
    h_outro = headers_para(client, "orient.outro@gl.com", SENHA, unidade=3)
    assert client.get(f"/api/partes/{parte['id']}", headers=h_outro).status_code == 404
    r = client.post("/api/processos", headers=h_outro, json={
        "especie": "Ação", "partes": [{"id_parte": parte["id"], "lado": "adversario"}]})
    assert r.status_code == 400
    # Não deixa o usuário no outro NPJ: test_tenant_isolamento conta os de lá.
    session = db_session_module.get_session()
    try:
        with sem_tenant("teste: limpeza do usuário do outro NPJ"):
            ids = select(usuarios.c.id).where(usuarios.c.email == "orient.outro@gl.com")
            session.execute(usuarios_unidades.delete().where(usuarios_unidades.c.usuario_id.in_(ids)))
            session.execute(usuarios.delete().where(usuarios.c.email == "orient.outro@gl.com"))
            session.commit()
    finally:
        session.close()


def test_processo_de_caso_traz_atendidos_como_representados(client, auth_headers):
    a = atendido(client, auth_headers)
    caso = criar_caso(client, auth_headers, ids_clientes=[a["id"]])
    r = client.post(f"/api/caso/{caso}/processos", headers=auth_headers, json={
        "especie": "Ação", "numero": mascara(numero_cnj_novo()), "posicao_assistido": "reu"})
    assert r.status_code == 201, r.get_json()
    detalhe = get_success_data(client.get(f"/api/processos/{get_success_data(r)['id']}",
                                          headers=auth_headers))
    [parte] = detalhe["partes"]
    assert (parte["id_atendido"], parte["lado"], parte["polo"]) == (a["id"], "representado", "passivo")
    assert detalhe["atendidos_do_caso_fora"] == []

    # Adversário acrescentado pela rota geral, no processo de caso.
    adv = criar_parte(client, auth_headers)["parte"]
    r = client.put(f"/api/processos/{detalhe['id']}", headers=auth_headers, json={"partes": [
        {"id_parte": parte["id_parte"], "polo": "passivo", "lado": "representado"},
        {"id_parte": adv["id"], "polo": "ativo", "lado": "adversario"},
    ]})
    assert r.status_code == 200, r.get_json()
    assert {p["lado"] for p in get_success_data(r)["partes"]} == {"representado", "adversario"}
    auditoria = _linhas(auditoria_cadastro, entidade="processo_parte", id_entidade=detalhe["id"])
    assert [linha["acao"] for linha in auditoria] == ["definir", "definir"]


# --- edição transparente, autorização e auditoria -----------------------------


def test_orientador_edita_atendido_de_outra_unidade_com_auditoria(
    client, auth_headers_nl, papeis
):
    cpf = cpf_novo()
    a = atendido(client, auth_headers_nl, cpf=cpf, obs="Obs inicial")
    h = papeis["orient"]["h"]  # orientador de BH
    # O atendido vira parte ao entrar num processo, achado pelo documento.
    candidata = conferir_parte(client, h, cpf=cpf)["candidata"]
    proc = processo_sem_caso(client, h, [
        {"id_atendido": candidata["id_atendido"], "lado": "adversario", "documento": cpf}])
    parte = {"id": proc["partes"][0]["id_parte"]}
    r = client.put(f"/api/partes/{parte['id']}", headers=h,
                   json={"nome": "Nome Corrigido Fictício", "cnpj": None})
    assert r.status_code == 200, r.get_json()
    assert get_success_data(r)["parte"]["nome"] == "Nome Corrigido Fictício"
    [gravado] = _linhas(atendidos, id=a["id"])
    assert gravado["nome"] == "Nome Corrigido Fictício"
    assert gravado["cpf"] == f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"  # ausente: mantido
    [registro] = _linhas(auditoria_cadastro, entidade="atendido", id_entidade=a["id"])
    assert registro["origem"] == "tela_partes" and registro["id_usuario"] == papeis["orient"]["id"]
    assert registro["antes"]["nome"] == a["nome"] and registro["antes"]["cpf"] == cpf

    # A ficha do atendido continua restrita à unidade dele.
    assert client.get(f"/api/atendido/{a['id']}", headers=h).status_code == 404
    assert client.put(f"/api/atendido/{a['id']}", headers=h, json={"nome": "X"}).status_code == 404


def test_null_explicito_limpa_e_ausente_mantem(client, auth_headers):
    cpf = cpf_novo()
    parte = criar_parte(client, auth_headers, cpf=cpf, obs="Observação")["parte"]
    r = client.put(f"/api/partes/{parte['id']}", headers=auth_headers, json={"obs": None})
    assert r.status_code == 200
    dados = get_success_data(r)["parte"]
    assert dados["obs"] is None and dados["cpf"] == cpf
    r = client.put(f"/api/partes/{parte['id']}", headers=auth_headers, json={"nome": None})
    assert r.status_code == 400


def test_estagiario_so_edita_partes_dos_seus_casos(client, auth_headers, papeis):
    estag = papeis["estag_direito"]
    alheia = criar_parte(client, auth_headers)["parte"]
    # Fora dos seus casos, nem abre a parte (decisão do dono, PR #472).
    assert client.get(f"/api/partes/{alheia['id']}", headers=estag["h"]).status_code == 403
    r = client.put(f"/api/partes/{alheia['id']}", headers=estag["h"], json={"obs": "x"})
    assert r.status_code == 403

    caso = criar_caso(client, auth_headers, id_estagiario=estag["id"],
                      id_usuario_responsavel=estag["id"])
    r = client.post(f"/api/caso/{caso}/processos", headers=auth_headers, json={
        "especie": "Ação", "numero": mascara(numero_cnj_novo()),
        "partes": [{"id_parte": alheia["id"], "lado": "adversario"}]})
    assert r.status_code == 201, r.get_json()
    r = client.put(f"/api/partes/{alheia['id']}", headers=estag["h"], json={"obs": "agora pode"})
    assert r.status_code == 200, r.get_json()
    detalhe = get_success_data(client.get(f"/api/partes/{alheia['id']}", headers=estag["h"]))
    assert detalhe["pode_editar"] is True


def test_renomear_guarda_nome_antigo_como_variacao_quando_ja_ha_variacoes(client, auth_headers):
    parte = criar_parte(client, auth_headers)["parte"]
    client.post(f"/api/partes/{parte['id']}/nomes", json={"nome": "Apelido Fictício"},
                headers=auth_headers)
    r = client.put(f"/api/partes/{parte['id']}", headers=auth_headers, json={"nome": "Nome Novo Fictício"})
    assert r.status_code == 200
    nomes = {n["nome"] for n in get_success_data(r)["parte"]["nomes"]}
    assert nomes == {"Apelido Fictício", parte["nome"]}


def test_ligar_e_desvincular_preservam_lado(client, auth_headers, papeis):
    adv = criar_parte(client, auth_headers, nome=_unico("Réu Fictício"))["parte"]
    proc = processo_sem_caso(client, auth_headers, [{"id_parte": adv["id"], "lado": "adversario"}])
    cpf = cpf_novo()
    a = atendido(client, auth_headers, cpf=cpf, nome=_unico("Réu Que Procurou A DAJ"))
    r = client.post(f"/api/partes/{adv['id']}/ligar", headers=auth_headers, json={"id_atendido": a["id"]})
    assert r.status_code == 200, r.get_json()
    assert get_success_data(r)["nome"] == a["nome"]
    [vinculo] = _linhas(processo_partes, id_processo=proc["id"])
    assert (vinculo["lado"], vinculo["id_atendido"]) == ("adversario", a["id"])
    assert adv["nome"] in {n["nome"] for n in get_success_data(r)["nomes"]}

    orient = papeis["orient"]["h"]
    assert client.post(f"/api/partes/{adv['id']}/desvincular", headers=orient).status_code == 403
    r = client.post(f"/api/partes/{adv['id']}/desvincular", headers=auth_headers)
    assert r.status_code == 200, r.get_json()
    [linha] = _linhas(partes, id=adv["id"])
    assert (linha["id_atendido"], linha["nome"], linha["cpf"]) == (None, a["nome"], cpf)
    [vinculo] = _linhas(processo_partes, id_processo=proc["id"])
    assert (vinculo["lado"], vinculo["id_atendido"]) == ("adversario", None)
    assert _linhas(atendidos, id=a["id"])[0]["status"] == 1  # não inativa
    # Já desvinculada: nova tentativa é recusada.
    assert client.post(f"/api/partes/{adv['id']}/desvincular", headers=auth_headers).status_code == 400


def test_variacoes_da_parte_sem_atendido(client, auth_headers, papeis):
    adv = criar_parte(client, auth_headers, nome=_unico("Banco Fictício"))["parte"]
    url = f"/api/partes/{adv['id']}/nomes"
    r = client.post(url, json={"nome": "  BF   Sigla  "}, headers=auth_headers)
    assert r.status_code == 201, r.get_json()
    [nome] = get_success_data(r)
    assert nome["nome"] == "BF Sigla"
    # Repetida (ou igual ao próprio nome, sem caixa nem acento) é recusada.
    assert client.post(url, json={"nome": "bf sigla"}, headers=auth_headers).status_code == 400
    assert client.post(url, json={"nome": adv["nome"].upper()}, headers=auth_headers).status_code == 400
    # Estagiário fora dos casos dela não lê nem grava (decisão do dono, PR #472).
    estag = papeis["estag_direito"]["h"]
    assert client.get(url, headers=estag).status_code == 403
    assert client.post(url, json={"nome": "Outra"}, headers=estag).status_code == 403
    assert client.delete(f"{url}/{nome['id']}", headers=estag).status_code == 403
    assert client.delete(f"{url}/{nome['id']}", headers=auth_headers).status_code == 200
    assert get_success_data(client.get(url, headers=auth_headers)) == []
    acoes = [a["acao"] for a in get_success_data(
        client.get(f"/api/partes/{adv['id']}/auditoria", headers=auth_headers))]
    assert acoes[:2] == ["remover", "criar"]


def test_auditoria_so_para_admin_com_documento_inteiro(client, auth_headers, papeis):
    cpf = cpf_novo()
    parte = criar_parte(client, auth_headers, cpf=cpf)["parte"]
    assert client.get(f"/api/partes/{parte['id']}/auditoria", headers=papeis["orient"]["h"]).status_code == 403
    r = client.get(f"/api/partes/{parte['id']}/auditoria", headers=auth_headers)
    assert r.status_code == 200
    [criacao] = get_success_data(r)
    assert criacao["acao"] == "criar" and criacao["depois"]["cpf"] == cpf
    # A tela mostra quem fez, quando e por onde.
    assert criacao["autor"] and criacao["criado_em"] and criacao["origem"] == "tela_partes"


# --- variações na tela do atendido -------------------------------------------


def test_nomes_do_atendido_gravam_em_parte_nomes_criando_a_parte(client, auth_headers):
    a = atendido(client, auth_headers)
    assert get_success_data(client.get(f"/api/atendido/{a['id']}/nomes", headers=auth_headers)) == []
    r = client.post(f"/api/atendido/{a['id']}/nomes", json={"nome": "Variação Fictícia"},
                    headers=auth_headers)
    assert r.status_code == 201, r.get_json()
    [parte] = _linhas(partes, id_atendido=a["id"])
    [nome] = _linhas(parte_nomes, id_parte=parte["id"])
    assert nome["nome_normalizado"] == "variacao ficticia"
    r = client.post(f"/api/atendido/{a['id']}/nomes", json={"nome": "variacao  FICTICIA"},
                    headers=auth_headers)
    assert r.status_code == 400  # mesma chave normalizada
    r = client.delete(f"/api/atendido/{a['id']}/nomes/{nome['id']}", headers=auth_headers)
    assert r.status_code == 200
    assert _linhas(parte_nomes, id_parte=parte["id"]) == []


def test_atendido_de_outra_unidade_so_entra_depois_de_ser_parte(client, auth_headers, auth_headers_nl):
    """Atendido sem parte segue restrito à unidade (como a ficha); depois de
    virar parte, entra no catálogo do tenant (decisão 1)."""
    a = atendido(client, auth_headers_nl)
    corpo = [{"id_atendido": a["id"], "lado": "interessado"}]
    processo_sem_caso(client, auth_headers, corpo, status=400)
    processo_sem_caso(client, auth_headers_nl, corpo)  # NL o põe num processo
    proc = processo_sem_caso(client, auth_headers, corpo)
    [parte] = proc["partes"]
    assert parte["id_atendido"] == a["id"] and parte["ficha_visivel"] is False


# --- ativo e documento conforme o tipo (13/12/2026) -------------------------


def test_so_admin_inativa_e_parte_inativa_sai_do_seletor(client, auth_headers, papeis):
    nome = _unico("Inativável Fictícia")
    parte = criar_parte(client, auth_headers, nome=nome)["parte"]
    assert parte["ativo"] is True
    url = f"/api/partes/{parte['id']}"
    assert client.put(url, headers=papeis["orient"]["h"], json={"ativo": False}).status_code == 403
    assert client.put(url, headers=auth_headers, json={"ativo": "não"}).status_code == 400
    assert client.put(url, headers=auth_headers, json={"ativo": None}).status_code == 400

    r = client.put(url, headers=auth_headers, json={"ativo": False})
    assert r.status_code == 200, r.get_json()
    assert get_success_data(r)["parte"]["ativo"] is False
    busca = get_success_data(client.get(f"/api/partes?q={nome}", headers=auth_headers))
    assert [c for c in busca if c["id_parte"] == parte["id"]] == []
    lista = get_success_data(client.get(f"/api/partes/lista?q={nome}", headers=auth_headers))
    assert [p["ativo"] for p in lista["items"]] == [False]  # a lista mostra, com a chave desligada
    [registro] = _linhas(auditoria_cadastro, entidade="parte", id_entidade=parte["id"], acao="editar")
    assert registro["antes"]["ativo"] and not registro["depois"]["ativo"]

    assert client.put(url, headers=auth_headers, json={"ativo": True}).status_code == 200
    busca = get_success_data(client.get(f"/api/partes?q={nome}", headers=auth_headers))
    assert [c["id_parte"] for c in busca] == [parte["id"]]


def test_documento_conforme_o_tipo_na_criacao(client, auth_headers):
    assert conferir_parte(client, auth_headers, status=400, tipo="fisica", cnpj=cnpj_novo())
    erro = conferir_parte(client, auth_headers, status=400, tipo="juridica", cpf=cpf_novo())
    assert "CPF" in str(erro)
    assert conferir_parte(client, auth_headers, status=400, tipo="orgao_publico", cpf=cpf_novo())
    assert conferir_parte(client, auth_headers, tipo="orgao_publico", cnpj=cnpj_novo())


def test_documento_conforme_o_tipo_na_edicao_da_parte_sem_atendido(client, auth_headers):
    cpf = cpf_novo()
    parte = criar_parte(client, auth_headers, cpf=cpf)["parte"]
    url = f"/api/partes/{parte['id']}"
    # Trocar o tipo sem trocar o documento: recusado; trocando os dois, aceito.
    assert client.put(url, headers=auth_headers, json={"tipo": "juridica"}).status_code == 400
    assert client.put(url, headers=auth_headers, json={"cnpj": cnpj_novo()}).status_code == 400
    cnpj = cnpj_novo()
    r = client.put(url, headers=auth_headers, json={"tipo": "juridica", "cpf": None, "cnpj": cnpj})
    assert r.status_code == 200, r.get_json()
    dados = get_success_data(r)["parte"]
    assert (dados["tipo"], dados["cpf"], dados["cnpj"]) == ("juridica", None, cnpj)


def test_documento_conforme_o_tipo_na_parte_ligada_a_atendido(client, auth_headers):
    a = atendido(client, auth_headers, cpf=cpf_novo())
    proc = processo_sem_caso(client, auth_headers, [{"id_atendido": a["id"], "lado": "representado"}])
    url = f"/api/partes/{proc['partes'][0]['id_parte']}"
    # Os dois juntos no atendido: recusado antes de gravar.
    assert client.put(url, headers=auth_headers, json={"cnpj": cnpj_novo()}).status_code == 400
    assert client.put(url, headers=auth_headers, json={"tipo": "orgao_publico"}).status_code == 400
    [gravado] = _linhas(atendidos, id=a["id"])
    assert gravado["cnpj"] is None
    r = client.put(url, headers=auth_headers,
                   json={"tipo": "orgao_publico", "cpf": None, "cnpj": cnpj_novo()})
    assert r.status_code == 200, r.get_json()
    [gravado] = _linhas(atendidos, id=a["id"])
    assert gravado["cpf"] is None and gravado["cnpj"]


def test_cadastro_antigo_em_conflito_edita_os_demais_campos(client, auth_headers):
    """Atendido legado com CPF e CNPJ: nome e obs seguem editáveis; trocar documento, não."""
    cpf = cpf_novo()
    a = atendido(client, auth_headers, cpf=cpf)
    proc = processo_sem_caso(client, auth_headers, [{"id_atendido": a["id"], "lado": "representado"}])
    id_parte = proc["partes"][0]["id_parte"]
    session = db_session_module.get_session()
    try:
        with sem_tenant("teste: legado com CPF e CNPJ"):
            session.execute(atendidos.update().where(atendidos.c.id == a["id"])
                            .values(cnpj="11.222.333/0001-81"))
            session.execute(partes.update().where(partes.c.id == id_parte).values(tipo="juridica"))
            session.commit()
    finally:
        session.close()
    url = f"/api/partes/{id_parte}"
    r = client.put(url, headers=auth_headers, json={"nome": "Nome Corrigido Fictício", "obs": "Obs"})
    assert r.status_code == 200, r.get_json()
    # Reenviar tipo e documento iguais não é mudança: aceito.
    assert client.put(url, headers=auth_headers, json={"tipo": "juridica", "cpf": cpf}).status_code == 200
    assert client.put(url, headers=auth_headers, json={"cnpj": cnpj_novo()}).status_code == 400


# --- variações editáveis e monitoramento por variação (13/12/2026) ---------


def test_variacao_editavel_sem_espacos_e_com_auditoria(client, auth_headers, papeis):
    adv = criar_parte(client, auth_headers, nome=_unico("Banco Fictício"))["parte"]
    url = f"/api/partes/{adv['id']}/nomes"
    [nome] = get_success_data(client.post(url, json={"nome": "BF Sigla"}, headers=auth_headers))
    client.post(url, json={"nome": "BF Outra"}, headers=auth_headers)
    assert "monitor" not in nome  # DJEN desligado: a variação não fala de monitoramento
    r = client.put(f"{url}/{nome['id']}", json={"nome": "  BF   Nova "}, headers=auth_headers)
    assert r.status_code == 200, r.get_json()
    assert [n["nome"] for n in get_success_data(r)] == ["BF Nova", "BF Outra"]
    # Igual a outra variação ou ao próprio nome: recusada.
    assert client.put(f"{url}/{nome['id']}", json={"nome": "bf outra"}, headers=auth_headers).status_code == 400
    assert client.put(f"{url}/{nome['id']}", json={"nome": adv["nome"]}, headers=auth_headers).status_code == 400
    assert client.put(f"{url}/{nome['id']}", json={"nome": "  "}, headers=auth_headers).status_code == 400
    assert client.put(f"{url}/999999", json={"nome": "X Y"}, headers=auth_headers).status_code == 404
    estag = papeis["estag_direito"]["h"]
    assert client.put(f"{url}/{nome['id']}", json={"nome": "BF X"}, headers=estag).status_code == 403
    [registro] = _linhas(auditoria_cadastro, entidade="parte_nome", id_entidade=nome["id"], acao="editar")
    assert (registro["antes"], registro["depois"]) == ({"nome": "BF Sigla"}, {"nome": "BF Nova"})


def test_variacao_do_atendido_editavel(client, auth_headers):
    a = atendido(client, auth_headers)
    url = f"/api/atendido/{a['id']}/nomes"
    [nome] = get_success_data(client.post(url, json={"nome": "Sigla Fictícia"}, headers=auth_headers))
    r = client.put(f"{url}/{nome['id']}", json={"nome": "Sigla  Fictícia - SF"}, headers=auth_headers)
    assert r.status_code == 200, r.get_json()
    assert [n["nome"] for n in get_success_data(r)] == ["Sigla Fictícia - SF"]


def _monitorar(client, h, valor, **extra):
    r = client.post("/api/djen/monitoramentos", headers=h,
                    json={"tipo": "parte", "valor": valor, "tribunais": ["TJMG"], **extra})
    assert r.status_code == 201, r.get_json()


def _monitores_por_valor():
    return {m["valor"]: m for m in _linhas(djen_monitoramentos, tipo="parte")}


def test_monitor_por_nome_aparece_na_variacao_e_segue_a_edicao(client, auth_headers, djen, papeis):
    adv = criar_parte(client, auth_headers, nome=_unico("Universidade Fictícia"))["parte"]
    url = f"/api/partes/{adv['id']}/nomes"
    [nome] = get_success_data(client.post(url, json={"nome": "Univ Fictícia - UF"}, headers=auth_headers))
    assert nome["monitor"] is None
    # Monitor cadastrado antes, pela tela do DJEN, com outra caixa e espaços: é o da variação.
    r = client.post("/api/djen/monitoramentos", headers=auth_headers,
                    json={"tipo": "parte", "valor": " univ  fictícia - uf ", "tribunais": ["TRF6"]})
    assert r.status_code == 201, r.get_json()
    [nome] = get_success_data(client.get(url, headers=auth_headers))
    assert nome["monitor"]["ativo"] is True and nome["monitor"]["tribunais"] == ["TRF6"]
    assert get_success_data(client.get(url, headers=papeis["orient"]["h"]))[0]["monitor"]["ativo"]
    monitor_id = nome["monitor"]["id"]
    # Nome que o cadastro do DJEN recusaria (menos de 3 caracteres): recusa e não muda nada.
    r = client.put(f"{url}/{nome['id']}", json={"nome": "UF"}, headers=auth_headers)
    assert r.status_code == 400 and "entre 3 e 150" in str(r.get_json())
    assert get_success_data(client.get(url, headers=auth_headers))[0]["nome"] == "Univ Fictícia - UF"
    # Editar leva o monitor junto: mesma linha, mesmos tribunais, mesmo estado.
    r = client.put(f"{url}/{nome['id']}", json={"nome": " UF   Nova "}, headers=auth_headers)
    assert r.status_code == 200, r.get_json()
    [nome] = get_success_data(r)
    assert nome["nome"] == "UF Nova"
    assert nome["monitor"] == {"id": monitor_id, "valor": "UF NOVA", "ativo": True, "tribunais": ["TRF6"]}
    [registro] = _linhas(auditoria_cadastro, entidade="djen_monitoramento", id_entidade=monitor_id,
                         id_parte=adv["id"])
    assert registro["acao"] == "renomear" and registro["id_usuario"] is not None
    assert registro["antes"] == {"valor": "UNIV FICTÍCIA - UF", "unidade_id": UNIDADE_BH}
    assert registro["depois"] == {"valor": "UF NOVA", "unidade_id": UNIDADE_BH}
    # Remover continua travado enquanto o monitor está ativo.
    assert client.delete(f"{url}/{nome['id']}", headers=auth_headers).status_code == 400
    r = client.patch(f"/api/djen/monitoramentos/{monitor_id}", headers=auth_headers, json={"ativo": False})
    assert r.status_code == 200, r.get_json()
    # Pausado também segue o nome, e continua pausado.
    r = client.put(f"{url}/{nome['id']}", json={"nome": "UF Sigla"}, headers=auth_headers)
    assert r.status_code == 200, r.get_json()
    [nome] = get_success_data(r)
    assert nome["monitor"]["id"] == monitor_id and nome["monitor"]["ativo"] is False
    assert client.delete(f"{url}/{nome['id']}", headers=auth_headers).status_code == 200


def test_variacao_monitorada_so_quem_gere_o_djen_edita(client, auth_headers, djen, app):
    """Quem não gere o DJEN não vê o monitor nem muda o que ele vigia; a variação
    sem monitor continua editável, e a remoção da monitorada continua travada."""
    with app.app_context():
        criar_usuario("colab_proj.partes@gl.com", SENHA, "colab_proj", "Colaborador partes")
    colab = headers_para(client, "colab_proj.partes@gl.com", SENHA)
    adv = criar_parte(client, auth_headers, nome=_unico("Fundação Fictícia"))["parte"]
    url = f"/api/partes/{adv['id']}/nomes"
    [nome] = get_success_data(client.post(url, json={"nome": "FF Sigla"}, headers=auth_headers))
    client.post(url, json={"nome": "FF Livre"}, headers=auth_headers)
    _monitorar(client, auth_headers, "FF Sigla")
    vistos = {n["nome"]: n for n in get_success_data(client.get(url, headers=colab))}
    livre = vistos["FF Livre"]
    assert "monitor" not in vistos["FF Sigla"]  # sem PAPEIS_GESTAO, o campo não vem
    for h in (auth_headers, colab):
        r = client.delete(f"{url}/{nome['id']}", headers=h)
        assert r.status_code == 400 and "monitorada" in str(r.get_json())
    r = client.put(f"{url}/{nome['id']}", json={"nome": "FF Outra"}, headers=colab)
    assert r.status_code == 403
    assert "FF SIGLA" in _monitores_por_valor() and "FF OUTRA" not in _monitores_por_valor()
    assert "FF Sigla" in [n["nome"] for n in get_success_data(client.get(url, headers=auth_headers))]
    r = client.put(f"{url}/{livre['id']}", json={"nome": "FF Livre Nova"}, headers=colab)
    assert r.status_code == 200, r.get_json()


def test_variacao_monitorada_exige_todas_as_unidades_afetadas(
    client, auth_headers, auth_headers_nl, djen, papeis
):
    orient = papeis["orient"]["h"]  # só Belo Horizonte
    adv = criar_parte(client, auth_headers, nome=_unico("Instituto Fictício"))["parte"]
    url = f"/api/partes/{adv['id']}/nomes"
    [nome] = get_success_data(client.post(url, json={"nome": "IF Sigla"}, headers=auth_headers))
    _monitorar(client, auth_headers, "IF Sigla")
    # Em Nova Lima não há monitor desta grafia: o campo vem nulo, mas a trava vale.
    [visto] = get_success_data(client.get(url, headers=auth_headers_nl))
    assert visto["monitor"] is None
    r = client.delete(f"{url}/{nome['id']}", headers=auth_headers_nl)
    assert r.status_code == 400
    assert "Belo Horizonte" not in str(r.get_json())  # não expõe a outra unidade
    # Orientador de Belo Horizonte, monitor só em Belo Horizonte: edita.
    r = client.put(f"{url}/{nome['id']}", json={"nome": "IF Outra"}, headers=orient)
    assert r.status_code == 200, r.get_json()
    # Com monitor também em Nova Lima, onde ele não tem vínculo: 403 sem gravar nada.
    _monitorar(client, auth_headers, "IF Outra", unidade_id=UNIDADE_NL)
    r = client.put(f"{url}/{nome['id']}", json={"nome": "IF Terceira"}, headers=orient)
    assert r.status_code == 403 and "Nova Lima" not in str(r.get_json())
    assert sorted(m["unidade_id"] for m in _linhas(djen_monitoramentos, valor="IF OUTRA")) == [
        UNIDADE_BH, UNIDADE_NL]
    # Admin opera em todas as unidades do tenant, inclusive a partir de Nova Lima.
    r = client.put(f"{url}/{nome['id']}", json={"nome": "IF Terceira"}, headers=auth_headers_nl)
    assert r.status_code == 200, r.get_json()
    assert sorted(m["unidade_id"] for m in _linhas(djen_monitoramentos, valor="IF TERCEIRA")) == [
        UNIDADE_BH, UNIDADE_NL]
    assert len(_linhas(auditoria_cadastro, entidade="djen_monitoramento", id_parte=adv["id"],
                       acao="renomear")) == 3


def test_variacao_monitorada_do_atendido_segue_a_edicao(client, auth_headers, djen, app):
    with app.app_context():
        criar_usuario("colab_proj.partes@gl.com", SENHA, "colab_proj", "Colaborador partes")
    colab = headers_para(client, "colab_proj.partes@gl.com", SENHA)
    a = atendido(client, auth_headers)
    url = f"/api/atendido/{a['id']}/nomes"
    [nome] = get_success_data(client.post(url, json={"nome": "Sigla Monitorada"}, headers=auth_headers))
    _monitorar(client, auth_headers, "Sigla Monitorada")
    assert client.put(f"{url}/{nome['id']}", json={"nome": "Sigla X"}, headers=colab).status_code == 403
    r = client.put(f"{url}/{nome['id']}", json={"nome": "Sigla Nova"}, headers=auth_headers)
    assert r.status_code == 200, r.get_json()
    assert get_success_data(r)[0]["monitor"]["valor"] == "SIGLA NOVA"
    [registro] = _linhas(auditoria_cadastro, entidade="djen_monitoramento", origem="tela_atendido")
    assert registro["id_entidade"] == get_success_data(r)[0]["monitor"]["id"]
    assert client.delete(f"{url}/{nome['id']}", headers=auth_headers).status_code == 400


def test_variacao_monitorada_compartilhada_nao_move_o_monitor(client, auth_headers, djen):
    """Duas partes com a mesma variação usam o mesmo monitor: editar uma não pode
    deixar a outra sem vigilância."""
    p = criar_parte(client, auth_headers, nome=_unico("Associação Fictícia"))["parte"]
    q = criar_parte(client, auth_headers, nome=_unico("Sociedade Fictícia"))["parte"]
    [nome_p] = get_success_data(client.post(f"/api/partes/{p['id']}/nomes", json={"nome": "Auditoria Compartilhada"},
                                            headers=auth_headers))
    client.post(f"/api/partes/{q['id']}/nomes", json={"nome": "auditória  compartilhada"}, headers=auth_headers)
    _monitorar(client, auth_headers, "Auditoria Compartilhada")
    r = client.put(f"/api/partes/{p['id']}/nomes/{nome_p['id']}", json={"nome": "Auditoria Nova"},
                   headers=auth_headers)
    assert r.status_code == 409 and "Outra variação" in str(r.get_json())
    assert "AUDITORIA COMPARTILHADA" in _monitores_por_valor() and "AUDITORIA NOVA" not in _monitores_por_valor()
    assert get_success_data(client.get(f"/api/partes/{p['id']}/nomes", headers=auth_headers))[0]["nome"] == (
        "Auditoria Compartilhada")
    # Sem monitor, a variação compartilhada se edita normalmente.
    client.delete(f"/api/djen/monitoramentos/{_monitores_por_valor()['AUDITORIA COMPARTILHADA']['id']}",
                  headers=auth_headers)
    r = client.put(f"/api/partes/{p['id']}/nomes/{nome_p['id']}", json={"nome": "Auditoria Nova"},
                   headers=auth_headers)
    assert r.status_code == 200, r.get_json()


def test_variacao_monitorada_nao_duplica_monitor_da_grafia_nova(client, auth_headers, djen):
    adv = criar_parte(client, auth_headers, nome=_unico("Companhia Fictícia"))["parte"]
    url = f"/api/partes/{adv['id']}/nomes"
    [nome] = get_success_data(client.post(url, json={"nome": "CF Sigla"}, headers=auth_headers))
    _monitorar(client, auth_headers, "CF Sigla")
    _monitorar(client, auth_headers, "CF Outra", tribunais=["TRF6"])
    monitores = _monitores_por_valor()
    # A grafia nova já tem monitor próprio na unidade: recusa e não muda nada.
    r = client.put(f"{url}/{nome['id']}", json={"nome": "cf  outra"}, headers=auth_headers)
    assert r.status_code == 409 and "monitoramento próprio" in str(r.get_json())
    [nome] = get_success_data(client.get(url, headers=auth_headers))
    assert nome["nome"] == "CF Sigla" and nome["monitor"]["id"] == monitores["CF SIGLA"]["id"]
    assert _monitores_por_valor() == monitores
    # Monitor removido da grafia nova não conta: dá lugar ao que segue a variação,
    # e a exclusão física fica na auditoria com o estado anterior.
    removido = monitores["CF OUTRA"]["id"]
    client.delete(f"/api/djen/monitoramentos/{removido}", headers=auth_headers)
    r = client.put(f"{url}/{nome['id']}", json={"nome": "CF Outra"}, headers=auth_headers)
    assert r.status_code == 200, r.get_json()
    [nome] = get_success_data(r)
    assert nome["monitor"]["id"] == monitores["CF SIGLA"]["id"] and nome["monitor"]["ativo"] is True
    assert [m["id"] for m in _linhas(djen_monitoramentos, tipo="parte", valor="CF OUTRA")] == [
        monitores["CF SIGLA"]["id"]
    ]
    [apagado] = _linhas(auditoria_cadastro, entidade="djen_monitoramento", acao="apagar_removido",
                        id_parte=adv["id"])
    assert apagado["id_entidade"] == removido
    assert apagado["antes"]["tribunais"] == ["TRF6"] and apagado["antes"]["removido"] is True
    assert apagado["depois"] == {"substituido_por": monitores["CF SIGLA"]["id"]}


def test_variacao_monitorada_revalida_na_escrita(client, auth_headers, djen, monkeypatch):
    """Simula o que outra requisição mudaria entre a leitura e a escrita: a
    escrita condicionada recusa com 409 e nada fica gravado."""
    from gestaolegal.repositories.djen_monitoramento_repository import DjenMonitoramentoRepository

    adv = criar_parte(client, auth_headers, nome=_unico("Cooperativa Fictícia"))["parte"]
    url = f"/api/partes/{adv['id']}/nomes"
    [nome] = get_success_data(client.post(url, json={"nome": "CO Sigla"}, headers=auth_headers))
    _monitorar(client, auth_headers, "CO Sigla")
    _monitorar(client, auth_headers, "CO Outra")
    monitores = _monitores_por_valor()
    original = DjenMonitoramentoRepository.grafia_nas_unidades

    # 1) Destino lido como removido, mas reativado por outra requisição: não apaga.
    def lido_como_removido(self, valor, unidades):
        return [{**o, "removido": True} for o in original(self, valor, unidades)]

    monkeypatch.setattr(DjenMonitoramentoRepository, "grafia_nas_unidades", lido_como_removido)
    r = client.put(f"{url}/{nome['id']}", json={"nome": "CO Outra"}, headers=auth_headers)
    assert r.status_code == 409, r.get_json()
    assert _monitores_por_valor() == monitores

    # 2) Destino criado depois da leitura: a UNIQUE vira 409, com rollback.
    monkeypatch.setattr(DjenMonitoramentoRepository, "grafia_nas_unidades", lambda *a: [])
    r = client.put(f"{url}/{nome['id']}", json={"nome": "CO Outra"}, headers=auth_headers)
    assert r.status_code == 409, r.get_json()
    assert _monitores_por_valor() == monitores
    assert get_success_data(client.get(url, headers=auth_headers))[0]["nome"] == "CO Sigla"
    assert not _linhas(auditoria_cadastro, entidade="djen_monitoramento", id_parte=adv["id"])
