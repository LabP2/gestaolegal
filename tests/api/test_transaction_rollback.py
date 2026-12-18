from typing import Any

from flask.testing import FlaskClient

from tests.api.conftest import get_success_data


class TestServiceTransactionIntegration:
    """Test that service operations complete successfully with transactions"""

    def test_orientacao_create_with_atendidos_succeeds(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        sample_orientacao_data: dict[str, Any],
        sample_atendido_data: dict[str, Any],
    ) -> None:
        """Test that creating orientacao with atendidos works correctly"""
        atendido_response = client.post(
            "/api/atendido/", json=sample_atendido_data, headers=auth_headers
        )
        assert atendido_response.status_code == 201
        atendido_data = get_success_data(atendido_response)
        assert atendido_data is not None
        atendido_id = atendido_data["id"]

        orientacao_data = {
            **sample_orientacao_data,
            "atendidos_ids": [atendido_id],
        }

        response = client.post(
            "/api/orientacao_juridica/",
            json=orientacao_data,
            headers=auth_headers,
        )

        assert response.status_code == 201
        assert get_success_data(response) is not None

    def test_caso_create_with_clients_succeeds(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        sample_caso_data: dict[str, Any],
        sample_atendido_data: dict[str, Any],
    ) -> None:
        """Test that creating caso with clients works correctly"""
        atendido_response = client.post(
            "/api/atendido/", json=sample_atendido_data, headers=auth_headers
        )
        assert atendido_response.status_code == 201
        atendido_data = get_success_data(atendido_response)
        assert atendido_data is not None
        atendido_id = atendido_data["id"]

        caso_data = {
            **sample_caso_data,
            "ids_clientes": [atendido_id],
        }

        response = client.post("/api/caso/", json=caso_data, headers=auth_headers)
        assert response.status_code == 201
        caso_data_response = get_success_data(response)
        assert caso_data_response is not None
        caso_id = caso_data_response["id"]
        get_response = client.get(f"/api/caso/{caso_id}", headers=auth_headers)
        assert get_response.status_code == 200
        caso_full = get_success_data(get_response)
        assert caso_full is not None
        assert len(caso_full["clientes"]) == 1

    def test_orientacao_update_with_atendidos_succeeds(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        sample_orientacao_data: dict[str, Any],
        sample_atendido_data: dict[str, Any],
    ) -> None:
        """Test that updating orientacao with atendidos works correctly"""
        create_response = client.post(
            "/api/orientacao_juridica/",
            json=sample_orientacao_data,
            headers=auth_headers,
        )
        assert create_response.status_code == 201
        orientacao_data = get_success_data(create_response)
        assert orientacao_data is not None
        orientacao_id = orientacao_data["id"]

        atendido_response = client.post(
            "/api/atendido/", json=sample_atendido_data, headers=auth_headers
        )
        assert atendido_response.status_code == 201
        atendido_data = get_success_data(atendido_response)
        assert atendido_data is not None
        atendido_id = atendido_data["id"]

        update_data = {
            "descricao": "Updated description",
            "atendidos_ids": [atendido_id],
        }

        response = client.put(
            f"/api/orientacao_juridica/{orientacao_id}",
            json=update_data,
            headers=auth_headers,
        )

        assert response.status_code == 200
        updated = get_success_data(response)
        assert updated is not None
        assert updated["descricao"] == "<p>Updated description</p>"

    def test_caso_update_with_clients_succeeds(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        sample_caso_data: dict[str, Any],
        sample_atendido_data: dict[str, Any],
    ) -> None:
        """Test that updating caso with clients works correctly"""
        create_response = client.post(
            "/api/caso/", json=sample_caso_data, headers=auth_headers
        )
        assert create_response.status_code == 201
        caso_data = get_success_data(create_response)
        assert caso_data is not None
        caso_id = caso_data["id"]

        atendido_response = client.post(
            "/api/atendido/", json=sample_atendido_data, headers=auth_headers
        )
        assert atendido_response.status_code == 201
        atendido_data = get_success_data(atendido_response)
        assert atendido_data is not None
        atendido_id = atendido_data["id"]

        update_data = {"ids_clientes": [atendido_id]}

        response = client.put(
            f"/api/caso/{caso_id}", json=update_data, headers=auth_headers
        )

        assert response.status_code == 200
        updated_caso = get_success_data(response)
        assert updated_caso is not None
        get_response = client.get(f"/api/caso/{caso_id}", headers=auth_headers)
        assert get_response.status_code == 200
        caso_full = get_success_data(get_response)
        assert caso_full is not None
        assert len(caso_full["clientes"]) == 1


class TestTransactionIsolation:
    """Test transaction isolation between concurrent operations"""

    def test_concurrent_orientacao_creates_are_isolated(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        sample_orientacao_data: dict[str, Any],
    ) -> None:
        """Test that concurrent creates don't interfere with each other"""
        response1 = client.post(
            "/api/orientacao_juridica/",
            json={**sample_orientacao_data, "area_direito": "penal"},
            headers=auth_headers,
        )

        response2 = client.post(
            "/api/orientacao_juridica/",
            json={**sample_orientacao_data, "area_direito": "civil"},
            headers=auth_headers,
        )

        assert response1.status_code == 201
        assert response2.status_code == 201
        data1 = get_success_data(response1)
        data2 = get_success_data(response2)
        assert data1 is not None and data2 is not None
        assert data1["id"] != data2["id"]
        assert data1["area_direito"] == "penal"
        assert data2["area_direito"] == "civil"

    def test_concurrent_caso_creates_are_isolated(
        self,
        client: FlaskClient,
        auth_headers: dict[str, str],
        sample_caso_data: dict[str, Any],
    ) -> None:
        """Test that concurrent caso creates don't interfere with each other"""
        response1 = client.post(
            "/api/caso/",
            json={**sample_caso_data, "area_direito": "penal"},
            headers=auth_headers,
        )

        response2 = client.post(
            "/api/caso/",
            json={**sample_caso_data, "area_direito": "trabalhista"},
            headers=auth_headers,
        )

        assert response1.status_code == 201
        assert response2.status_code == 201
        caso1 = get_success_data(response1)
        caso2 = get_success_data(response2)
        assert caso1 is not None and caso2 is not None
        assert caso1["id"] != caso2["id"]
        assert caso1["area_direito"] == "penal"
        assert caso2["area_direito"] == "trabalhista"


# Auditoria 28/11/2026: um errorhandler que trata a exceção faz o teardown
# receber exception=None; sem o rollback do after_request, o commit gravava
# a escrita parcial de uma requisição respondida com erro.


def test_lote_de_presenca_com_id_invalido_nao_grava_nada(
    client: FlaskClient, auth_headers: dict[str, str], app
) -> None:
    from datetime import datetime, timedelta

    from sqlalchemy import select

    from gestaolegal.database.session import get_session
    from gestaolegal.database.tables import registro_entrada
    from gestaolegal.utils.request_context import sem_tenant
    from tests.api.conftest import TEST_ADMIN_EMAIL
    from tests.api.test_presenca_api import _id_do_usuario, _inserir_registro

    uid = _id_do_usuario(app, TEST_ADMIN_EMAIL)
    ontem = datetime.now() - timedelta(days=1)
    pid = _inserir_registro(
        app, uid, ontem.replace(hour=9), ontem.replace(hour=12), status=False
    )
    r = client.post(
        "/api/presenca/confirmacao",
        json={
            "presencas": [
                {"id": pid, "confirmacao": "confirmar"},
                {"id": 999999, "confirmacao": "confirmar"},
            ]
        },
        headers=auth_headers,
    )
    assert r.status_code == 404
    with app.app_context(), sem_tenant("teste: leitura direta"):
        confirmacao = get_session().execute(
            select(registro_entrada.c.confirmacao).where(registro_entrada.c.id == pid)
        ).scalar()
    assert confirmacao == "aberto"


def test_edicao_de_processo_recusada_nao_troca_partes(
    client: FlaskClient, auth_headers: dict[str, str]
) -> None:
    from tests.api.test_processos_avulsos import parte, processo_sem_caso

    a, b = parte(client, auth_headers), parte(client, auth_headers)
    p1 = processo_sem_caso(client, auth_headers, [a["id"]])
    p2 = processo_sem_caso(client, auth_headers, [a["id"]])
    r = client.put(
        f"/api/processos/{p2['id']}",
        json={"numero": p1["numero"], "partes": [{"id_atendido": b["id"], "lado": "representado"}]},
        headers=auth_headers,
    )
    assert r.status_code == 400
    d = get_success_data(client.get(f"/api/processos/{p2['id']}", headers=auth_headers))
    assert [x["id_atendido"] for x in d["partes"]] == [a["id"]]
