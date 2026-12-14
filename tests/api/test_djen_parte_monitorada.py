"""Nome monitorado no DJEN ligado à parte pela variação (`parte_nomes`): a
sugestão na importação e a coluna "Parte" da aba Monitorados."""

# ruff: noqa: F811

from sqlalchemy import insert, update

from gestaolegal.database import session as db
from gestaolegal.database.tables import djen_publicacao_origens, parte_nomes, partes
from gestaolegal.utils.request_context import contexto_tenant, sem_tenant
from gestaolegal.utils.tempo import agora_utc
from gestaolegal.utils.texto import normalizar_chave

from .conftest import TENANT_OUTRO, get_success_data
from .djen_fixtures import item_djen
from .test_djen_api import djen, numero_cnj_novo, transporte  # noqa: F401
from .test_partes_processo import _unico, criar_parte, papeis  # noqa: F401

BASE = "/api/djen/monitoramentos"


def _variacao(client, h, id_parte, nome):
    r = client.post(f"/api/partes/{id_parte}/nomes", json={"nome": nome}, headers=h)
    assert r.status_code == 201, r.get_json()


def _capturar(client, h, transporte, grafia, id_djen):
    transporte.por_parte[grafia] = [item_djen(id_djen, numero_cnj_novo())]
    r = client.post(BASE + "/buscar", headers=h, json=dict(
        tipo="parte", valor=grafia, tribunais=["TJMG"], de="2026-11-01", ate="2026-11-20"))
    assert r.status_code == 200, r.get_json()


def _item(client, h, id_djen):
    dados = get_success_data(client.get("/api/djen/acervo", headers=h, query_string={"per_page": 100}))
    return next(i for i in dados["items"] if i["id_djen"] == id_djen)


def test_sugere_a_parte_da_grafia_monitorada_com_homonimos_e_estimada(
    client, auth_headers, djen, transporte
):
    orgao = criar_parte(client, auth_headers, tipo="orgao_publico", nome=_unico("Município Fictício"))["parte"]
    grafia = _unico("MUNICIPIO FICTICIO SIGLA").upper()
    _variacao(client, auth_headers, orgao["id"], grafia.title())
    # Outro tenant com a mesma variação: invisível.
    session = db.get_session()
    with contexto_tenant(TENANT_OUTRO):
        outra = session.execute(insert(partes).values(
            tipo="fisica", nome="Parte Outro NPJ", criado_em=agora_utc(), tenant_id=TENANT_OUTRO)).lastrowid
        session.execute(insert(parte_nomes).values(
            id_parte=outra, nome=grafia, nome_normalizado=normalizar_chave(grafia), tenant_id=TENANT_OUTRO))
        session.commit()
    _capturar(client, auth_headers, transporte, grafia, 991001)
    item = _item(client, auth_headers, 991001)
    assert item["partes_sugeridas"] == [
        {"id_parte": orgao["id"], "id_atendido": None, "nome": orgao["nome"], "estimada": False}
    ]
    # Homônimos: as duas partes com a grafia, sem escolher entre elas.
    homonima = criar_parte(client, auth_headers, nome=_unico("Pessoa Fictícia"))["parte"]
    _variacao(client, auth_headers, homonima["id"], grafia)
    item = _item(client, auth_headers, 991001)
    assert {p["id_parte"] for p in item["partes_sugeridas"]} == {orgao["id"], homonima["id"]}
    # Origem deduzida para o acervo antigo: a sugestão vem marcada como estimada.
    with sem_tenant("teste: origem estimada"):
        session.execute(update(djen_publicacao_origens).values(estimada=True))
        session.commit()
    assert all(p["estimada"] for p in _item(client, auth_headers, 991001)["partes_sugeridas"])
    # Grafia sem parte: nenhuma sugestão pela origem.
    _capturar(client, auth_headers, transporte, _unico("NOME SEM PARTE").upper(), 991002)
    assert _item(client, auth_headers, 991002)["partes_sugeridas"] == []


def test_monitorados_mostram_a_parte_e_associar_grava_a_variacao(
    client, auth_headers, djen, papeis
):
    grafia = _unico("BANCO FICTICIO SA").upper()
    r = client.post(BASE, headers=auth_headers, json={"tipo": "parte", "valor": grafia, "tribunais": ["TJMG"]})
    assert r.status_code == 201, r.get_json()

    def monitor():
        dados = get_success_data(client.get(BASE, headers=auth_headers, query_string={"tipo": "parte", "per_page": 100}))
        return next(m for m in dados["items"] if m["valor"] == grafia)

    assert monitor()["partes"] == []
    banco = criar_parte(client, auth_headers, tipo="juridica", nome=_unico("Banco Fictício"))["parte"]
    # Associar usa a rota das variações da parte, com as permissões dela.
    url = f"/api/partes/{banco['id']}/nomes"
    assert client.post(url, json={"nome": grafia}, headers=papeis["estag_direito"]["h"]).status_code == 403
    _variacao(client, auth_headers, banco["id"], grafia)
    assert monitor()["partes"] == [{"id_parte": banco["id"], "nome": banco["nome"]}]
    # Monitor de OAB não ganha a coluna.
    r = client.post(BASE, headers=auth_headers, json={"tipo": "oab", "valor": "654321/MG"})
    assert r.status_code == 201, r.get_json()
    oabs = get_success_data(client.get(BASE, headers=auth_headers, query_string={"tipo": "oab"}))["items"]
    assert all("partes" not in m for m in oabs)
