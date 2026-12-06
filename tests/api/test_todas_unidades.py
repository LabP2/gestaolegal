"""Modo "Todas as unidades" (`X-Unidade-Id: todas`): leitura sobre as unidades
do usuário, gravação recusada com 400 até ele escolher uma unidade.

O admin dos testes pertence a Belo Horizonte e Nova Lima; o não admin, só a BH.
"""

from datetime import datetime
from typing import Any

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import delete, select, text

from gestaolegal.database.session import get_session
from gestaolegal.database.tables import usuarios, usuarios_unidades
from gestaolegal.utils.request_context import sem_tenant
from tests.api.conftest import (
    cpf_novo,
    TENANT_DAJ,
    UNIDADE_BH,
    UNIDADE_NL,
    clean_tables,
    criar_usuario,
    get_success_data,
    vincular_unidades,
)

MENSAGEM = "Escolha uma unidade no topo para cadastrar"


def _todas(headers: dict[str, str]) -> dict[str, str]:
    return {**headers, "X-Unidade-Id": "todas"}


def _criar_caso(client, headers, dados) -> int:
    resposta = client.post("/api/caso/", json=dados, headers=headers)
    assert resposta.status_code == 201, resposta.get_json()
    return get_success_data(resposta)["id"]


def _criar_atendido(client, headers, dados, nome, cpf) -> int:
    resposta = client.post(
        # O `cpf` dos testes é só um rótulo: a API exige CPF válido e inédito.
        "/api/atendido/", json={**dados, "nome": nome, "cpf": cpf_novo()}, headers=headers
    )
    assert resposta.status_code == 201, resposta.get_json()
    return get_success_data(resposta)["id"]


def _ids(client, rota, headers, **params) -> dict[int, int]:
    """{id: unidade_id} dos itens da listagem."""
    resposta = client.get(rota, headers=headers, query_string=params)
    assert resposta.status_code == 200, resposta.get_json()
    return {i["id"]: i["unidade_id"] for i in get_success_data(resposta)["items"]}


@pytest.fixture(autouse=True)
def _limpar(app: Flask):
    with app.app_context():
        clean_tables("casos_atendidos", "casos", "assistidos", "atendidos")
    yield
    with app.app_context(), sem_tenant("teste: limpeza do modo todas"):
        session = get_session()
        ids = select(usuarios.c.id).where(usuarios.c.email.like("todas-%"))
        session.execute(
            delete(usuarios_unidades).where(usuarios_unidades.c.usuario_id.in_(ids))
        )
        session.execute(delete(usuarios).where(usuarios.c.email.like("todas-%")))
        session.commit()


def test_todas_lista_casos_e_atendidos_das_duas_unidades(
    client: FlaskClient,
    auth_headers: dict[str, str],
    auth_headers_nl: dict[str, str],
    sample_caso_data: dict[str, Any],
    sample_atendido_data: dict[str, Any],
):
    caso_bh = _criar_caso(client, auth_headers, sample_caso_data)
    caso_nl = _criar_caso(client, auth_headers_nl, sample_caso_data)
    atendido_bh = _criar_atendido(
        client, auth_headers, sample_atendido_data, "Ana BH", "111.111.111-11"
    )
    atendido_nl = _criar_atendido(
        client, auth_headers_nl, sample_atendido_data, "Bia NL", "222.222.222-22"
    )

    assert _ids(client, "/api/caso/", _todas(auth_headers)) == {
        caso_bh: UNIDADE_BH,
        caso_nl: UNIDADE_NL,
    }
    assert _ids(client, "/api/atendido/", _todas(auth_headers)) == {
        atendido_bh: UNIDADE_BH,
        atendido_nl: UNIDADE_NL,
    }
    # Com uma unidade escolhida, nada muda: só a dela.
    assert set(_ids(client, "/api/caso/", auth_headers)) == {caso_bh}
    assert set(_ids(client, "/api/atendido/", auth_headers_nl)) == {atendido_nl}

    # Detalhe e sublistas de registro de qualquer das duas unidades abrem.
    for rota in (
        f"/api/caso/{caso_nl}",
        f"/api/caso/{caso_nl}/eventos",
        f"/api/atendido/{atendido_bh}",
        f"/api/atendido/{atendido_bh}/casos",
    ):
        assert client.get(rota, headers=_todas(auth_headers)).status_code == 200, rota


def test_todas_com_uma_unidade_so_responde_403(
    client: FlaskClient, non_admin_auth_headers: dict[str, str]
):
    resposta = client.get("/api/caso/", headers=_todas(non_admin_auth_headers))

    assert resposta.status_code == 403


def test_gravacao_em_todas_responde_400(
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_caso_data: dict[str, Any],
    sample_atendido_data: dict[str, Any],
):
    caso_id = _criar_caso(client, auth_headers, sample_caso_data)
    headers = _todas(auth_headers)

    respostas = [
        client.post("/api/caso/", json=sample_caso_data, headers=headers),
        client.post("/api/atendido/", json=sample_atendido_data, headers=headers),
        client.put(f"/api/caso/{caso_id}", json={"descricao": "x"}, headers=headers),
        client.delete(f"/api/caso/{caso_id}", headers=headers),
        client.post(
            f"/api/caso/{caso_id}/eventos",
            data={"tipo": "Audiência", "data_evento": "2026-12-02", "status": "true"},
            headers=headers,
            content_type="multipart/form-data",
        ),
    ]

    for resposta in respostas:
        assert resposta.status_code == 400, resposta.get_json()
        assert MENSAGEM in resposta.get_json()["error"]["message"]
    # Nada foi gravado nem apagado.
    assert set(_ids(client, "/api/caso/", auth_headers)) == {caso_id}


def test_telas_por_unidade_em_todas_respondem_400(
    client: FlaskClient, auth_headers: dict[str, str]
):
    for rota in ("/api/fila_atendimento/", "/api/plantao/escalas"):
        resposta = client.get(rota, headers=_todas(auth_headers))
        assert resposta.status_code == 400, rota
        assert MENSAGEM in resposta.get_json()["error"]["message"]


def test_todas_nao_alcanca_unidade_sem_vinculo(
    app: Flask,
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_caso_data: dict[str, Any],
):
    """Uma terceira unidade do mesmo NPJ, a que o admin não pertence."""
    caso_id = _criar_caso(client, auth_headers, sample_caso_data)
    with app.app_context(), sem_tenant("teste: unidade sem vínculo"):
        session = get_session()
        # Id livre: outros módulos também criam unidades na mesma base.
        unidade = session.execute(text("SELECT MAX(id) + 1 FROM unidades")).scalar()
        session.execute(
            text(
                "INSERT INTO unidades (tenant_id, id, nome, sigla, ativa, criado) "
                "VALUES (:t, :id, 'Todas sem vínculo', 'TSV', 1, :criado)"
            ),
            {"t": TENANT_DAJ, "id": unidade, "criado": datetime.now()},
        )
        session.execute(
            text("UPDATE casos SET unidade_id = :u WHERE id = :id"),
            {"u": unidade, "id": caso_id},
        )
        session.commit()
    try:
        assert _ids(client, "/api/caso/", _todas(auth_headers)) == {}
        assert (
            client.get(f"/api/caso/{caso_id}", headers=_todas(auth_headers)).status_code
            == 404
        )
    finally:
        with app.app_context(), sem_tenant("teste: limpeza da unidade sem vínculo"):
            session = get_session()
            session.execute(text("DELETE FROM casos WHERE id = :id"), {"id": caso_id})
            session.execute(
                text("DELETE FROM unidades WHERE id = :id"), {"id": unidade}
            )
            session.commit()


def test_dashboard_em_todas_soma_unidades_sem_duplicar_usuario(
    app: Flask,
    client: FlaskClient,
    auth_headers: dict[str, str],
    auth_headers_nl: dict[str, str],
    sample_caso_data: dict[str, Any],
):
    with app.app_context():
        estagiario = criar_usuario(
            "todas-estag@teste.br", "senhateste123", "estag_direito", "Estag Duas"
        )
        vincular_unidades(estagiario, [UNIDADE_BH, UNIDADE_NL])
    dados = {**sample_caso_data, "id_estagiario": estagiario}
    _criar_caso(client, auth_headers, dados)
    _criar_caso(client, auth_headers_nl, dados)

    resposta = client.get(
        "/api/relatorio/dashboard",
        headers=_todas(auth_headers),
        query_string={"data_inicio": "2020-01-01", "data_final": "2099-12-31"},
    )

    assert resposta.status_code == 200, resposta.get_json()
    data = get_success_data(resposta)
    linhas = [r for r in data["carga"] if r["id_usuario"] == estagiario]
    assert len(linhas) == 1
    assert linhas[0]["total"] == 2
    assert data["totais"]["casos"] == 2


def test_processos_em_todas_lista(client: FlaskClient, auth_headers: dict[str, str]):
    resposta = client.get("/api/processos", headers=_todas(auth_headers))

    assert resposta.status_code == 200, resposta.get_json()
