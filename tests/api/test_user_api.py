import random
from typing import Any

import pytest

from flask.testing import FlaskClient

from tests.api.conftest import assert_success_response, cpf_novo, get_success_data

from .conftest import TEST_NON_ADMIN_EMAIL


def _create_user(
    client: FlaskClient,
    auth_headers: dict[str, str],
    user_payload: dict[str, Any],
):
    # CPF inédito a cada criação: os testes reaproveitam o mesmo payload, e a
    # API recusa CPF repetido no NPJ.
    response = client.post(
        "/api/user/", json={**user_payload, "cpf": cpf_novo()}, headers=auth_headers
    )
    assert response.status_code == 201
    data = get_success_data(response)
    assert data is not None
    return data


def test_create_user_success(
    client: FlaskClient, auth_headers: dict[str, str], sample_user_data: dict[str, Any]
) -> None:
    data = _create_user(client, auth_headers, sample_user_data)
    assert data["nome"] == "Test User"
    assert data["email"] == "test.user@gl.com"
    assert data["urole"] == "estag_direito"
    assert "id" in data
    assert isinstance(data["id"], int)
    assert data["status"] is True


def test_create_user_requires_auth(client: FlaskClient) -> None:
    user_data = {
        "email": "unauthorized@gl.com",
        "nome": "Unauthorized User",
        "urole": "estag_direito",
    }

    response = client.post("/api/user/", json=user_data)

    assert response.status_code == 401


def test_admin_routes_forbid_non_admin_user(
    client: FlaskClient, non_admin_auth_headers: dict[str, str]
) -> None:
    response = client.get("/api/user/", headers=non_admin_auth_headers)

    assert response.status_code == 403


def test_get_user_by_id(
    client: FlaskClient, auth_headers: dict[str, str], sample_user_data: dict[str, Any]
) -> None:
    sample_user_data["id"] = random.randint(1, 1000000)
    sample_user_data["email"] = f"getbyid{sample_user_data['id']}@gl.com"
    created_user = _create_user(client, auth_headers, sample_user_data)
    user_id = created_user["id"]

    response = client.get(f"/api/user/{user_id}", headers=auth_headers)

    assert response.status_code == 200
    data = get_success_data(response)
    assert data is not None
    assert data["nome"] == sample_user_data["nome"]
    assert data["email"] == sample_user_data["email"]
    assert data["id"] == user_id


def test_get_user_not_found(client: FlaskClient, auth_headers: dict[str, str]) -> None:
    response = client.get("/api/user/99999", headers=auth_headers)

    assert response.status_code == 404


def test_update_user(
    client: FlaskClient, auth_headers: dict[str, str], sample_user_data: dict[str, Any]
) -> None:
    sample_user_data["id"] = random.randint(1, 1000000)
    sample_user_data["email"] = f"updateuser{sample_user_data['id']}@gl.com"
    created_user = _create_user(client, auth_headers, sample_user_data)
    user_id = created_user["id"]

    update_data = {"nome": "Updated Name", "profissao": "Advogado"}
    response = client.put(
        f"/api/user/{user_id}", json=update_data, headers=auth_headers
    )

    assert response.status_code == 200
    data = get_success_data(response)
    assert data is not None
    assert data["nome"] == "Updated Name"
    assert data["profissao"] == "Advogado"
    assert data["id"] == user_id
    assert data["email"] == sample_user_data["email"]


def test_texto_acima_da_coluna_responde_400(
    client: FlaskClient, auth_headers: dict[str, str], sample_user_data: dict[str, Any]
) -> None:
    sample_user_data["email"] = f"longo{random.randint(1, 1000000)}@gl.com"
    user_id = _create_user(client, auth_headers, sample_user_data)["id"]

    response = client.put(
        f"/api/user/{user_id}", json={"nome": "N" * 61}, headers=auth_headers
    )

    assert response.status_code == 400
    erro = response.get_json()["error"]
    assert erro["message"] == "O campo nome deve ter no máximo 60 caracteres"
    assert erro["details"]["errors"][0]["field"] == "nome"
    nome = get_success_data(client.get(f"/api/user/{user_id}", headers=auth_headers))
    assert nome["nome"] == sample_user_data["nome"]

    # Limite exato da coluna passa; endereço também é conferido.
    ok = client.put(
        f"/api/user/{user_id}", json={"nome": "N" * 60}, headers=auth_headers
    )
    assert ok.status_code == 200
    numero = client.put(
        f"/api/user/{user_id}", json={"numero": "123456789"}, headers=auth_headers
    )
    assert numero.status_code == 400
    assert "numero" in numero.get_json()["error"]["message"]

    criar = client.post(
        "/api/user/",
        json={**sample_user_data, "cpf": cpf_novo(), "profissao": "P" * 46},
        headers=auth_headers,
    )
    assert criar.status_code == 400
    assert criar.get_json()["error"]["message"] == (
        "O campo profissao deve ter no máximo 45 caracteres"
    )


def test_obs_acima_de_mil_caracteres_responde_400(
    client: FlaskClient,
    auth_headers: dict[str, str],
    non_admin_auth_headers: dict[str, str],
    sample_user_data: dict[str, Any],
) -> None:
    # `obs` é TEXT: 65.536 caracteres davam 500 (MySQL 1406). O limite segue a tela.
    sample_user_data["email"] = f"obs{random.randint(1, 1000000)}@gl.com"
    criar = client.post(
        "/api/user/",
        json={**sample_user_data, "cpf": cpf_novo(), "obs": "o" * 65536},
        headers=auth_headers,
    )
    assert criar.status_code == 400
    assert criar.get_json()["error"]["message"] == (
        "O campo obs deve ter no máximo 1000 caracteres"
    )

    user_id = _create_user(
        client, auth_headers, {**sample_user_data, "obs": "o" * 1000}
    )["id"]
    put = client.put(
        f"/api/user/{user_id}", json={"obs": "o" * 1001}, headers=auth_headers
    )
    assert put.status_code == 400
    me = client.put(
        "/api/user/me", json={"obs": "o" * 1001}, headers=non_admin_auth_headers
    )
    assert me.status_code == 400
    assert "obs" in me.get_json()["error"]["message"]


def test_delete_user(
    client: FlaskClient, auth_headers: dict[str, str], sample_user_data: dict[str, Any]
) -> None:
    sample_user_data["id"] = random.randint(1, 1000000)
    sample_user_data["email"] = f"deleteuser{sample_user_data['id']}@gl.com"

    created_user = _create_user(client, auth_headers, sample_user_data)
    user_id = created_user["id"]

    response = client.delete(f"/api/user/{user_id}", headers=auth_headers)

    assert response.status_code == 200
    assert_success_response(response)

    get_response = client.get(f"/api/user/{user_id}", headers=auth_headers)
    assert get_response.status_code == 200
    data = get_success_data(get_response)
    assert data is not None
    assert data["status"] is False


def test_reativar_usuario_desativado_volta_a_entrar(
    client: FlaskClient, auth_headers: dict[str, str], sample_user_data: dict[str, Any]
) -> None:
    sample_user_data["email"] = "reativar@gl.com"
    uid = _create_user(client, auth_headers, sample_user_data)["id"]
    client.put(
        f"/api/user/{uid}/password",
        json={"newPassword": "senha-nova-1", "fromAdmin": True},
        headers=auth_headers,
    )
    login = {"email": "reativar@gl.com", "password": "senha-nova-1"}

    client.delete(f"/api/user/{uid}", headers=auth_headers)
    assert client.post("/api/auth/login", json=login).status_code == 401

    response = client.post(f"/api/user/{uid}/reativar", headers=auth_headers)
    assert response.status_code == 200
    assert client.post("/api/auth/login", json=login).status_code == 200


def test_reativar_usuario_exige_admin(
    client: FlaskClient, non_admin_auth_headers: dict[str, str]
) -> None:
    assert client.post("/api/user/1/reativar").status_code == 401
    assert (
        client.post("/api/user/1/reativar", headers=non_admin_auth_headers).status_code
        == 403
    )


def test_reativar_usuario_inexistente_responde_404(
    client: FlaskClient, auth_headers: dict[str, str]
) -> None:
    response = client.post("/api/user/987654/reativar", headers=auth_headers)
    assert response.status_code == 404


def test_delete_user_inexistente_responde_404(
    client: FlaskClient, auth_headers: dict[str, str]
) -> None:
    # Antes respondia "Usuário desativado com sucesso" sem desativar nada.
    response = client.delete("/api/user/987654", headers=auth_headers)
    assert response.status_code == 404


def test_search_users(
    client: FlaskClient, auth_headers: dict[str, str], sample_user_data: dict[str, Any]
) -> None:
    sample_user_data["id"] = random.randint(1, 1000000)
    sample_user_data["email"] = f"searchuser{sample_user_data['id']}@gl.com"
    sample_user_data["nome"] = f"Searchable User {sample_user_data['id']}"

    _create_user(client, auth_headers, sample_user_data)

    response = client.get("/api/user/?search=Searchable", headers=auth_headers)

    assert response.status_code == 200
    data = get_success_data(response)
    assert data is not None
    assert "items" in data
    assert isinstance(data["items"], list)
    assert len(data["items"]) > 0
    found_user = next(
        (
            u
            for u in data["items"]
            if u["nome"] == f"Searchable User {sample_user_data['id']}"
        ),
        None,
    )
    assert found_user is not None


def test_user_creation_with_all_roles(
    client: FlaskClient, auth_headers: dict[str, str], sample_user_data: dict[str, Any]
) -> None:
    roles = ["admin", "colab_proj", "orient", "estag_direito", "colab_ext"]

    for idx, role in enumerate(roles):
        sample_user_data["id"] = random.randint(1, 1000000)
        sample_user_data["email"] = f"allrolesuser{sample_user_data['id']}@gl.com"
        sample_user_data["nome"] = f"All Roles User {sample_user_data['id']}"
        user_data = {**sample_user_data, "urole": role}

        data = _create_user(client, auth_headers, user_data)
        assert data is not None, f"Failed to create user with role {role}"
        assert data["urole"] == role
        assert "id" in data
        assert isinstance(data["id"], int)


def test_get_me_endpoint(client: FlaskClient, auth_headers: dict[str, str]) -> None:
    response = client.get("/api/user/me", headers=auth_headers)

    assert response.status_code == 200
    data = get_success_data(response)
    assert data is not None
    assert "id" in data
    assert "email" in data
    assert "nome" in data


def test_get_me_devolve_unidades(
    client: FlaskClient, auth_headers: dict[str, str]
) -> None:
    response = client.get("/api/user/me", headers=auth_headers)

    assert response.status_code == 200
    data = get_success_data(response)
    assert [u["sigla"] for u in data["unidades"]] == ["BH", "NL"]


def test_get_me_unidades_apenas_das_vinculadas(
    client: FlaskClient, non_admin_auth_headers: dict[str, str]
) -> None:
    """Usuário comum só enxerga a unidade a que está vinculado."""
    response = client.get("/api/user/me", headers=non_admin_auth_headers)

    assert response.status_code == 200
    data = get_success_data(response)
    assert [u["sigla"] for u in data["unidades"]] == ["BH"]


def test_get_me_endpoint_non_admin(
    client: FlaskClient, non_admin_auth_headers: dict[str, str]
) -> None:
    response = client.get("/api/user/me", headers=non_admin_auth_headers)

    assert response.status_code == 200
    data = get_success_data(response)
    assert data is not None
    assert data["email"] == TEST_NON_ADMIN_EMAIL


def test_change_password(
    client: FlaskClient, auth_headers: dict[str, str], sample_user_data: dict[str, Any]
) -> None:
    sample_user_data["id"] = random.randint(1, 1000000)
    sample_user_data["email"] = f"changepassworduser{sample_user_data['id']}@gl.com"

    created_user = _create_user(client, auth_headers, sample_user_data)
    user_id = created_user["id"]

    password_data = {"newPassword": "newPassword123", "fromAdmin": True}

    response = client.put(
        f"/api/user/{user_id}/password", json=password_data, headers=auth_headers
    )

    assert response.status_code == 200
    assert_success_response(response)


def test_update_user_without_changes(
    client: FlaskClient, auth_headers: dict[str, str], sample_user_data: dict[str, Any]
) -> None:
    sample_user_data["id"] = random.randint(1, 1000000)
    sample_user_data["email"] = f"nochangesuser{sample_user_data['id']}@gl.com"
    sample_user_data["nome"] = f"No Changes User {sample_user_data['id']}"

    created_user = _create_user(client, auth_headers, sample_user_data)
    user_id = created_user["id"]

    update_data = {}
    response = client.put(
        f"/api/user/{user_id}", json=update_data, headers=auth_headers
    )

    assert response.status_code == 200
    data = get_success_data(response)
    assert data is not None
    assert data["nome"] == f"No Changes User {sample_user_data['id']}"
    assert data["email"] == sample_user_data["email"]
    assert data["id"] == user_id


def test_update_user_partial_data(
    client: FlaskClient, auth_headers: dict[str, str], sample_user_data: dict[str, Any]
) -> None:
    sample_user_data["id"] = random.randint(1, 1000000)
    sample_user_data["email"] = f"partialupdateuser{sample_user_data['id']}@gl.com"
    sample_user_data["nome"] = f"Partial Update User {sample_user_data['id']}"

    created_user = _create_user(client, auth_headers, sample_user_data)
    user_id = created_user["id"]

    update_data = {"celular": "(11) 91111-2222"}
    response = client.put(
        f"/api/user/{user_id}", json=update_data, headers=auth_headers
    )

    assert response.status_code == 200
    data = get_success_data(response)
    assert data is not None
    assert data["celular"] == "(11) 91111-2222"
    assert data["nome"] == f"Partial Update User {sample_user_data['id']}"
    assert data["email"] == sample_user_data["email"]
    assert data["id"] == user_id


def test_update_user_address(
    client: FlaskClient, auth_headers: dict[str, str], sample_user_data: dict[str, Any]
) -> None:
    sample_user_data["id"] = random.randint(1, 1000000)
    sample_user_data["email"] = f"addressupdateuser{sample_user_data['id']}@gl.com"
    sample_user_data["nome"] = f"Address Update User {sample_user_data['id']}"

    created_user = _create_user(client, auth_headers, sample_user_data)
    user_id = created_user["id"]

    update_data = {
        "logradouro": "Rua Atualizada",
        "numero": "200",
        "bairro": "Savassi",
    }
    response = client.put(
        f"/api/user/{user_id}", json=update_data, headers=auth_headers
    )

    assert response.status_code == 200
    data = get_success_data(response)
    assert data is not None
    assert data["nome"] == f"Address Update User {sample_user_data['id']}"
    assert data["endereco"]["logradouro"] == "Rua Atualizada"
    assert data["endereco"]["numero"] == "200"
    assert data["endereco"]["bairro"] == "Savassi"
    assert data["endereco"]["cidade"] == "Belo Horizonte"


def test_user_show_inactive_filter(
    client: FlaskClient, auth_headers: dict[str, str], sample_user_data: dict[str, Any]
) -> None:
    sample_user_data["id"] = random.randint(1, 1000000)
    sample_user_data["email"] = f"activeuser{sample_user_data['id']}@gl.com"
    sample_user_data["nome"] = f"Active User {sample_user_data['id']}"

    active_user = _create_user(client, auth_headers, sample_user_data)
    active_user_id = active_user["id"]

    inactive_user_data = {**sample_user_data, "status": False}
    inactive_user_data["email"] = f"inactiveuser{inactive_user_data['id']}@gl.com"
    inactive_user_data["nome"] = f"Inactive User {inactive_user_data['id']}"

    inactive_user = _create_user(client, auth_headers, inactive_user_data)
    inactive_user_id = inactive_user["id"]

    delete_response = client.delete(
        f"/api/user/{inactive_user_id}", headers=auth_headers
    )
    assert delete_response.status_code == 200
    assert_success_response(delete_response)

    search_response = client.get("/api/user/?show_inactive=false", headers=auth_headers)
    assert search_response.status_code == 200
    data = get_success_data(search_response)
    assert data is not None

    user_ids = [user["id"] for user in data["items"]]
    assert active_user_id in user_ids
    assert inactive_user_id not in user_ids


def test_user_creation_with_complemento_as_empty_string(
    client: FlaskClient, auth_headers: dict[str, str], sample_user_data: dict[str, Any]
) -> None:
    """Test that complemento can be empty string (backend should handle it)"""
    sample_user_data["id"] = random.randint(1, 1000000)
    sample_user_data["email"] = f"emptycomplemento{sample_user_data['id']}@gl.com"
    sample_user_data["complemento"] = ""

    data = _create_user(client, auth_headers, sample_user_data)
    assert "id" in data


def test_user_creation_with_complemento_as_null(
    client: FlaskClient, auth_headers: dict[str, str], sample_user_data: dict[str, Any]
) -> None:
    """Test that complemento can be null"""
    sample_user_data["id"] = random.randint(1, 1000000)
    sample_user_data["email"] = f"nullcomplemento{sample_user_data['id']}@gl.com"
    sample_user_data["complemento"] = None

    data = _create_user(client, auth_headers, sample_user_data)
    assert "id" in data


def test_bolsista_requires_bolsa_fields(
    client: FlaskClient, auth_headers: dict[str, str], sample_user_data: dict[str, Any]
) -> None:
    """Test that when bolsista=true, tipo_bolsa, inicio_bolsa, fim_bolsa are required"""
    sample_user_data["id"] = random.randint(1, 1000000)
    sample_user_data["email"] = f"bolsistatest{sample_user_data['id']}@gl.com"
    sample_user_data["bolsista"] = True
    sample_user_data["tipo_bolsa"] = "integral"
    sample_user_data["inicio_bolsa"] = "2024-01-01"
    sample_user_data["fim_bolsa"] = "2024-12-31"

    data = _create_user(client, auth_headers, sample_user_data)
    assert data["bolsista"] is True
    assert data["tipo_bolsa"] == "integral"


def test_non_bolsista_without_bolsa_fields(
    client: FlaskClient, auth_headers: dict[str, str], sample_user_data: dict[str, Any]
) -> None:
    """Test that when bolsista=false, bolsa fields can be null"""
    sample_user_data["id"] = random.randint(1, 1000000)
    sample_user_data["email"] = f"nonbolsista{sample_user_data['id']}@gl.com"
    sample_user_data["bolsista"] = False
    sample_user_data["tipo_bolsa"] = None
    sample_user_data["inicio_bolsa"] = None
    sample_user_data["fim_bolsa"] = None

    data = _create_user(client, auth_headers, sample_user_data)
    assert data["bolsista"] is False


def test_user_update_with_individual_address_fields(
    client: FlaskClient, auth_headers: dict[str, str], sample_user_data: dict[str, Any]
) -> None:
    """Test that address update works with individual fields, not Endereco object"""
    sample_user_data["id"] = random.randint(1, 1000000)
    sample_user_data["email"] = f"addressfields{sample_user_data['id']}@gl.com"

    created_user = _create_user(client, auth_headers, sample_user_data)
    user_id = created_user["id"]

    # Update with individual address fields
    update_data = {
        "logradouro": "Nova Rua",
        "numero": "999",
        "complemento": "Apto 101",
        "bairro": "Novo Bairro",
        "cep": "99999-999",
        "cidade": "Nova Cidade",
        "estado": "SP",
    }
    response = client.put(
        f"/api/user/{user_id}", json=update_data, headers=auth_headers
    )

    assert response.status_code == 200
    data = get_success_data(response)
    assert data is not None
    assert data["endereco"]["logradouro"] == "Nova Rua"
    assert data["endereco"]["numero"] == "999"
    assert data["endereco"]["complemento"] == "Apto 101"
    assert data["endereco"]["bairro"] == "Novo Bairro"
    assert data["endereco"]["cep"] == "99999-999"
    assert data["endereco"]["cidade"] == "Nova Cidade"
    assert data["endereco"]["estado"] == "SP"


class TestUserOpcoes:
    def test_lista_usuarios_ativos_para_qualquer_autenticado(self, client, estagiario_auth_headers):
        data = get_success_data(client.get("/api/user/opcoes", headers=estagiario_auth_headers))
        nomes = [u["nome"] for u in data["items"]]
        assert len(nomes) >= 2
        assert nomes == sorted(nomes)
        assert {"id", "nome", "urole"} <= set(data["items"][0].keys())

    def test_exige_autenticacao(self, client):
        assert client.get("/api/user/opcoes").status_code == 401


class TestUsuarioUnidades:
    """Vínculo usuário↔unidade no cadastro (story f4-usuario-vinculo)."""

    def _payload(self, sample_user_data: dict[str, Any]) -> dict[str, Any]:
        sample_user_data["id"] = random.randint(1, 1000000)
        sample_user_data["email"] = f"unidade{sample_user_data['id']}@gl.com"
        return sample_user_data

    def test_create_sem_unidades_e_recusado(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        sample_user_data: dict[str, Any],
    ) -> None:
        payload = self._payload(sample_user_data)
        payload.pop("unidade_ids")

        response = client.post("/api/user/", json=payload, headers=auth_headers)

        assert response.status_code == 400

    def test_create_com_lista_vazia_e_recusado(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        sample_user_data: dict[str, Any],
    ) -> None:
        payload = self._payload(sample_user_data)
        payload["unidade_ids"] = []

        response = client.post("/api/user/", json=payload, headers=auth_headers)

        assert response.status_code == 400

    def test_create_com_unidade_inexistente_e_recusado(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        sample_user_data: dict[str, Any],
    ) -> None:
        payload = self._payload(sample_user_data)
        payload["unidade_ids"] = [9999]

        response = client.post("/api/user/", json=payload, headers=auth_headers)

        assert response.status_code == 400

    def test_create_vincula_e_get_devolve_unidades(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        sample_user_data: dict[str, Any],
    ) -> None:
        payload = self._payload(sample_user_data)
        payload["unidade_ids"] = [1, 2]

        created = _create_user(client, auth_headers, payload)
        assert [u["sigla"] for u in created["unidades"]] == ["BH", "NL"]

        response = client.get(f"/api/user/{created['id']}", headers=auth_headers)

        assert response.status_code == 200
        data = get_success_data(response)
        assert [u["sigla"] for u in data["unidades"]] == ["BH", "NL"]

    def test_update_troca_o_vinculo(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        sample_user_data: dict[str, Any],
    ) -> None:
        payload = self._payload(sample_user_data)
        payload["unidade_ids"] = [1]
        created = _create_user(client, auth_headers, payload)

        response = client.put(
            f"/api/user/{created['id']}",
            json={"unidade_ids": [2]},
            headers=auth_headers,
        )

        assert response.status_code == 200
        data = get_success_data(response)
        assert [u["sigla"] for u in data["unidades"]] == ["NL"]

    def test_update_sem_unidade_ids_preserva_o_vinculo(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        sample_user_data: dict[str, Any],
    ) -> None:
        """Update parcial (só o nome) não pode zerar as unidades."""
        payload = self._payload(sample_user_data)
        payload["unidade_ids"] = [1, 2]
        created = _create_user(client, auth_headers, payload)

        response = client.put(
            f"/api/user/{created['id']}",
            json={"nome": "Nome Trocado"},
            headers=auth_headers,
        )

        assert response.status_code == 200
        data = get_success_data(response)
        assert data["nome"] == "Nome Trocado"
        assert [u["sigla"] for u in data["unidades"]] == ["BH", "NL"]

    def test_update_com_lista_vazia_e_recusado(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        sample_user_data: dict[str, Any],
    ) -> None:
        payload = self._payload(sample_user_data)
        created = _create_user(client, auth_headers, payload)

        response = client.put(
            f"/api/user/{created['id']}",
            json={"unidade_ids": []},
            headers=auth_headers,
        )

        assert response.status_code == 400
        depois = get_success_data(
            client.get(f"/api/user/{created['id']}", headers=auth_headers)
        )
        assert [u["sigla"] for u in depois["unidades"]] == ["BH"]

    def test_admin_nao_remove_a_propria_ultima_unidade(
        self, client: FlaskClient, auth_headers: dict[str, str]
    ) -> None:
        eu = get_success_data(client.get("/api/user/me", headers=auth_headers))

        response = client.put(
            f"/api/user/{eu['id']}",
            json={"unidade_ids": []},
            headers=auth_headers,
        )

        assert response.status_code == 400
        assert "última unidade" in response.get_json()["error"]["message"]

        depois = get_success_data(client.get("/api/user/me", headers=auth_headers))
        assert [u["sigla"] for u in depois["unidades"]] == ["BH", "NL"]

    def test_update_me_ignora_unidade_ids(
        self, client: FlaskClient, non_admin_auth_headers: dict[str, str]
    ) -> None:
        """Usuário comum não se auto-vincula a outra unidade pelo próprio perfil."""
        response = client.put(
            "/api/user/me",
            json={"unidade_ids": [1, 2]},
            headers=non_admin_auth_headers,
        )

        assert response.status_code == 200
        data = get_success_data(response)
        assert [u["sigla"] for u in data["unidades"]] == ["BH"]


class TestUsuarioFiltroPorUnidade:
    """`?unidade=ativa` na listagem (story f3-usuarios-filtro-unidade-api)."""

    def _criar(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        sample_user_data: dict[str, Any],
        unidade_ids: list[int],
        sufixo: str,
    ) -> dict[str, Any]:
        payload = dict(sample_user_data)
        payload["id"] = random.randint(1, 1000000)
        payload["email"] = f"filtro{sufixo}{payload['id']}@gl.com"
        payload["unidade_ids"] = unidade_ids
        return _create_user(client, auth_headers, payload)

    def _emails(self, response) -> list[str]:
        data = get_success_data(response)
        return [u["email"] for u in data["items"]]

    def test_sem_parametro_traz_das_duas_unidades(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        sample_user_data: dict[str, Any],
    ) -> None:
        so_bh = self._criar(client, auth_headers, sample_user_data, [1], "bh")
        so_nl = self._criar(client, auth_headers, sample_user_data, [2], "nl")

        response = client.get("/api/user/?per_page=1000", headers=auth_headers)

        assert response.status_code == 200
        emails = self._emails(response)
        assert so_bh["email"] in emails
        assert so_nl["email"] in emails

    def test_unidade_ativa_traz_so_os_da_unidade_do_header(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        sample_user_data: dict[str, Any],
    ) -> None:
        so_bh = self._criar(client, auth_headers, sample_user_data, [1], "bh")
        so_nl = self._criar(client, auth_headers, sample_user_data, [2], "nl")

        response = client.get(
            "/api/user/?per_page=1000&unidade=ativa", headers=auth_headers
        )

        assert response.status_code == 200
        emails = self._emails(response)
        assert so_bh["email"] in emails
        assert so_nl["email"] not in emails

    def test_unidade_ativa_acompanha_o_header_da_outra_unidade(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        auth_headers_nl: dict[str, str],
        sample_user_data: dict[str, Any],
    ) -> None:
        so_bh = self._criar(client, auth_headers, sample_user_data, [1], "bh")
        so_nl = self._criar(client, auth_headers, sample_user_data, [2], "nl")

        response = client.get(
            "/api/user/?per_page=1000&unidade=ativa", headers=auth_headers_nl
        )

        assert response.status_code == 200
        emails = self._emails(response)
        assert so_nl["email"] in emails
        assert so_bh["email"] not in emails

    def test_total_da_paginacao_reflete_o_filtro(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        sample_user_data: dict[str, Any],
    ) -> None:
        """O filtro entra na consulta: o total tem de cair, não só a página."""
        self._criar(client, auth_headers, sample_user_data, [1], "bh")
        self._criar(client, auth_headers, sample_user_data, [2], "nl")

        todos = get_success_data(
            client.get("/api/user/?per_page=1000", headers=auth_headers)
        )
        filtrados = get_success_data(
            client.get("/api/user/?per_page=1000&unidade=ativa", headers=auth_headers)
        )
        primeira_pagina = get_success_data(
            client.get("/api/user/?per_page=1&unidade=ativa", headers=auth_headers)
        )

        assert filtrados["total"] < todos["total"]
        assert filtrados["total"] == len(filtrados["items"])
        assert primeira_pagina["total"] == filtrados["total"]
        assert len(primeira_pagina["items"]) == 1


def test_busca_usuario_por_email_respeita_status_papel_e_paginacao(
    client, auth_headers, sample_user_data,
):
    payload = {**sample_user_data, 'nome': 'Nome sem o termo pesquisado', 'email': 'busca.email@example.test'}
    user = _create_user(client, auth_headers, payload)
    def search(**filters):
        response = client.get('/api/user/', query_string={'search': 'BUSCA.EMAIL@', 'per_page': 1, **filters}, headers=auth_headers)
        assert response.status_code == 200
        return get_success_data(response)
    found = search()
    assert found['total'] == 1
    assert [item['id'] for item in found['items']] == [user['id']]
    assert search(funcao='admin')['total'] == 0
    assert client.delete(f'/api/user/{user["id"]}', headers=auth_headers).status_code == 200
    assert search()['total'] == 0
    assert search(show_inactive='true')['total'] == 1


# Auditoria 28/11/2026: perfil próprio e troca de senha.
from tests.api.conftest import criar_usuario, headers_para  # noqa: E402


def test_me_nao_muda_papel(client, app):
    with app.app_context():
        criar_usuario("me_papel@gl.com", "senha12345", "estag_direito", "Me Papel")
    h = headers_para(client, "me_papel@gl.com", "senha12345")
    r = client.put(
        "/api/user/me", json={"urole": "admin", "nome": "Novo Nome"}, headers=h
    )
    assert r.status_code == 200
    me = get_success_data(client.get("/api/user/me", headers=h))
    assert me["urole"] == "estag_direito"
    assert me["nome"] == "Novo Nome"
    assert client.get("/api/user/", headers=h).status_code == 403


def test_troca_propria_senha_exige_senha_atual_mesmo_com_fromadmin(client, app):
    with app.app_context():
        uid = criar_usuario("pw_self@gl.com", "senha12345", "estag_direito", "Pw Self")
    h = headers_para(client, "pw_self@gl.com", "senha12345")
    r = client.put(
        f"/api/user/{uid}/password",
        json={"newPassword": "outra12345", "fromAdmin": True},
        headers=h,
    )
    assert r.status_code == 400
    headers_para(client, "pw_self@gl.com", "senha12345")


def test_troca_propria_senha_com_atual_errada_da_401(client, app):
    with app.app_context():
        uid = criar_usuario("pw_err@gl.com", "senha12345", "estag_direito", "Pw Err")
    h = headers_para(client, "pw_err@gl.com", "senha12345")
    r = client.put(
        f"/api/user/{uid}/password",
        json={"currentPassword": "errada999", "newPassword": "outra12345"},
        headers=h,
    )
    assert r.status_code == 401


def test_troca_propria_senha_com_atual_certa(client, app):
    with app.app_context():
        uid = criar_usuario("pw_ok@gl.com", "senha12345", "estag_direito", "Pw Ok")
    h = headers_para(client, "pw_ok@gl.com", "senha12345")
    r = client.put(
        f"/api/user/{uid}/password",
        json={"currentPassword": "senha12345", "newPassword": "outra12345"},
        headers=h,
    )
    assert r.status_code == 200
    headers_para(client, "pw_ok@gl.com", "outra12345")


def test_senha_curta_recusada(client, app):
    with app.app_context():
        uid = criar_usuario("pw_curta@gl.com", "senha12345", "estag_direito", "Pw Curta")
    h = headers_para(client, "pw_curta@gl.com", "senha12345")
    r = client.put(
        f"/api/user/{uid}/password",
        json={"currentPassword": "senha12345", "newPassword": "x"},
        headers=h,
    )
    assert r.status_code == 400


def test_admin_troca_senha_de_outro_sem_senha_atual(client, app, auth_headers):
    with app.app_context():
        uid = criar_usuario("pw_alvo@gl.com", "senha12345", "estag_direito", "Pw Alvo")
    r = client.put(
        f"/api/user/{uid}/password",
        json={"newPassword": "nova123456", "fromAdmin": True},
        headers=auth_headers,
    )
    assert r.status_code == 200
    headers_para(client, "pw_alvo@gl.com", "nova123456")


def test_admin_nao_troca_a_propria_senha_sem_a_atual(client, app):
    with app.app_context():
        uid = criar_usuario("pw_admin@gl.com", "senha12345", "admin", "Pw Admin")
    h = headers_para(client, "pw_admin@gl.com", "senha12345")
    r = client.put(
        f"/api/user/{uid}/password",
        json={"newPassword": "trocada12345", "fromAdmin": True},
        headers=h,
    )
    assert r.status_code == 400
    headers_para(client, "pw_admin@gl.com", "senha12345")


def test_me_informa_instituicao_do_npj(client, auth_headers) -> None:
    """O front monta "Vínculo com {instituição}" a partir deste campo."""
    from sqlalchemy import update

    from gestaolegal.database import session as db_session_module
    from gestaolegal.database.tables import tenants
    from gestaolegal.utils.request_context import sem_tenant
    from tests.api.conftest import TENANT_DAJ

    def definir(valor):
        session = db_session_module.get_session()
        try:
            with sem_tenant("teste: instituição do NPJ"):
                session.execute(
                    update(tenants).where(tenants.c.id == TENANT_DAJ).values(instituicao=valor)
                )
                session.commit()
        finally:
            session.close()

    def instituicao():
        me = get_success_data(client.get("/api/user/me", headers=auth_headers))
        return me["tenant"]["instituicao"]

    assert instituicao() is None
    definir("Universidade Exemplo")
    try:
        assert instituicao() == "Universidade Exemplo"
    finally:
        definir(None)


class TestUserResponsaveis:
    """Seletor de responsável do evento: qualquer papel lista, sem /api/user."""

    @pytest.fixture
    def cenario(self, app):
        from tests.api.conftest import TENANT_OUTRO

        with app.app_context():
            criar_usuario("resp_ativo@gl.com", "senha12345", "orient", "Resp Ativo")
            criar_usuario(
                "resp_inativo@gl.com", "senha12345", "orient", "Resp Inativo", status=False
            )
            criar_usuario(
                "resp_outro@gl.com", "senha12345", "orient", "Resp Outro NPJ",
                tenant_id=TENANT_OUTRO,
            )

    @pytest.mark.parametrize(
        "urole", ["admin", "prof", "orient", "estag_direito", "colab_proj", "colab_ext"]
    )
    def test_cada_papel_lista_so_ativos_do_tenant(self, client, app, cenario, urole):
        email = f"papel_{urole}@gl.com"
        with app.app_context():
            criar_usuario(email, "senha12345", urole, f"Papel {urole}")
        h = headers_para(client, email, "senha12345")

        data = get_success_data(
            client.get("/api/user/responsaveis?search=Resp&per_page=100", headers=h)
        )
        assert [u["nome"] for u in data["items"]] == ["Resp Ativo"]
        assert set(data["items"][0]) == {"id", "nome", "urole"}
        assert data["total"] == 1 and data["total_pages"] == 1
        # A listagem completa continua só do admin.
        esperado = 200 if urole == "admin" else 403
        assert client.get("/api/user/", headers=h).status_code == esperado

    def test_busca_nao_casa_por_email(self, client, cenario, estagiario_auth_headers):
        data = get_success_data(
            client.get("/api/user/responsaveis?search=resp_ativo@", headers=estagiario_auth_headers)
        )
        assert data["items"] == []

    def test_pagina(self, client, cenario, estagiario_auth_headers):
        data = get_success_data(
            client.get("/api/user/responsaveis?per_page=1&page=2", headers=estagiario_auth_headers)
        )
        assert len(data["items"]) == 1
        assert data["total"] >= 2 and data["page"] == 2

    def test_pagina_alem_do_fim_mantem_o_total(self, client, cenario, estagiario_auth_headers):
        data = get_success_data(
            client.get("/api/user/responsaveis?search=Resp&page=5", headers=estagiario_auth_headers)
        )
        assert data["items"] == []
        assert data["total"] == 1 and data["total_pages"] == 1 and data["page"] == 5

    def test_exige_autenticacao(self, client):
        assert client.get("/api/user/responsaveis").status_code == 401
