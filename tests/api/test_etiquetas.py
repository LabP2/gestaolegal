"""Etiquetas de processo: catálogo do NPJ, vínculo n-n e filtro da lista."""

import pytest
from flask import Flask

from gestaolegal.database import session as db_session_module
from gestaolegal.database.tables import etiquetas, processo_etiquetas
from gestaolegal.utils.request_context import sem_tenant
from gestaolegal.utils.texto import normalizar_chave

from .conftest import (
    TENANT_OUTRO,
    UNIDADE_OUTRO,
    criar_usuario,
    get_success_data,
    headers_para,
)
from .test_tenant_isolamento import OUTRO_EMAIL, OUTRO_SENHA
from .test_processos_avulsos import (  # noqa: F401  (fixtures)
    _sem_sobras,
    _unico,
    cenario_lista,
    ids,
    listar,
    papeis,
    parte,
    processo_sem_caso,
)


@pytest.fixture(scope="module", autouse=True)
def _sem_etiquetas(app: Flask):
    yield
    session = db_session_module.get_session()
    try:
        with sem_tenant("teste: limpeza das etiquetas"):
            session.execute(processo_etiquetas.delete())
            session.execute(etiquetas.delete())
            session.commit()
    finally:
        session.close()


def criar(client, h, nome, **extra) -> dict:
    r = client.post("/api/etiquetas", json={"nome": nome, **extra}, headers=h)
    assert r.status_code == 201, r.get_json()
    return get_success_data(r)


def catalogo(client, h) -> dict[int, dict]:
    r = client.get("/api/etiquetas", headers=h)
    assert r.status_code == 200, r.get_json()
    return {e["id"]: e for e in get_success_data(r)}


def aplicar(client, h, processo_id, ids_etiquetas):
    return client.put(
        f"/api/processos/{processo_id}/etiquetas", json={"etiquetas": ids_etiquetas}, headers=h
    )


def test_normalizar_chave():
    assert normalizar_chave("  Ação   Trabalhista ") == normalizar_chave("ACAO trabalhista")
    assert normalizar_chave("Cobrança") == "cobranca"


class TestCatalogo:
    def test_duplicado_ignora_acento_e_caixa(self, client, auth_headers):
        base = _unico("Ação Revisional")
        e = criar(client, auth_headers, f"  {base}  ", cor="azul")
        assert e["nome"] == base and e["cor"] == "azul"
        variante = normalizar_chave(base).upper()
        r = client.post("/api/etiquetas", json={"nome": variante}, headers=auth_headers)
        assert r.status_code == 400
        assert base in r.get_json()["error"]["message"]

    @pytest.mark.parametrize("corpo", [{"nome": ""}, {"nome": "  "}, {}, {"nome": "x" * 51},
                                       {"nome": "Ok", "cor": "dourado"}])
    def test_validacao(self, client, auth_headers, corpo):
        assert client.post("/api/etiquetas", json=corpo, headers=auth_headers).status_code == 400

    def test_renomear_e_cor(self, client, auth_headers):
        a = criar(client, auth_headers, _unico("Família"))
        b = criar(client, auth_headers, _unico("Sucessões"))
        url = f"/api/etiquetas/{a['id']}"
        r = client.put(url, json={"nome": b["nome"].lower()}, headers=auth_headers)
        assert r.status_code == 400
        # Mudar só a caixa do próprio nome é permitido.
        r = client.put(url, json={"nome": a["nome"].upper(), "cor": "verde"}, headers=auth_headers)
        assert r.status_code == 200
        assert get_success_data(r)["nome"] == a["nome"].upper()
        assert get_success_data(r)["cor"] == "verde"
        assert client.put("/api/etiquetas/999999", json={"nome": "X"}, headers=auth_headers).status_code == 404

    def test_apagar_remove_vinculos(self, client, auth_headers):
        e = criar(client, auth_headers, _unico("Temporária"))
        p = processo_sem_caso(client, auth_headers, [parte(client, auth_headers)["id"]])
        assert aplicar(client, auth_headers, p["id"], [e["id"]]).status_code == 200
        assert catalogo(client, auth_headers)[e["id"]]["total_processos"] == 1
        assert client.delete(f"/api/etiquetas/{e['id']}", headers=auth_headers).status_code == 200
        assert e["id"] not in catalogo(client, auth_headers)
        detalhe = get_success_data(client.get(f"/api/processos/{p['id']}", headers=auth_headers))
        assert detalhe["etiquetas"] == []

    def test_unir(self, client, auth_headers):
        destino = criar(client, auth_headers, _unico("Trabalhista"))
        origem = criar(client, auth_headers, _unico("Trabalho"))
        outra = criar(client, auth_headers, _unico("CLT"))
        h = auth_headers
        p1 = processo_sem_caso(client, h, [parte(client, h)["id"]])
        p2 = processo_sem_caso(client, h, [parte(client, h)["id"]])
        aplicar(client, h, p1["id"], [destino["id"], origem["id"]])
        aplicar(client, h, p2["id"], [origem["id"], outra["id"]])
        r = client.post(
            f"/api/etiquetas/{destino['id']}/unir",
            json={"origens": [origem["id"], outra["id"], destino["id"]]},
            headers=h,
        )
        assert r.status_code == 200, r.get_json()
        cat = catalogo(client, h)
        assert origem["id"] not in cat and outra["id"] not in cat
        assert cat[destino["id"]]["total_processos"] == 2
        for p in (p1, p2):
            d = get_success_data(client.get(f"/api/processos/{p['id']}", headers=h))
            assert [e["id"] for e in d["etiquetas"]] == [destino["id"]]

    def test_unir_validacao(self, client, auth_headers):
        e = criar(client, auth_headers, _unico("Sozinha"))
        url = f"/api/etiquetas/{e['id']}/unir"
        assert client.post(url, json={"origens": [e["id"]]}, headers=auth_headers).status_code == 400
        assert client.post(url, json={"origens": [999999]}, headers=auth_headers).status_code == 400
        assert client.post(url, json={"origens": "1"}, headers=auth_headers).status_code == 400

    @pytest.mark.parametrize("papel", ["estag_direito", "colab_ext", "colab_proj"])
    def test_so_admin_prof_orient_gerenciam(self, client, auth_headers, papeis, papel):
        e = criar(client, auth_headers, _unico("Protegida"))
        h = papeis[papel]["h"]
        assert client.get("/api/etiquetas", headers=h).status_code == 200
        assert client.post("/api/etiquetas", json={"nome": _unico("Nova")}, headers=h).status_code == 403
        assert client.put(f"/api/etiquetas/{e['id']}", json={"nome": "X"}, headers=h).status_code == 403
        assert client.delete(f"/api/etiquetas/{e['id']}", headers=h).status_code == 403
        r = client.post(f"/api/etiquetas/{e['id']}/unir", json={"origens": []}, headers=h)
        assert r.status_code == 403

    @pytest.mark.parametrize("papel", ["prof", "orient"])
    def test_prof_e_orient_criam(self, client, papeis, papel):
        criar(client, papeis[papel]["h"], _unico(f"Do {papel}"))


class TestProcesso:
    def test_lista_filtra_por_qualquer_etiqueta(self, client, auth_headers, cenario_lista):
        h = auth_headers
        a = criar(client, h, _unico("Filtro A"))
        b = criar(client, h, _unico("Filtro B"))
        c = criar(client, h, _unico("Filtro C"))
        sem, estag, alheio = cenario_lista["sem"], cenario_lista["estag"], cenario_lista["alheio"]
        assert aplicar(client, h, sem["id"], [a["id"], b["id"]]).status_code == 200
        assert aplicar(client, h, estag["id"], [b["id"]]).status_code == 200
        assert aplicar(client, h, alheio["id"], [c["id"]]).status_code == 200

        assert ids(listar(client, h, etiquetas=str(a["id"]))) == {sem["id"]}
        assert ids(listar(client, h, etiquetas=f"{a['id']},{c['id']}")) == {sem["id"], alheio["id"]}
        lista = listar(client, h, etiquetas=str(b["id"]))
        assert ids(lista) == {sem["id"], estag["id"]}
        por_id = {p["id"]: p for p in lista["items"]}
        assert [e["nome"] for e in por_id[sem["id"]]["etiquetas"]] == sorted(
            [a["nome"], b["nome"]], key=normalizar_chave
        )
        assert client.get("/api/processos?etiquetas=x", headers=h).status_code == 400

    def test_estagiario_aplica_existente_no_proprio_caso(
        self, client, auth_headers, papeis, cenario_lista
    ):
        e = criar(client, auth_headers, _unico("Do estagiário"))
        h = papeis["estag_direito"]["h"]
        r = aplicar(client, h, cenario_lista["estag"]["id"], [e["id"]])
        assert r.status_code == 200, r.get_json()
        assert [x["id"] for x in get_success_data(r)] == [e["id"]]
        # Processo de caso alheio: não existe para ele.
        assert aplicar(client, h, cenario_lista["alheio"]["id"], [e["id"]]).status_code == 404
        # Remover todas.
        assert get_success_data(aplicar(client, h, cenario_lista["estag"]["id"], [])) == []

    def test_etiqueta_inexistente_ou_de_outro_npj(self, client, auth_headers, cenario_lista):
        # Mesma conta de test_tenant_isolamento.py, que confere a lista de
        # usuários do outro NPJ: uma conta a mais quebraria aquele teste.
        email, senha = OUTRO_EMAIL, OUTRO_SENHA
        criar_usuario(email, senha, "admin", "Admin Outro NPJ", tenant_id=TENANT_OUTRO)
        h_outro = headers_para(client, email, senha, unidade=UNIDADE_OUTRO)
        de_outro = criar(client, h_outro, _unico("Do outro NPJ"))
        assert de_outro["id"] not in catalogo(client, auth_headers)
        # Unicidade é por NPJ: o mesmo nome cabe nos dois.
        criar(client, auth_headers, de_outro["nome"])
        pid = cenario_lista["sem"]["id"]
        for corpo in ([de_outro["id"]], [999999], "1", [True]):
            assert aplicar(client, auth_headers, pid, corpo).status_code == 400
        # E o outro NPJ não alcança o processo daqui.
        assert aplicar(client, h_outro, pid, [de_outro["id"]]).status_code == 404
