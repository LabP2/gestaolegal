from typing import Any

import pytest
from flask.testing import FlaskClient

import re

from tests.api.conftest import assert_success_response, clean_tables, cpf_novo, get_success_data
from gestaolegal.utils.request_context import sem_tenant


@pytest.mark.parametrize("informar_campo", [False, True])
def test_create_atendido_sem_email(client, auth_headers, sample_atendido_data, informar_campo):
    payload = {**sample_atendido_data}
    if informar_campo:
        payload["email"] = ""
    else:
        payload.pop("email")
    response = client.post("/api/atendido/", json=payload, headers=auth_headers)
    assert response.status_code == 201
    data = get_success_data(response)
    assert data["email"] == ""
    saved = client.get(f'/api/atendido/{data["id"]}', headers=auth_headers)
    assert get_success_data(saved)["email"] == ""


def test_update_atendido_preserva_email_omitido_e_permite_limpar(
    client, auth_headers, sample_atendido_data,
):
    created = client.post("/api/atendido/", json=sample_atendido_data, headers=auth_headers)
    assert created.status_code == 201
    atendido_id = get_success_data(created)["id"]
    url = f"/api/atendido/{atendido_id}"
    response = client.put(url, json={"nome": "Nome atualizado"}, headers=auth_headers)
    assert response.status_code == 200
    assert get_success_data(response)["email"] == sample_atendido_data["email"]
    response = client.put(url, json={"email": ""}, headers=auth_headers)
    assert response.status_code == 200
    assert get_success_data(client.get(url, headers=auth_headers))["email"] == ""


def test_create_atendido_success(
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_atendido_data: dict[str, Any],
) -> None:
    response = client.post(
        "/api/atendido/", json=sample_atendido_data, headers=auth_headers
    )

    assert response.status_code == 201
    data = get_success_data(response)
    assert data is not None
    assert data["nome"] == "João Silva Teste"
    assert data["cpf"] == sample_atendido_data["cpf"]
    assert data["email"] == "joao.teste@exemplo.com"
    assert "id" in data
    assert isinstance(data["id"], int)


def test_create_atendido_requires_auth(
    client: FlaskClient, sample_atendido_data: dict[str, Any]
) -> None:
    response = client.post("/api/atendido/", json=sample_atendido_data)

    assert response.status_code == 401


def test_get_atendido_by_id(
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_atendido_data: dict[str, Any],
) -> None:
    create_response = client.post(
        "/api/atendido/", json=sample_atendido_data, headers=auth_headers
    )
    assert create_response.status_code == 201
    create_data = get_success_data(create_response)
    assert create_data is not None
    atendido_id = create_data["id"]

    response = client.get(f"/api/atendido/{atendido_id}", headers=auth_headers)

    assert response.status_code == 200
    data = get_success_data(response)
    assert data is not None
    assert data["nome"] == "João Silva Teste"
    assert data["cpf"] == sample_atendido_data["cpf"]
    assert data["id"] == atendido_id


def test_get_atendido_not_found(
    client: FlaskClient, auth_headers: dict[str, str]
) -> None:
    response = client.get("/api/atendido/99999", headers=auth_headers)

    assert response.status_code == 404


def test_update_atendido(
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_atendido_data: dict[str, Any],
) -> None:
    create_response = client.post(
        "/api/atendido/", json=sample_atendido_data, headers=auth_headers
    )
    assert create_response.status_code == 201
    create_data = get_success_data(create_response)
    assert create_data is not None
    atendido_id = create_data["id"]

    update_data = {**sample_atendido_data, "nome": "João Silva Atualizado"}
    response = client.put(
        f"/api/atendido/{atendido_id}", json=update_data, headers=auth_headers
    )

    assert response.status_code == 200
    data = get_success_data(response)
    assert data is not None
    assert data["nome"] == "João Silva Atualizado"
    assert data["id"] == atendido_id


def test_delete_atendido(
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_atendido_data: dict[str, Any],
) -> None:
    create_response = client.post(
        "/api/atendido/", json=sample_atendido_data, headers=auth_headers
    )
    assert create_response.status_code == 201
    create_data = get_success_data(create_response)
    assert create_data is not None
    atendido_id = create_data["id"]

    response = client.delete(f"/api/atendido/{atendido_id}", headers=auth_headers)

    assert response.status_code == 200
    assert_success_response(response)

    get_response = client.get(f"/api/atendido/{atendido_id}", headers=auth_headers)
    assert get_response.status_code == 200
    data = get_success_data(get_response)
    assert data is not None
    assert data["status"] == 0


def test_search_atendidos(
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_atendido_data: dict[str, Any],
) -> None:
    creation_response = client.post(
        "/api/atendido/", json=sample_atendido_data, headers=auth_headers
    )
    assert creation_response.status_code == 201

    response = client.get("/api/atendido/?search=João", headers=auth_headers)

    assert response.status_code == 200
    data = get_success_data(response)
    assert data is not None
    assert "items" in data
    assert isinstance(data["items"], list)
    assert len(data["items"]) > 0


def test_tornar_assistido(
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_atendido_data: dict[str, Any],
    sample_assistido_data: dict[str, Any],
) -> None:
    create_response = client.post(
        "/api/atendido/", json=sample_atendido_data, headers=auth_headers
    )
    assert create_response.status_code == 201
    create_data = get_success_data(create_response)
    assert create_data is not None
    atendido_id = create_data["id"]

    response = client.post(
        f"/api/atendido/{atendido_id}/tornar-assistido",
        json=sample_assistido_data,
        headers=auth_headers,
    )

    assert response.status_code == 200
    data = get_success_data(response)
    assert data is not None
    assert "assistido" in data
    assistido = data["assistido"]
    assert assistido["profissao"] == "Engenheiro"
    assert assistido["raca"] == "parda"


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("ano_veiculo", "2020, 2018"),
        ("possui_veiculos_obs", "x" * 101),
        ("pessoa_doente_obs", "x" * 101),
    ],
)
def test_tornar_assistido_recusa_texto_maior_que_a_coluna(
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_atendido_data: dict[str, Any],
    sample_assistido_data: dict[str, Any],
    campo: str,
    valor: str,
) -> None:
    create_response = client.post(
        "/api/atendido/", json=sample_atendido_data, headers=auth_headers
    )
    atendido_id = get_success_data(create_response)["id"]

    response = client.post(
        f"/api/atendido/{atendido_id}/tornar-assistido",
        json={**sample_assistido_data, campo: valor},
        headers=auth_headers,
    )

    assert response.status_code == 400


def test_update_assistido(
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_atendido_data: dict[str, Any],
    sample_assistido_data: dict[str, Any],
) -> None:
    create_response = client.post(
        "/api/atendido/", json=sample_atendido_data, headers=auth_headers
    )
    assert create_response.status_code == 201
    create_data = get_success_data(create_response)
    assert create_data is not None
    atendido_id = create_data["id"]

    tornar_response = client.post(
        f"/api/atendido/{atendido_id}/tornar-assistido",
        json=sample_assistido_data,
        headers=auth_headers,
    )
    assert tornar_response.status_code == 200
    assert_success_response(tornar_response)

    update_data = {**sample_assistido_data, "profissao": "Arquiteto"}
    response = client.put(
        f"/api/atendido/{atendido_id}/assistido",
        json=update_data,
        headers=auth_headers,
    )

    assert response.status_code == 200
    data = get_success_data(response)
    assert data is not None
    assert "assistido" in data
    assert data["assistido"]["profissao"] == "Arquiteto"


def test_get_atendidos_pagination(
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_atendido_data: dict[str, Any],
) -> None:
    for i in range(5):
        data = {**sample_atendido_data, "cpf": cpf_novo()}
        create_response = client.post("/api/atendido/", json=data, headers=auth_headers)
        assert create_response.status_code == 201
        assert_success_response(create_response)

    response = client.get("/api/atendido/?page=1&per_page=2", headers=auth_headers)

    assert response.status_code == 200
    data = get_success_data(response)
    assert data is not None
    assert "items" in data
    assert isinstance(data["items"], list)
    assert len(data["items"]) <= 2
    assert "total" in data
    assert isinstance(data["total"], int)
    assert data["total"] >= 5


def test_atendido_show_inactive_false_excludes_inactive(
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_atendido_data: dict[str, Any],
) -> None:
    clean_tables("atendidos")

    active_atendido_response = client.post(
        "/api/atendido/", json=sample_atendido_data, headers=auth_headers
    )
    assert active_atendido_response.status_code == 201
    active_data = get_success_data(active_atendido_response)
    assert active_data is not None
    active_atendido_id = active_data["id"]

    inactive_atendido_data = {**sample_atendido_data, "cpf": cpf_novo()}
    inactive_atendido_response = client.post(
        "/api/atendido/", json=inactive_atendido_data, headers=auth_headers
    )
    assert inactive_atendido_response.status_code == 201
    inactive_data = get_success_data(inactive_atendido_response)
    assert inactive_data is not None
    inactive_atendido_id = inactive_data["id"]

    delete_response = client.delete(
        f"/api/atendido/{inactive_atendido_id}", headers=auth_headers
    )
    assert delete_response.status_code == 200
    assert_success_response(delete_response)

    search_response = client.get(
        "/api/atendido/?show_inactive=false", headers=auth_headers
    )
    assert search_response.status_code == 200
    data = get_success_data(search_response)
    assert data is not None

    atendido_ids = [atendido["id"] for atendido in data["items"]]
    assert active_atendido_id in atendido_ids
    assert inactive_atendido_id not in atendido_ids


def test_atendido_show_inactive_true_includes_inactive(
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_atendido_data: dict[str, Any],
) -> None:
    clean_tables("atendidos")

    active_atendido_response = client.post(
        "/api/atendido/", json=sample_atendido_data, headers=auth_headers
    )
    assert active_atendido_response.status_code == 201
    active_data = get_success_data(active_atendido_response)
    assert active_data is not None
    active_atendido_id = active_data["id"]

    inactive_atendido_data = {**sample_atendido_data, "cpf": cpf_novo()}
    inactive_atendido_response = client.post(
        "/api/atendido/", json=inactive_atendido_data, headers=auth_headers
    )
    assert inactive_atendido_response.status_code == 201
    inactive_data = get_success_data(inactive_atendido_response)
    assert inactive_data is not None
    inactive_atendido_id = inactive_data["id"]

    delete_response = client.delete(
        f"/api/atendido/{inactive_atendido_id}", headers=auth_headers
    )
    assert delete_response.status_code == 200
    assert_success_response(delete_response)

    search_response = client.get(
        "/api/atendido/?show_inactive=true", headers=auth_headers
    )
    assert search_response.status_code == 200
    data = get_success_data(search_response)
    assert data is not None

    atendido_ids = [atendido["id"] for atendido in data["items"]]
    assert active_atendido_id in atendido_ids
    assert inactive_atendido_id in atendido_ids


def test_atendido_show_inactive_default_excludes_inactive(
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_atendido_data: dict[str, Any],
) -> None:
    clean_tables("atendidos")

    active_atendido_response = client.post(
        "/api/atendido/", json=sample_atendido_data, headers=auth_headers
    )
    assert active_atendido_response.status_code == 201
    active_data = get_success_data(active_atendido_response)
    assert active_data is not None
    active_atendido_id = active_data["id"]

    inactive_atendido_data = {**sample_atendido_data, "cpf": cpf_novo()}
    inactive_atendido_response = client.post(
        "/api/atendido/", json=inactive_atendido_data, headers=auth_headers
    )
    assert inactive_atendido_response.status_code == 201
    inactive_data = get_success_data(inactive_atendido_response)
    assert inactive_data is not None
    inactive_atendido_id = inactive_data["id"]

    delete_response = client.delete(
        f"/api/atendido/{inactive_atendido_id}", headers=auth_headers
    )
    assert delete_response.status_code == 200
    assert_success_response(delete_response)

    search_response = client.get("/api/atendido/", headers=auth_headers)
    assert search_response.status_code == 200
    data = get_success_data(search_response)
    assert data is not None

    atendido_ids = [atendido["id"] for atendido in data["items"]]
    assert active_atendido_id in atendido_ids
    assert inactive_atendido_id not in atendido_ids


def test_atendido_update_with_individual_address_fields(
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_atendido_data: dict[str, Any],
) -> None:
    """Test that atendido update works with individual address fields"""
    create_response = client.post(
        "/api/atendido/", json=sample_atendido_data, headers=auth_headers
    )
    assert create_response.status_code == 201
    create_data = get_success_data(create_response)
    assert create_data is not None
    atendido_id = create_data["id"]

    # Update with individual address fields
    update_data = {
        **sample_atendido_data,
        "logradouro": "Rua Atualizada",
        "numero": "999",
        "complemento": "Sala 5",
        "bairro": "Bairro Novo",
        "cep": "99999-999",
        "cidade": "Nova Cidade",
        "estado": "SP",
    }
    response = client.put(
        f"/api/atendido/{atendido_id}", json=update_data, headers=auth_headers
    )

    assert response.status_code == 200
    data = get_success_data(response)
    assert data is not None
    assert data["endereco"]["logradouro"] == "Rua Atualizada"
    assert data["endereco"]["numero"] == "999"
    assert data["endereco"]["complemento"] == "Sala 5"
    assert data["endereco"]["bairro"] == "Bairro Novo"
    assert data["endereco"]["cep"] == "99999-999"
    assert data["endereco"]["cidade"] == "Nova Cidade"
    assert data["endereco"]["estado"] == "SP"


def test_atendido_date_parsing_from_string(
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_atendido_data: dict[str, Any],
) -> None:
    """Test that data_nascimento is parsed correctly from ISO string"""
    sample_atendido_data["data_nascimento"] = "1985-06-15"

    response = client.post(
        "/api/atendido/", json=sample_atendido_data, headers=auth_headers
    )

    assert response.status_code == 201
    data = get_success_data(response)
    assert data is not None
    # Backend returns dates in HTTP date format (RFC 2822), not ISO
    assert "data_nascimento" in data
    assert "1985" in data["data_nascimento"]
    assert "Jun" in data["data_nascimento"] or "06" in data["data_nascimento"]


def test_atendido_conditional_orgaos_pub_requires_indicacao(
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_atendido_data: dict[str, Any],
) -> None:
    """Test that when como_conheceu is 'orgaos_pub', indicacao_orgao is stored"""
    sample_atendido_data["como_conheceu"] = "orgaos_pub"
    sample_atendido_data["indicacao_orgao"] = "Defensoria Pública"

    response = client.post(
        "/api/atendido/", json=sample_atendido_data, headers=auth_headers
    )

    assert response.status_code == 201
    data = get_success_data(response)
    assert data is not None
    assert data["como_conheceu"] == "orgaos_pub"
    assert data["indicacao_orgao"] == "Defensoria Pública"


def test_atendido_conditional_procurou_outro_local(
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_atendido_data: dict[str, Any],
) -> None:
    """Test that when procurou_outro_local is 'sim', procurou_qual_local is stored"""
    sample_atendido_data["procurou_outro_local"] = "sim"
    sample_atendido_data["procurou_qual_local"] = "OAB"

    response = client.post(
        "/api/atendido/", json=sample_atendido_data, headers=auth_headers
    )

    assert response.status_code == 201
    data = get_success_data(response)
    assert data is not None
    assert data["procurou_outro_local"] == "sim"
    assert data["procurou_qual_local"] == "OAB"


def test_atendido_conditional_pj_constituida_requires_cnpj(
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_atendido_data: dict[str, Any],
) -> None:
    """Test that when pj_constituida is 'sim', CNPJ is stored"""
    sample_atendido_data["pj_constituida"] = "sim"
    sample_atendido_data["repres_legal"] = True
    sample_atendido_data["cnpj"] = "12.345.678/0001-95"

    response = client.post(
        "/api/atendido/", json=sample_atendido_data, headers=auth_headers
    )

    assert response.status_code == 201
    data = get_success_data(response)
    assert data is not None
    assert data["pj_constituida"] == "sim"
    assert data["cnpj"] == "12.345.678/0001-95"


def test_atendido_pj_with_representante_legal(
    client: FlaskClient,
    auth_headers: dict[str, Any],
    sample_atendido_data: dict[str, Any],
) -> None:
    """Test atendido with PJ and representante legal data"""
    sample_atendido_data["pj_constituida"] = "sim"
    sample_atendido_data["cnpj"] = "12.345.678/0001-95"
    sample_atendido_data["repres_legal"] = False
    sample_atendido_data["nome_repres_legal"] = "Maria Silva"
    sample_atendido_data["cpf_repres_legal"] = "529.982.247-25"
    sample_atendido_data["contato_repres_legal"] = "(11) 99999-9999"
    sample_atendido_data["rg_repres_legal"] = "12.345.678-9"
    sample_atendido_data["nascimento_repres_legal"] = "1980-01-01"

    response = client.post(
        "/api/atendido/", json=sample_atendido_data, headers=auth_headers
    )

    assert response.status_code == 201
    data = get_success_data(response)
    assert data is not None
    assert data["repres_legal"] is False
    assert data["nome_repres_legal"] == "Maria Silva"
    assert data["cpf_repres_legal"] == "529.982.247-25"


def test_get_casos_by_atendido(
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_atendido_data: dict[str, Any],
    sample_caso_data: dict[str, Any],
) -> None:
    """Endpoint deve retornar os casos vinculados ao atendido."""
    atendido_id = get_success_data(
        client.post("/api/atendido/", json=sample_atendido_data, headers=auth_headers)
    )["id"]

    caso_data = {**sample_caso_data, "ids_clientes": [atendido_id]}
    caso_id = get_success_data(
        client.post("/api/caso/", json=caso_data, headers=auth_headers)
    )["id"]

    response = client.get(f"/api/atendido/{atendido_id}/casos", headers=auth_headers)
    assert response.status_code == 200
    data = get_success_data(response)
    ids = [item["id"] for item in data["items"]]
    assert caso_id in ids


def test_get_orientacoes_by_atendido(
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_atendido_data: dict[str, Any],
    sample_orientacao_data: dict[str, Any],
) -> None:
    """Endpoint deve retornar as orientações vinculadas ao atendido."""
    atendido_id = get_success_data(
        client.post("/api/atendido/", json=sample_atendido_data, headers=auth_headers)
    )["id"]

    orientacao_data = {**sample_orientacao_data, "atendidos_ids": [atendido_id]}
    orientacao_id = get_success_data(
        client.post(
            "/api/orientacao_juridica/", json=orientacao_data, headers=auth_headers
        )
    )["id"]

    response = client.get(
        f"/api/atendido/{atendido_id}/orientacoes", headers=auth_headers
    )
    assert response.status_code == 200
    data = get_success_data(response)
    ids = [item["id"] for item in data["items"]]
    assert orientacao_id in ids


def test_get_casos_by_atendido_empty(
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_atendido_data: dict[str, Any],
) -> None:
    """Atendido sem casos vinculados deve retornar lista vazia (não todos os casos)."""
    atendido_id = get_success_data(
        client.post("/api/atendido/", json=sample_atendido_data, headers=auth_headers)
    )["id"]

    response = client.get(f"/api/atendido/{atendido_id}/casos", headers=auth_headers)
    assert response.status_code == 200
    data = get_success_data(response)
    assert data["items"] == []


def test_atendido_listagem_isolada_por_unidade(
    client: FlaskClient,
    auth_headers: dict[str, str],
    auth_headers_nl: dict[str, str],
    sample_atendido_data: dict[str, Any],
) -> None:
    """Cada unidade só enxerga os atendidos que criou."""
    clean_tables("atendidos")

    id_bh = get_success_data(
        client.post("/api/atendido/", json=sample_atendido_data, headers=auth_headers)
    )["id"]
    id_nl = get_success_data(
        client.post(
            "/api/atendido/",
            json={**sample_atendido_data, "cpf": cpf_novo()},
            headers=auth_headers_nl,
        )
    )["id"]

    data_bh = get_success_data(client.get("/api/atendido/", headers=auth_headers))
    ids_bh = [item["id"] for item in data_bh["items"]]
    assert ids_bh == [id_bh]
    assert data_bh["total"] == 1

    data_nl = get_success_data(client.get("/api/atendido/", headers=auth_headers_nl))
    ids_nl = [item["id"] for item in data_nl["items"]]
    assert ids_nl == [id_nl]
    assert data_nl["total"] == 1


def test_atendido_de_outra_unidade_responde_404(
    client: FlaskClient,
    auth_headers: dict[str, str],
    auth_headers_nl: dict[str, str],
    sample_atendido_data: dict[str, Any],
) -> None:
    """Buscar por id um atendido de outra unidade não vaza a existência dele."""
    clean_tables("atendidos")

    id_bh = get_success_data(
        client.post("/api/atendido/", json=sample_atendido_data, headers=auth_headers)
    )["id"]

    assert client.get(f"/api/atendido/{id_bh}", headers=auth_headers).status_code == 200
    assert (
        client.get(f"/api/atendido/{id_bh}", headers=auth_headers_nl).status_code == 404
    )


def test_sublistas_de_atendido_fora_do_escopo_respondem_404(
    client: FlaskClient,
    auth_headers: dict[str, str],
    auth_headers_nl: dict[str, str],
    sample_atendido_data: dict[str, Any],
) -> None:
    """Casos e orientações de um atendido inexistente ou de outra unidade dão
    404, como a ficha, e não lista vazia."""
    clean_tables("atendidos")

    id_bh = get_success_data(
        client.post("/api/atendido/", json=sample_atendido_data, headers=auth_headers)
    )["id"]

    for sub in ("casos", "orientacoes"):
        assert (
            client.get(f"/api/atendido/{id_bh}/{sub}", headers=auth_headers).status_code
            == 200
        )
        assert (
            client.get(f"/api/atendido/{id_bh}/{sub}", headers=auth_headers_nl).status_code
            == 404
        )
        assert (
            client.get(f"/api/atendido/999999/{sub}", headers=auth_headers).status_code
            == 404
        )


def test_atendido_create_grava_unidade_ativa(
    client: FlaskClient,
    auth_headers_nl: dict[str, str],
    sample_atendido_data: dict[str, Any],
) -> None:
    """A criação grava a unidade ativa da requisição, não a unidade padrão."""
    clean_tables("atendidos")

    data = get_success_data(
        client.post(
            "/api/atendido/", json=sample_atendido_data, headers=auth_headers_nl
        )
    )
    assert data["unidade_id"] == 2


def test_tornar_assistido_de_outra_unidade_responde_404(
    client: FlaskClient,
    auth_headers: dict[str, str],
    auth_headers_nl: dict[str, str],
    sample_atendido_data: dict[str, Any],
    sample_assistido_data: dict[str, Any],
) -> None:
    """Assistido herda o isolamento do atendido, que é quem tem a unidade."""
    clean_tables("atendidos")

    id_bh = get_success_data(
        client.post("/api/atendido/", json=sample_atendido_data, headers=auth_headers)
    )["id"]

    response = client.post(
        f"/api/atendido/{id_bh}/tornar-assistido",
        json=sample_assistido_data,
        headers=auth_headers_nl,
    )
    assert response.status_code == 404


def test_seletor_busca_cpf_com_e_sem_mascara_e_respeita_unidade(
    client, auth_headers, auth_headers_nl, sample_atendido_data, sample_assistido_data,
):
    registros = []
    # CPFs válidos e inéditos: a API recusa dígito inválido e repetição na unidade.
    cpf_a, cpf_b = cpf_novo(), cpf_novo()
    digitos_a, digitos_b = (re.sub(r'\D', '', c) for c in (cpf_a, cpf_b))
    for headers, cpf in ((auth_headers, cpf_a), (auth_headers, digitos_b),
                         (auth_headers_nl, cpf_a)):
        dados = {**sample_atendido_data, 'nome': 'Pessoa do seletor', 'cpf': cpf}
        response = client.post('/api/atendido/', json=dados, headers=headers)
        assert response.status_code == 201
        aid = get_success_data(response)['id']
        response = client.post(f'/api/atendido/{aid}/tornar-assistido',
                               json=sample_assistido_data, headers=headers)
        assert response.status_code == 200
        registros.append(aid)
    for termo, esperado in [(digitos_a, registros[0]), (cpf_a, registros[0]),
                            (cpf_b, registros[1]), (digitos_b, registros[1])]:
        r = client.get('/api/atendido/', query_string={'search': termo, 'tipo_busca': 'assistidos'},
                       headers=auth_headers)
        assert r.status_code == 200
        assert [a['id'] for a in get_success_data(r)['items']] == [esperado]


def test_novo_assistido_pesquisado_pode_ser_vinculado_ao_caso(
    client, auth_headers, sample_atendido_data, sample_assistido_data, sample_caso_data,
):
    r = client.post('/api/atendido/', json={**sample_atendido_data, 'nome': 'TESTE SELETOR NOVO'},
                    headers=auth_headers)
    assert r.status_code == 201
    aid = get_success_data(r)['id']
    # Atendidos sem ficha não podem aparecer no seletor de assistidos.
    query = {'search': 'TESTE SELETOR NOVO', 'tipo_busca': 'assistidos', 'page': 1, 'per_page': 50}
    r = client.get('/api/atendido/', query_string=query, headers=auth_headers)
    assert get_success_data(r)['items'] == []
    r = client.post(f'/api/atendido/{aid}/tornar-assistido', json=sample_assistido_data, headers=auth_headers)
    assert r.status_code == 200
    r = client.get('/api/atendido/', query_string=query, headers=auth_headers)
    assert [a['id'] for a in get_success_data(r)['items']] == [aid]
    r = client.post('/api/caso/', json={**sample_caso_data, 'ids_clientes': [aid]}, headers=auth_headers)
    assert r.status_code == 201
    cid = get_success_data(r)['id']
    r = client.get(f'/api/caso/{cid}', headers=auth_headers)
    assert aid in [a['id'] for a in get_success_data(r)['clientes']]


def test_seletor_nao_duplica_pessoa_com_fichas_legadas_repetidas(
    client, auth_headers, sample_atendido_data, sample_assistido_data,
):
    # A suíte usa SQLite compartilhado; elimina fichas órfãs de testes anteriores.
    clean_tables('assistidos', 'atendidos')
    from sqlalchemy import select
    from gestaolegal.database import get_session
    from gestaolegal.database.tables import assistidos
    r = client.post('/api/atendido/', json={**sample_atendido_data, 'nome': 'SELETOR DUPLICADO'}, headers=auth_headers)
    aid = get_success_data(r)['id']
    assert client.post(f'/api/atendido/{aid}/tornar-assistido', json=sample_assistido_data,
                       headers=auth_headers).status_code == 200
    session = get_session()
    with sem_tenant("teste: acesso direto ao banco"):
        original = dict(session.execute(select(assistidos).where(assistidos.c.id_atendido == aid)).mappings().one())
        original.pop('id')
        session.execute(assistidos.insert().values(**original))
        session.commit()
    r = client.get('/api/atendido/', query_string={'search': 'SELETOR DUPLICADO', 'tipo_busca': 'assistidos', 'per_page': 1}, headers=auth_headers)
    data = get_success_data(r)
    assert data['total'] == 1
    assert data['total_pages'] == 1
    assert [a['id'] for a in data['items']] == [aid]
    # Não deixe a duplicata proposital contaminar testes que reutilizam IDs.
    clean_tables('assistidos', 'atendidos')


def _gravar_direto(atendido_id, **valores):
    from gestaolegal.database import get_session
    from gestaolegal.database.tables import atendidos
    session = get_session()
    with sem_tenant("teste: acesso direto ao banco"):
        session.execute(atendidos.update().where(atendidos.c.id == atendido_id).values(**valores))
        session.commit()


def test_edicao_legado_preserva_pendencias_e_valida_correcao(client, auth_headers, sample_atendido_data):
    # O cadastro novo já não aceita essas respostas vazias (#365): o legado vem do banco.
    created = client.post('/api/atendido/', json=sample_atendido_data, headers=auth_headers)
    aid = get_success_data(created)["id"]
    _gravar_direto(aid, cpf="", procurou_outro_local="", pj_constituida="")
    url = f'/api/atendido/{aid}'
    changed = client.put(url, json={"celular": "(31) 98888-1234"}, headers=auth_headers)
    assert changed.status_code == 200
    assert get_success_data(changed)['cpf'] == ''
    assert get_success_data(changed)['procurou_outro_local'] == ''
    for field, value in [('cpf', '111.111.111-11'), ('procurou_outro_local', 'talvez'), ('pj_constituida', None)]:
        assert client.put(url, json={field: value}, headers=auth_headers).status_code == 400
    fixed = client.put(url, json={'cpf': '529.982.247-25', 'procurou_outro_local': 'nao', 'pj_constituida': 'nao'}, headers=auth_headers)
    assert fixed.status_code == 200
    for field in ['procurou_outro_local', 'pj_constituida']:
        for value in ['', None]:
            assert client.put(url, json={field: value}, headers=auth_headers).status_code == 400
    assert client.put(url, json={'cpf': None}, headers=auth_headers).status_code == 400
    assert get_success_data(client.get(url, headers=auth_headers))['cpf'] == '529.982.247-25'
    # CPF é opcional: apagar com "" é permitido na edição (decisão de 14/12).
    assert client.put(url, json={'cpf': ''}, headers=auth_headers).status_code == 200
    assert get_success_data(client.get(url, headers=auth_headers))['cpf'] == ''


def test_reativar_atendido_preserva_dados_e_retorna_a_busca(
    client, auth_headers, sample_atendido_data,
):
    created = client.post('/api/atendido/', json=sample_atendido_data, headers=auth_headers)
    atendido = get_success_data(created)
    url = f'/api/atendido/{atendido["id"]}'
    assert client.delete(url, headers=auth_headers).status_code == 200
    for _ in range(2):  # Reativação idempotente.
        assert client.post(url + '/reativar', headers=auth_headers).status_code == 200
    saved = get_success_data(client.get(url, headers=auth_headers))
    assert saved['status'] == 1
    for field in ('nome', 'cpf', 'email', 'endereco'):
        assert saved[field] == atendido[field]
    found = get_success_data(client.get('/api/atendido/', query_string={'search': atendido['cpf']}, headers=auth_headers))
    assert atendido['id'] in [item['id'] for item in found['items']]


def test_reativar_atendido_exige_admin_e_unidade_correta(
    client, auth_headers, estagiario_auth_headers, auth_headers_nl, sample_atendido_data,
):
    created = client.post('/api/atendido/', json=sample_atendido_data, headers=auth_headers)
    url = f'/api/atendido/{get_success_data(created)["id"]}'
    assert client.delete(url, headers=auth_headers).status_code == 200
    assert client.post(url + '/reativar').status_code == 401
    assert client.post(url + '/reativar', headers=estagiario_auth_headers).status_code == 403
    assert client.post(url + '/reativar', headers=auth_headers_nl).status_code == 404
    assert client.post('/api/atendido/9999999/reativar', headers=auth_headers).status_code == 404
    assert get_success_data(client.get(url, headers=auth_headers))['status'] == 0


def test_tornar_assistido_duas_vezes_da_400(
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_atendido_data: dict[str, Any],
    sample_assistido_data: dict[str, Any],
) -> None:
    atendido_id = get_success_data(
        client.post("/api/atendido/", json=sample_atendido_data, headers=auth_headers)
    )["id"]
    url = f"/api/atendido/{atendido_id}/tornar-assistido"
    assert client.post(url, json=sample_assistido_data, headers=auth_headers).status_code == 200
    assert client.post(url, json=sample_assistido_data, headers=auth_headers).status_code == 400
    assert client.get(f"/api/atendido/{atendido_id}", headers=auth_headers).status_code == 200


# --- Cadastro de novo atendido (#365) -----------------------------------------

def _criar(client, headers, dados):
    return client.post("/api/atendido/", json=dados, headers=headers)


@pytest.mark.parametrize("ausente", [None, ""])
def test_cadastro_novo_sem_cpf_cnpj_numero_bairro(client, auth_headers, sample_atendido_data, ausente):
    dados = {**sample_atendido_data, "cpf": ausente, "cnpj": ausente, "numero": ausente, "bairro": ausente}
    response = _criar(client, auth_headers, dados)
    assert response.status_code == 201
    salvo = get_success_data(response)
    assert not salvo["cpf"] and salvo["cnpj"] is None
    assert salvo["endereco"]["numero"] == "" and salvo["endereco"]["bairro"] == ""


@pytest.mark.parametrize("cnpj", ["12.345.678/0001-90", "123", "11111111111111"])
def test_cadastro_novo_recusa_cnpj_invalido(client, auth_headers, sample_atendido_data, cnpj):
    response = _criar(client, auth_headers, {**sample_atendido_data, "cnpj": cnpj})
    assert response.status_code == 400
    assert response.get_json()["error"]["details"]["field"] == "cnpj"


def test_edicao_recusa_cnpj_invalido_alterado(client, auth_headers, sample_atendido_data):
    url = f'/api/atendido/{get_success_data(_criar(client, auth_headers, sample_atendido_data))["id"]}'
    assert client.put(url, json={"cnpj": "12.345.678/0001-90"}, headers=auth_headers).status_code == 400
    assert client.put(url, json={"cnpj": "12.345.678/0001-95"}, headers=auth_headers).status_code == 200


def test_pj_constituida_exige_resposta_sobre_representante(client, auth_headers, sample_atendido_data):
    dados = {**sample_atendido_data, "pj_constituida": "sim"}
    response = _criar(client, auth_headers, dados)
    assert response.status_code == 400
    assert response.get_json()["error"]["details"]["field"] == "repres_legal"


def test_representante_outro_exige_so_o_nome(client, auth_headers, sample_atendido_data):
    dados = {**sample_atendido_data, "pj_constituida": "sim", "repres_legal": False}
    assert _criar(client, auth_headers, {**dados, "nome_repres_legal": "  "}).status_code == 400
    response = _criar(client, auth_headers, {**dados, "nome_repres_legal": "Maria Representante"})
    assert response.status_code == 201
    salvo = get_success_data(response)
    assert salvo["repres_legal"] is False and salvo["nome_repres_legal"] == "Maria Representante"
    assert salvo["cpf_repres_legal"] is None and salvo["nascimento_repres_legal"] is None


def test_cadastro_novo_nao_grava_campos_escondidos(client, auth_headers, sample_atendido_data):
    representante = {
        "nome_repres_legal": "Escondido", "cpf_repres_legal": "529.982.247-25",
        "contato_repres_legal": "(31) 99999-0000", "rg_repres_legal": "MG-1",
        "nascimento_repres_legal": "1980-01-01",
    }
    base = {**sample_atendido_data, **representante, "indicacao_orgao": "Escondido",
            "procurou_qual_local": "Escondido", "pretende_constituir_pj": "sim"}

    # PJ constituída e o atendido é o representante: dados do representante e
    # "pretende constituir" ficam de fora.
    salvo = get_success_data(_criar(client, auth_headers, {
        **base, "cpf": cpf_novo(), "pj_constituida": "sim", "repres_legal": True}))
    assert salvo["repres_legal"] is True and salvo["pretende_constituir_pj"] is None
    assert all(salvo[campo] is None for campo in representante)
    assert salvo["indicacao_orgao"] is None and salvo["procurou_qual_local"] is None

    # Sem PJ: nada do representante; "pretende constituir" fica.
    salvo = get_success_data(_criar(client, auth_headers, {
        **base, "cpf": cpf_novo(), "repres_legal": False}))
    assert salvo["repres_legal"] is None and salvo["pretende_constituir_pj"] == "sim"
    assert all(salvo[campo] is None for campo in representante)


@pytest.mark.parametrize("resposta,status", [("sim", 201), ("nao", 201), ("talvez", 201), ("", 201), ("depois", 400)])
def test_pretende_constituir_pj_aceita_sim_nao_talvez(client, auth_headers, sample_atendido_data, resposta, status):
    response = _criar(client, auth_headers, {**sample_atendido_data, "pretende_constituir_pj": resposta})
    assert response.status_code == status
    if status == 201:
        assert get_success_data(response)["pretende_constituir_pj"] == (resposta or None)


def test_indicacao_do_orgao_opcional_e_gravada_quando_informada(client, auth_headers, sample_atendido_data):
    dados = {**sample_atendido_data, "como_conheceu": "orgaos_pub"}
    assert _criar(client, auth_headers, dados).status_code == 201
    salvo = get_success_data(_criar(client, auth_headers, {**dados, "cpf": cpf_novo(), "indicacao_orgao": "Defensoria"}))
    assert salvo["indicacao_orgao"] == "Defensoria"


# --- Auditoria do PR #512 -------------------------------------------------------

def test_parte_sem_triagem_completa_triagem_sem_cpf(client, auth_headers, sample_atendido_data):
    criada = client.post("/api/atendido/simplificado", json={"nome": "Parte Sem Documento"}, headers=auth_headers)
    assert criada.status_code == 201
    url = f'/api/atendido/{get_success_data(criada)["id"]}'
    triagem = {k: v for k, v in sample_atendido_data.items() if k not in ("status",)}
    response = client.put(url, json={**triagem, "nome": "Parte Sem Documento", "cpf": ""}, headers=auth_headers)
    assert response.status_code == 200
    assert not get_success_data(response)["cpf"]
    # Apagar um CPF já informado é permitido (decisão de 14/12).
    assert client.put(url, json={"cpf": cpf_novo()}, headers=auth_headers).status_code == 200
    assert client.put(url, json={"cpf": ""}, headers=auth_headers).status_code == 200
    assert get_success_data(client.get(url, headers=auth_headers))["cpf"] == ""


@pytest.mark.parametrize("pj,repres", [("sim", False), ("nao", None), ("sim", True)])
def test_data_do_representante_vazia_ou_escondida_nao_bloqueia(client, auth_headers, sample_atendido_data, pj, repres):
    dados = {**sample_atendido_data, "pj_constituida": pj, "repres_legal": repres,
             "nome_repres_legal": "Maria", "nascimento_repres_legal": "" if repres is False else "lixo"}
    response = client.post("/api/atendido/", json=dados, headers=auth_headers)
    assert response.status_code == 201
    assert get_success_data(response)["nascimento_repres_legal"] is None


def test_data_do_representante_visivel_invalida_e_recusada(client, auth_headers, sample_atendido_data):
    dados = {**sample_atendido_data, "pj_constituida": "sim", "repres_legal": False,
             "nome_repres_legal": "Maria", "nascimento_repres_legal": "lixo"}
    assert client.post("/api/atendido/", json=dados, headers=auth_headers).status_code == 400


@pytest.mark.parametrize("extra,campo", [
    ({"procurou_outro_local": "sim"}, "procurou_qual_local"),
    ({"procurou_outro_local": "sim", "procurou_qual_local": "  "}, "procurou_qual_local"),
    ({"procurou_outro_local": "talvez"}, "procurou_outro_local"),
    ({"pj_constituida": "talvez"}, "pj_constituida"),
    ({"pj_constituida": ""}, "pj_constituida"),
])
def test_cadastro_novo_confere_respostas_condicionais(client, auth_headers, sample_atendido_data, extra, campo):
    response = client.post("/api/atendido/", json={**sample_atendido_data, **extra}, headers=auth_headers)
    assert response.status_code == 400
    assert response.get_json()["error"]["details"]["field"] == campo


@pytest.mark.parametrize("cnpj", ["12345678000195", " 12.345.678/0001-95 ", "12.345.678/0001-95......"])
def test_cnpj_gravado_na_mascara_canonica(client, auth_headers, sample_atendido_data, cnpj):
    response = client.post("/api/atendido/", json={**sample_atendido_data, "cnpj": cnpj}, headers=auth_headers)
    assert response.status_code == 201
    salvo = get_success_data(response)
    assert salvo["cnpj"] == "12.345.678/0001-95"
    url = f'/api/atendido/{salvo["id"]}'
    editado = client.put(url, json={"cnpj": "11222333000181"}, headers=auth_headers)
    assert get_success_data(editado)["cnpj"] == "11.222.333/0001-81"


def test_cnpj_com_letras_e_recusado(client, auth_headers, sample_atendido_data):
    response = client.post("/api/atendido/", json={**sample_atendido_data, "cnpj": "abc12.345.678/0001-95"}, headers=auth_headers)
    assert response.status_code == 400


# --- Reauditoria do PR #512 -----------------------------------------------------

@pytest.mark.parametrize("repres", [1, "true", "sim"])
def test_repres_legal_so_aceita_booleano(client, auth_headers, sample_atendido_data, repres):
    dados = {**sample_atendido_data, "pj_constituida": "sim", "repres_legal": repres,
             "nome_repres_legal": "Escondido", "cpf_repres_legal": "529.982.247-25"}
    response = client.post("/api/atendido/", json=dados, headers=auth_headers)
    assert response.status_code == 400


def test_repres_legal_true_descarta_dados_do_representante(client, auth_headers, sample_atendido_data):
    dados = {**sample_atendido_data, "pj_constituida": "sim", "repres_legal": True,
             "nome_repres_legal": "Escondido", "cpf_repres_legal": "529.982.247-25",
             "nascimento_repres_legal": "lixo"}
    salvo = get_success_data(client.post("/api/atendido/", json=dados, headers=auth_headers))
    assert salvo["repres_legal"] is True
    assert salvo["nome_repres_legal"] is None and salvo["cpf_repres_legal"] is None


def test_qual_local_gravado_sem_espacos(client, auth_headers, sample_atendido_data):
    dados = {**sample_atendido_data, "procurou_outro_local": "sim", "procurou_qual_local": "  Defensoria  "}
    salvo = get_success_data(client.post("/api/atendido/", json=dados, headers=auth_headers))
    assert salvo["procurou_qual_local"] == "Defensoria"


def test_triagem_de_parte_sem_endereco_grava_o_endereco(client, auth_headers, sample_atendido_data):
    # Reteste do PR #512: a parte sem triagem não tem endereco_id e o endereço
    # digitado na edição se perdia.
    criada = client.post("/api/atendido/simplificado", json={"nome": "Parte Sem Endereco"}, headers=auth_headers)
    url = f'/api/atendido/{get_success_data(criada)["id"]}'
    triagem = {k: v for k, v in sample_atendido_data.items() if k != "status"}
    assert client.put(url, json={**triagem, "cpf": "", "bairro": ""}, headers=auth_headers).status_code == 200
    endereco = get_success_data(client.get(url, headers=auth_headers))["endereco"]
    assert endereco["logradouro"] == "Rua Teste" and endereco["numero"] == "123"
    assert endereco["cidade"] == "Belo Horizonte" and endereco["bairro"] == ""
    # Segunda edição altera o mesmo endereço, sem criar outro.
    assert client.put(url, json={"numero": "45"}, headers=auth_headers).status_code == 200
    salvo = get_success_data(client.get(url, headers=auth_headers))["endereco"]
    assert salvo["numero"] == "45" and salvo["id"] == endereco["id"]


def test_edicao_parcial_de_parte_sem_endereco_preenche_colunas_obrigatorias(client, auth_headers):
    criada = client.post("/api/atendido/simplificado", json={"nome": "Parte Parcial"}, headers=auth_headers)
    url = f'/api/atendido/{get_success_data(criada)["id"]}'
    assert client.put(url, json={"cep": "30130-110"}, headers=auth_headers).status_code == 200
    endereco = get_success_data(client.get(url, headers=auth_headers))["endereco"]
    assert endereco["cep"] == "30130-110" and endereco["logradouro"] == ""
