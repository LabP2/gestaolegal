"""Deferir e indeferir casos é atribuição de admin e prof (issue #203)."""
from typing import Any

from flask.testing import FlaskClient

from tests.api.conftest import get_success_data


def _criar(client: FlaskClient, headers: dict[str, str], dados: dict[str, Any]) -> dict[str, Any]:
    r = client.post("/api/caso/", json={**dados, "situacao_deferimento": "ativo"}, headers=headers)
    assert r.status_code == 201
    return get_success_data(r)


def _editar(client: FlaskClient, headers: dict[str, str], caso_id: int, **campos: Any) -> dict[str, Any]:
    r = client.put(f"/api/caso/{caso_id}", json=campos, headers=headers)
    assert r.status_code == 200
    return get_success_data(r)


def test_estagiario_nao_altera_situacao_do_deferimento(
    client: FlaskClient,
    auth_headers: dict[str, str],
    estagiario_auth_headers: dict[str, str],
    sample_caso_data: dict[str, Any],
) -> None:
    # Na criação, a situação pedida é trocada por "aguardando deferimento".
    caso = _criar(client, estagiario_auth_headers, sample_caso_data)
    assert caso["situacao_deferimento"] == "aguardando_deferimento"

    # Na edição, a situação é ignorada, mas o resto do formulário grava.
    caso = _editar(
        client,
        estagiario_auth_headers,
        caso["id"],
        descricao="Editado pelo estagiário",
        situacao_deferimento="indeferido",
        justif_indeferimento="Sem competência",
    )
    assert caso["descricao"] == "<p>Editado pelo estagiário</p>"
    assert caso["situacao_deferimento"] == "aguardando_deferimento"
    assert caso["justif_indeferimento"] is None


def test_prof_e_admin_deferem_e_indeferem(
    client: FlaskClient,
    auth_headers: dict[str, str],
    prof_auth_headers: dict[str, str],
    sample_caso_data: dict[str, Any],
) -> None:
    caso = _criar(client, prof_auth_headers, sample_caso_data)
    assert caso["situacao_deferimento"] == "ativo"

    caso = _editar(
        client,
        prof_auth_headers,
        caso["id"],
        situacao_deferimento="indeferido",
        justif_indeferimento="Sem competência",
    )
    assert caso["situacao_deferimento"] == "indeferido"
    assert caso["justif_indeferimento"] == "Sem competência"

    caso = _editar(client, auth_headers, caso["id"], situacao_deferimento="ativo")
    assert caso["situacao_deferimento"] == "ativo"


def test_prof_indefere_em_lote(
    client: FlaskClient,
    prof_auth_headers: dict[str, str],
    sample_caso_data: dict[str, Any],
) -> None:
    caso = _criar(client, prof_auth_headers, sample_caso_data)

    r = client.post(
        "/api/caso/indeferir-lote",
        json={"ids": [caso["id"]], "justif_indeferimento": "Duplicado"},
        headers=prof_auth_headers,
    )

    assert r.status_code == 200
    assert get_success_data(r)["total"] == 1
