"""Descrição em texto rico do caso e da orientação jurídica (gestaolegal/utils/texto_rico.py)."""

from typing import Any

import pytest
from flask.testing import FlaskClient
from sqlalchemy import create_engine, select, text, update

from gestaolegal.database.session import get_session
from gestaolegal.database.tables import casos, orientacao_juridica
from gestaolegal.repositories.caso_repository import CasoRepository
from gestaolegal.repositories.orientacao_juridica_repository import OrientacaoJuridicaRepository
from gestaolegal.utils import texto_rico
from gestaolegal.utils.request_context import contexto_tenant
from gestaolegal.utils.texto_rico import descricao_busca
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


HTML_BUSCA = "<p>Pedido de <strong>alimentos</strong> &amp; guarda</p>"


def _item(client, headers, sample_caso_data, tipo) -> tuple[dict[str, Any], Any, str]:
    if tipo == "caso":
        return _criar_caso(client, headers, sample_caso_data, "Texto anterior exclusivo"), casos, "/api/caso/"
    item = _criar_orientacao(client, headers, "Texto anterior exclusivo")
    return item, orientacao_juridica, "/api/orientacao_juridica/"


def _sombra(tabela, id_: int) -> str | None:
    with get_session() as session, sem_tenant("teste: leitura da sombra"):
        return session.execute(
            select(tabela.c.descricao_busca).where(tabela.c.id == id_)
        ).scalar_one()


def _acha(client, headers, rota, termo) -> set[int]:
    return _ids(client.get(rota, query_string={"search": termo}, headers=headers))


def _gravar_por_fora(tabela, id_: int, descricao: str, sombra: str | None) -> None:
    """SQL fora dos repositórios (carga externa): grava o que vier."""
    with get_session() as session, sem_tenant("teste: carga SQL externa"):
        session.execute(
            text(f"UPDATE {tabela.name} SET descricao = :d, descricao_busca = :b WHERE id = :id"),
            {"d": descricao, "b": sombra, "id": id_},
        )
        session.commit()


@pytest.mark.parametrize("tipo", ["caso", "orientacao"])
def test_api_grava_a_sombra_no_create_no_put_e_no_lapis(
    client: FlaskClient, auth_headers, sample_caso_data, tipo
):
    item, tabela, rota = _item(client, auth_headers, sample_caso_data, tipo)
    assert _sombra(tabela, item["id"]) == "Texto anterior exclusivo"
    # PUT só com a descrição (o lápis), com uma sombra enviada de fora, que é ignorada.
    resposta = client.put(
        f"{rota}{item['id']}",
        json={"descricao": HTML_BUSCA, "descricao_busca": "valor de fora"},
        headers=auth_headers,
    )
    assert resposta.status_code == 200, resposta.json
    assert _sombra(tabela, item["id"]) == "Pedido de alimentos & guarda"
    # PUT sem a descrição preserva a sombra.
    resposta = client.put(f"{rota}{item['id']}", json={"area_direito": "civel"}, headers=auth_headers)
    assert resposta.status_code == 200, resposta.json
    assert _sombra(tabela, item["id"]) == "Pedido de alimentos & guarda"
    assert item["id"] in _acha(client, auth_headers, rota, "Pedido de alimentos")
    assert item["id"] not in _acha(client, auth_headers, rota, "anterior exclusivo")


@pytest.mark.parametrize(
    "repositorio,tabela",
    [(CasoRepository, casos), (OrientacaoJuridicaRepository, orientacao_juridica)],
)
def test_repositorio_calcula_a_sombra_e_ignora_a_recebida(
    app, client: FlaskClient, auth_headers, sample_caso_data, repositorio, tabela
):
    tipo = "caso" if tabela is casos else "orientacao"
    item, _, _ = _item(client, auth_headers, sample_caso_data, tipo)
    with app.test_request_context(), contexto_tenant(1):
        repo = repositorio()
        repo.update(item["id"], {"descricao": HTML_BUSCA, "descricao_busca": "errada"})
        repo.session.commit()
    assert _sombra(tabela, item["id"]) == "Pedido de alimentos & guarda"
    with app.test_request_context(), contexto_tenant(1):
        repo = repositorio()
        repo.update(item["id"], {"descricao": "", "descricao_busca": "errada"})
        repo.session.commit()
    assert _sombra(tabela, item["id"]) is None  # vazia vira NULL, nunca ''


def test_comando_de_reparo_recalcula_todas_as_linhas_e_e_idempotente(
    client: FlaskClient, auth_headers, sample_caso_data
):
    from scripts.recalcular_descricao_busca import recalcular
    from tests.api.conftest import test_engine

    recalcular(test_engine)  # linhas deixadas por outros testes no banco compartilhado
    caso = _criar_caso(client, auth_headers, sample_caso_data, "Caso certo")
    errada = _criar_orientacao(client, auth_headers, "Molde")
    nula = _criar_orientacao(client, auth_headers, "Molde")
    vazia = _criar_orientacao(client, auth_headers, "Molde")
    _gravar_por_fora(orientacao_juridica, errada["id"], HTML_BUSCA, "sombra antiga não vazia")
    _gravar_por_fora(orientacao_juridica, nula["id"], HTML_BUSCA, None)
    _gravar_por_fora(orientacao_juridica, vazia["id"], "", "")

    assert recalcular(test_engine, lote=2) == {"casos": 0, "orientacao_juridica": 3}
    assert _sombra(orientacao_juridica, errada["id"]) == "Pedido de alimentos & guarda"
    assert _sombra(orientacao_juridica, nula["id"]) == "Pedido de alimentos & guarda"
    assert _sombra(orientacao_juridica, vazia["id"]) is None
    assert _sombra(casos, caso["id"]) == "Caso certo"
    assert recalcular(test_engine, lote=2) == {"casos": 0, "orientacao_juridica": 0}


@pytest.mark.parametrize("tipo", ["caso", "orientacao"])
@pytest.mark.parametrize("sombra", ["preenchida", None, ""], ids=["sombra", "nula", "vazia"])
def test_curingas_sao_literais_com_e_sem_sombra(
    client: FlaskClient, auth_headers, sample_caso_data, tipo, sombra
):
    item, tabela, rota = _item(client, auth_headers, sample_caso_data, tipo)
    texto = "<p>Desconto de 50% no item a_b de AuditWildcard alimentos</p>"
    valor = descricao_busca(texto) if sombra == "preenchida" else sombra
    _gravar_por_fora(tabela, item["id"], texto, valor)
    for termo, acha in (
        ("50%", True),
        ("a_b", True),
        ("desconto DE 50% no", True),
        ("AuditWildcard%alimentos", False),  # % não é curinga
        ("50%no", False),
        ("a_b de", True),
        ("_b", True),
        ("ax_b", False),
        ("item a_", True),
        ("item _", False),  # _ não casa um caractere qualquer
    ):
        assert (item["id"] in _acha(client, auth_headers, rota, termo)) is acha, (termo, sombra)


@pytest.mark.parametrize("tipo", ["caso", "orientacao"])
@pytest.mark.parametrize("sombra", [None, ""], ids=["nula", "vazia"])
@pytest.mark.parametrize("descricao", [HTML_BUSCA, "Pedido de alimentos & guarda"], ids=["html", "texto"])
def test_sombra_ausente_de_carga_externa_ainda_e_achada(
    client: FlaskClient, auth_headers, sample_caso_data, tipo, sombra, descricao
):
    """SQL fora dos repositórios pode deixar a sombra ausente; a busca confere em Python."""
    item, tabela, rota = _item(client, auth_headers, sample_caso_data, tipo)
    _gravar_por_fora(tabela, item["id"], descricao, sombra)
    assert _sombra(tabela, item["id"]) == sombra
    assert item["id"] in _acha(client, auth_headers, rota, "Pedido de alimentos")
    assert item["id"] in _acha(client, auth_headers, rota, "ALIMENTOS & guarda")
    assert item["id"] not in _acha(client, auth_headers, rota, "strong")


def test_seed_database_grava_a_sombra_e_respeita_esquema_antigo():
    from scripts.seed_database import MARCA, MARCA_ANTIGA, Seed

    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE casos (id INTEGER PRIMARY KEY, tenant_id INTEGER, unidade_id INTEGER,"
            " descricao TEXT, descricao_busca TEXT)"
        )
        conn.exec_driver_sql(
            "CREATE TABLE orientacao_juridica (id INTEGER PRIMARY KEY, tenant_id INTEGER,"
            " unidade_id INTEGER, descricao TEXT)"  # revisão anterior à coluna
        )
        conn.execute(
            text("INSERT INTO casos VALUES (1, 1, 1, :d, :d)"),
            {"d": f"[{MARCA_ANTIGA}] Pedido de alimentos"},
        )
        seed = Seed(conn, 1)
        novo = f"[{MARCA}] Pedido de alimentos"
        # Troca de marca (garantir → UPDATE) e INSERT novo recalculam a sombra.
        assert seed.garantir("casos", {"unidade_id": 1, "descricao": novo}) == 1
        outro = seed.garantir("casos", {"unidade_id": 1, "descricao": "<p>Outro <em>caso</em></p>"})
        assert seed.garantir("orientacao_juridica", {"unidade_id": 1, "descricao": "Antiga"})
        linhas = dict(conn.execute(text("SELECT id, descricao_busca FROM casos")).all())
    assert linhas == {1: novo, outro: "Outro caso"}


def test_descricao_em_texto_e_a_coluna_gravada():
    assert texto_rico.descricao_em_texto(
        "<p>Nº do caso original: <strong>123</strong></p><ul><li>a &amp; b</li></ul>"
    ) == "Nº do caso original: 123\na & b"
    assert texto_rico.descricao_em_texto("Texto antigo\ncom <tag>") == "Texto antigo\ncom <tag>"
    assert texto_rico.descricao_em_texto(None) == ""
def test_so_a_descricao_pelo_lapis_preserva_o_resto_e_registra_historico(
    client: FlaskClient, auth_headers, sample_caso_data
):
    caso = _criar_caso(client, auth_headers, sample_caso_data, "<p>antes</p>")
    resposta = client.put(
        f"/api/caso/{caso['id']}",
        json={"descricao": "<p><strong>depois</strong></p>"},
        headers=auth_headers,
    )
    atualizado = get_success_data(resposta)
    assert atualizado["descricao"] == "<p><strong>depois</strong></p>"
    for campo in ("area_direito", "situacao_deferimento", "id_usuario_responsavel"):
        assert atualizado[campo] == caso[campo]
    historico = get_success_data(
        client.get(f"/api/caso/{caso['id']}/historico", headers=auth_headers)
    )["items"]
    assert [h["acao"] for h in historico][:1] == ["edicao"]


def test_so_a_descricao_da_orientacao_preserva_area_e_partes(client: FlaskClient, auth_headers):
    orientacao = _criar_orientacao(client, auth_headers, "<p>antes da edição</p>")
    resposta = client.put(
        f"/api/orientacao_juridica/{orientacao['id']}",
        json={"descricao": "<p>depois da edição</p>"},
        headers=auth_headers,
    )
    assert resposta.status_code == 200
    detalhe = get_success_data(
        client.get(f"/api/orientacao_juridica/{orientacao['id']}", headers=auth_headers)
    )
    assert detalhe["descricao"] == "<p>depois da edição</p>"
    assert detalhe["area_direito"] == "penal"
