"""Quem sobe, substitui, exclui e baixa arquivo de caso, por papel (#159)."""

from io import BytesIO
from typing import Any

import pytest
from flask import Flask
from flask.testing import FlaskClient

from tests.api.conftest import (
    clean_tables,
    criar_usuario,
    get_success_data,
    headers_para,
)

PAPEIS = ("admin", "orient", "prof", "estag_direito", "colab_ext", "colab_proj")
ANEXAM = {"admin", "orient", "prof", "estag_direito", "colab_ext"}
GEREM = {"admin", "orient", "prof"}

SENHA = "senha-papel-123"


def _pdf(conteudo: bytes = b"%PDF-1.4 original") -> dict[str, Any]:
    return {"arquivo": (BytesIO(conteudo), "documento.pdf")}


@pytest.fixture
def caso_id(
    client: FlaskClient, auth_headers: dict[str, str], sample_caso_data: dict[str, Any]
) -> int:
    # Outros testes apagam casos sem apagar os anexos, e o SQLite reaproveita o
    # id: sem isto, o caso novo herdaria anexos órfãos.
    clean_tables("arquivosCaso")
    resposta = client.post("/api/caso/", json=sample_caso_data, headers=auth_headers)
    return get_success_data(resposta)["id"]


@pytest.fixture
def arquivo_id(client: FlaskClient, auth_headers: dict[str, str], caso_id: int) -> int:
    resposta = client.post(
        f"/api/caso/{caso_id}/arquivos", data=_pdf(), headers=auth_headers
    )
    assert resposta.status_code == 201
    return get_success_data(resposta)["id"]


@pytest.fixture(params=PAPEIS)
def papel(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def headers(client: FlaskClient, app: Flask, papel: str) -> dict[str, str]:
    email = f"{papel}@papeis.gl.com"
    with app.app_context():
        criar_usuario(email, SENHA, papel, f"Usuário {papel}")
    return headers_para(client, email, SENHA)


def _ids(client: FlaskClient, headers: dict[str, str], caso_id: int) -> list[int]:
    resposta = client.get(f"/api/caso/{caso_id}/arquivos", headers=headers)
    assert resposta.status_code == 200
    return [a["id"] for a in get_success_data(resposta)["arquivos"]]


def _conteudo(
    client: FlaskClient, headers: dict[str, str], caso_id: int, arquivo_id: int
) -> bytes:
    resposta = client.get(
        f"/api/caso/{caso_id}/arquivos/{arquivo_id}/download", headers=headers
    )
    assert resposta.status_code == 200
    return resposta.data


def test_subir(client, auth_headers, caso_id, papel, headers) -> None:
    resposta = client.post(
        f"/api/caso/{caso_id}/arquivos", data=_pdf(), headers=headers
    )
    permitido = papel in ANEXAM
    assert resposta.status_code == (201 if permitido else 403)
    assert len(_ids(client, auth_headers, caso_id)) == (1 if permitido else 0)


def test_substituir(client, auth_headers, caso_id, arquivo_id, papel, headers) -> None:
    resposta = client.put(
        f"/api/caso/{caso_id}/arquivos/{arquivo_id}",
        data=_pdf(b"%PDF-1.4 novo"),
        headers=headers,
    )
    permitido = papel in GEREM
    assert resposta.status_code == (200 if permitido else 403)
    esperado = b"%PDF-1.4 novo" if permitido else b"%PDF-1.4 original"
    assert _conteudo(client, auth_headers, caso_id, arquivo_id) == esperado


def test_excluir(client, auth_headers, caso_id, arquivo_id, papel, headers) -> None:
    resposta = client.delete(
        f"/api/caso/{caso_id}/arquivos/{arquivo_id}", headers=headers
    )
    permitido = papel in GEREM
    assert resposta.status_code == (200 if permitido else 403)
    if permitido:
        assert _ids(client, auth_headers, caso_id) == []
    else:
        # O PDF continua no volume, não só o registro no banco.
        assert (
            _conteudo(client, auth_headers, caso_id, arquivo_id) == b"%PDF-1.4 original"
        )


def test_listar_e_baixar_sao_livres(client, caso_id, arquivo_id, headers) -> None:
    assert _ids(client, headers, caso_id) == [arquivo_id]
    assert _conteudo(client, headers, caso_id, arquivo_id) == b"%PDF-1.4 original"
