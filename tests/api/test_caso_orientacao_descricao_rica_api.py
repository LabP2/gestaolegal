"""Descrição em texto rico do caso e da orientação jurídica (gestaolegal/utils/texto_rico.py)."""

from typing import Any

import pytest
from flask.testing import FlaskClient
from sqlalchemy import update

from gestaolegal.database.session import get_session
from gestaolegal.database.tables import casos, orientacao_juridica
from gestaolegal.utils import texto_rico
from gestaolegal.utils.request_context import sem_tenant
from tests.api.conftest import get_success_data

MALICIOSO = (
    '<p onclick="x()">Fatos <strong>graves</strong> <em>e</em> <u>sublinhados</u>'
    '<script>alert(1)</script><span style="color:red">cor</span></p>'
    '<h1>Título grande</h1><h3>Subtítulo</h3>'
    '<ul><li>um</li></ul><ol><li>dois</li></ol><blockquote><p>citação</p></blockquote>'
    '<img src="x" onerror="alert(1)"><iframe src="https://x"></iframe>'
    '<p><a href="javascript:alert(1)">ruim</a> <a href="https://exemplo.org" onclick="y">bom</a>'
    ' <a href="mailto:a@b.org">mail</a></p>'
)
ESPERADO = (
    "<p>Fatos <strong>graves</strong> <em>e</em> <u>sublinhados</u>cor</p>"
    "Título grande<h3>Subtítulo</h3>"
    "<ul><li>um</li></ul><ol><li>dois</li></ol><blockquote><p>citação</p></blockquote>"
    '<p><a target="_blank" rel="noopener noreferrer nofollow">ruim</a> '
    '<a href="https://exemplo.org" target="_blank" rel="noopener noreferrer nofollow">bom</a>'
    ' <a href="mailto:a@b.org" target="_blank" rel="noopener noreferrer nofollow">mail</a></p>'
)


def _criar_caso(client, headers, sample_caso_data, descricao) -> dict[str, Any]:
    resposta = client.post(
        "/api/caso/", json={**sample_caso_data, "descricao": descricao}, headers=headers
    )
    assert resposta.status_code == 201, resposta.json
    return get_success_data(resposta)


def _criar_orientacao(client, headers, descricao) -> dict[str, Any]:
    resposta = client.post(
        "/api/orientacao_juridica/",
        json={"area_direito": "penal", "descricao": descricao, "atendidos_ids": []},
        headers=headers,
    )
    assert resposta.status_code == 201, resposta.json
    return get_success_data(resposta)


def _gravar_direto(tabela, id_: int, descricao: str) -> None:
    with get_session() as session, sem_tenant("teste: texto antigo direto no banco"):
        session.execute(update(tabela).where(tabela.c.id == id_).values(descricao=descricao))
        session.commit()


def _no_banco(tabela, id_: int) -> str:
    with get_session() as session, sem_tenant("teste: leitura direta do banco"):
        return session.execute(
            tabela.select().where(tabela.c.id == id_)
        ).one().descricao


def test_caso_grava_so_html_permitido(client: FlaskClient, auth_headers, sample_caso_data):
    caso = _criar_caso(client, auth_headers, sample_caso_data, MALICIOSO)
    assert caso["descricao"] == ESPERADO
    assert _no_banco(casos, caso["id"]) == ESPERADO

    resposta = client.put(
        f"/api/caso/{caso['id']}", json={"descricao": MALICIOSO}, headers=auth_headers
    )
    assert get_success_data(resposta)["descricao"] == ESPERADO


def test_orientacao_grava_so_html_permitido(client: FlaskClient, auth_headers):
    orientacao = _criar_orientacao(client, auth_headers, MALICIOSO)
    assert orientacao["descricao"] == ESPERADO
    assert _no_banco(orientacao_juridica, orientacao["id"]) == ESPERADO
    detalhe = get_success_data(
        client.get(f"/api/orientacao_juridica/{orientacao['id']}", headers=auth_headers)
    )
    assert detalhe["descricao"] == ESPERADO


def test_texto_antigo_vira_paragrafos_escapados(
    client: FlaskClient, auth_headers, sample_caso_data
):
    antigo = "Linha 1 com <b>tag</b> & símbolo\nLinha 2\n\nLinha 4"
    esperado = (
        "<p>Linha 1 com &lt;b&gt;tag&lt;/b&gt; &amp; símbolo</p>"
        "<p>Linha 2</p><p></p><p>Linha 4</p>"
    )
    caso = _criar_caso(client, auth_headers, sample_caso_data, "provisório")
    _gravar_direto(casos, caso["id"], antigo)
    lido = get_success_data(client.get(f"/api/caso/{caso['id']}", headers=auth_headers))
    assert lido["descricao"] == esperado
    # Sem conversão em massa: o banco continua com o texto original.
    assert _no_banco(casos, caso["id"]) == antigo

    orientacao = _criar_orientacao(client, auth_headers, "provisório")
    _gravar_direto(orientacao_juridica, orientacao["id"], antigo)
    detalhe = get_success_data(
        client.get(f"/api/orientacao_juridica/{orientacao['id']}", headers=auth_headers)
    )
    assert detalhe["descricao"] == esperado


def test_texto_antigo_com_html_perigoso_sai_limpo(
    client: FlaskClient, auth_headers, sample_caso_data
):
    caso = _criar_caso(client, auth_headers, sample_caso_data, "provisório")
    _gravar_direto(casos, caso["id"], '<p>ok<img src=x onerror="alert(1)"><script>x</script></p>')
    lido = get_success_data(client.get(f"/api/caso/{caso['id']}", headers=auth_headers))
    assert lido["descricao"] == "<p>ok</p>"


def test_editor_vazio_grava_descricao_vazia(
    client: FlaskClient, auth_headers, sample_caso_data
):
    caso = _criar_caso(client, auth_headers, sample_caso_data, "<p>algo</p>")
    resposta = client.put(
        f"/api/caso/{caso['id']}", json={"descricao": "<p></p>"}, headers=auth_headers
    )
    assert get_success_data(resposta)["descricao"] == ""


def test_limite_do_mediumtext_responde_400_com_mensagem(
    client: FlaskClient, auth_headers, sample_caso_data, monkeypatch
):
    assert texto_rico.LIMITE_BYTES == 16_777_215
    monkeypatch.setattr(texto_rico, "LIMITE_BYTES", 100)
    grande = "<p>" + "é" * 60 + "</p>"  # 60 caracteres, 127 bytes

    resposta = client.post(
        "/api/caso/", json={**sample_caso_data, "descricao": grande}, headers=auth_headers
    )
    assert resposta.status_code == 400
    assert "16 MB" in resposta.json["error"]["message"]

    resposta = client.post(
        "/api/orientacao_juridica/",
        json={"area_direito": "penal", "descricao": grande, "atendidos_ids": []},
        headers=auth_headers,
    )
    assert resposta.status_code == 400
    assert "16 MB" in resposta.json["error"]["message"]


@pytest.mark.parametrize(
    "entrada",
    ["<p>a</p><p>b</p>", "texto simples", ESPERADO],
)
def test_limpeza_e_idempotente(entrada):
    uma = texto_rico.limpar_descricao(entrada)
    assert texto_rico.limpar_descricao(uma) == uma


def _ids(resposta) -> set[int]:
    return {item["id"] for item in get_success_data(resposta)["items"]}


def test_busca_ve_o_texto_puro_e_nao_as_tags(client: FlaskClient, auth_headers, sample_caso_data):
    html = "<p>Pedido de <strong>alimentos</strong> &amp; guarda <em>compartilhada</em></p>"
    caso = _criar_caso(client, auth_headers, sample_caso_data, html)
    orientacao = _criar_orientacao(client, auth_headers, html)
    for termo, acha in (
        ("Pedido de alimentos", True),  # frase dividida pela formatação
        ("alimentos & guarda", True),  # entidade HTML
        ("guarda compartilhada", True),
        ("strong", False),  # nome de tag não casa
        ("&amp;", False),
    ):
        casos_achados = _ids(client.get("/api/caso/", query_string={"search": termo}, headers=auth_headers))
        orient_achadas = _ids(
            client.get("/api/orientacao_juridica/", query_string={"search": termo}, headers=auth_headers)
        )
        assert (caso["id"] in casos_achados) is acha, termo
        assert (orientacao["id"] in orient_achadas) is acha, termo


def test_busca_acha_linha_sem_texto_de_busca(client: FlaskClient, auth_headers, sample_caso_data):
    """Linha gravada direto (seed, carga antiga) sem `descricao_busca` cai na descrição."""
    caso = _criar_caso(client, auth_headers, sample_caso_data, "provisório")
    with get_session() as session, sem_tenant("teste: linha sem coluna de busca"):
        session.execute(
            update(casos).where(casos.c.id == caso["id"])
            .values(descricao="Texto antigo de partilha", descricao_busca=None)
        )
        session.commit()
    achados = _ids(client.get("/api/caso/", query_string={"search": "partilha"}, headers=auth_headers))
    assert caso["id"] in achados


def test_descricao_em_texto_e_a_coluna_gravada():
    assert texto_rico.descricao_em_texto(
        "<p>Nº do caso original: <strong>123</strong></p><ul><li>a &amp; b</li></ul>"
    ) == "Nº do caso original: 123\na & b"
    assert texto_rico.descricao_em_texto("Texto antigo\ncom <tag>") == "Texto antigo\ncom <tag>"
    assert texto_rico.descricao_em_texto(None) == ""
