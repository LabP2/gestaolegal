"""Indeferimento em massa, data de desligamento e regras de CPF."""
from typing import Any

from flask.testing import FlaskClient

from gestaolegal.utils.cpf import cpf_valido
from tests.api.conftest import cpf_novo, get_success_data


def test_cpf_novo_gera_cpfs_validos_e_distintos() -> None:
    cpfs = {cpf_novo() for _ in range(50)}
    assert len(cpfs) == 50 and all(cpf_valido(c) for c in cpfs)


# --- Indeferimento em massa ---------------------------------------------------


def _casos(client: FlaskClient, headers: dict[str, str], dados: dict[str, Any], n: int) -> list[int]:
    ids = []
    for _ in range(n):
        r = client.post("/api/caso/", json=dados, headers=headers)
        assert r.status_code == 201
        ids.append(get_success_data(r)["id"])
    return ids


def _situacao(client: FlaskClient, headers: dict[str, str], caso_id: int) -> dict[str, Any]:
    return get_success_data(client.get(f"/api/caso/{caso_id}", headers=headers))


def test_indeferir_lote_grava_justificativa_e_historico(
    client: FlaskClient, auth_headers: dict[str, str], sample_caso_data: dict[str, Any]
) -> None:
    ids = _casos(client, auth_headers, sample_caso_data, 3)

    r = client.post(
        "/api/caso/indeferir-lote",
        json={"ids": ids, "justif_indeferimento": "  Cadastro em duplicidade  "},
        headers=auth_headers,
    )

    assert r.status_code == 200
    assert get_success_data(r)["total"] == 3
    for caso_id in ids:
        caso = _situacao(client, auth_headers, caso_id)
        assert caso["situacao_deferimento"] == "indeferido"
        assert caso["justif_indeferimento"] == "Cadastro em duplicidade"
        historico = client.get(f"/api/caso/{caso_id}/historico", headers=auth_headers)
        assert "Caso indeferido: Cadastro em duplicidade" in historico.get_data(as_text=True)


def test_indeferir_lote_exige_admin(
    client: FlaskClient,
    auth_headers: dict[str, str],
    estagiario_auth_headers: dict[str, str],
    sample_caso_data: dict[str, Any],
) -> None:
    ids = _casos(client, auth_headers, sample_caso_data, 1)
    corpo = {"ids": ids, "justif_indeferimento": "x"}

    assert client.post("/api/caso/indeferir-lote", json=corpo).status_code == 401
    r = client.post("/api/caso/indeferir-lote", json=corpo, headers=estagiario_auth_headers)

    assert r.status_code == 403
    assert _situacao(client, auth_headers, ids[0])["situacao_deferimento"] != "indeferido"


def test_indeferir_lote_recusa_corpo_invalido(
    client: FlaskClient, auth_headers: dict[str, str], sample_caso_data: dict[str, Any]
) -> None:
    ids = _casos(client, auth_headers, sample_caso_data, 1)
    for corpo in (
        {"ids": ids, "justif_indeferimento": "   "},
        {"ids": ids},
        {"ids": [], "justif_indeferimento": "x"},
        {"ids": "1", "justif_indeferimento": "x"},
        {"ids": [True], "justif_indeferimento": "x"},
    ):
        r = client.post("/api/caso/indeferir-lote", json=corpo, headers=auth_headers)
        assert r.status_code == 400, corpo
    assert _situacao(client, auth_headers, ids[0])["situacao_deferimento"] != "indeferido"


def test_indeferir_lote_com_caso_de_outra_unidade_nao_grava_nada(
    client: FlaskClient,
    auth_headers: dict[str, str],
    auth_headers_nl: dict[str, str],
    sample_caso_data: dict[str, Any],
) -> None:
    daqui = _casos(client, auth_headers, sample_caso_data, 2)
    de_la = _casos(client, auth_headers_nl, sample_caso_data, 1)

    r = client.post(
        "/api/caso/indeferir-lote",
        json={"ids": [*daqui, *de_la], "justif_indeferimento": "x"},
        headers=auth_headers,
    )

    assert r.status_code == 404
    for caso_id in daqui:
        assert _situacao(client, auth_headers, caso_id)["situacao_deferimento"] != "indeferido"
        historico = client.get(f"/api/caso/{caso_id}/historico", headers=auth_headers)
        assert "Caso indeferido" not in historico.get_data(as_text=True)


# --- Data de desligamento -----------------------------------------------------


def _usuario(client: FlaskClient, headers: dict[str, str], dados: dict[str, Any], email: str) -> int:
    r = client.post("/api/user/", json={**dados, "email": email}, headers=headers)
    assert r.status_code == 201, r.get_data(as_text=True)
    return get_success_data(r)["id"]


def test_desativar_grava_data_de_desligamento_e_reativar_limpa(
    client: FlaskClient, auth_headers: dict[str, str], sample_user_data: dict[str, Any]
) -> None:
    uid = _usuario(client, auth_headers, sample_user_data, "desligamento@gl.com")

    assert client.delete(f"/api/user/{uid}?data_saida=2026-11-30", headers=auth_headers).status_code == 200
    user = get_success_data(client.get(f"/api/user/{uid}", headers=auth_headers))
    assert user["status"] is False
    assert "30 Nov 2026" in user["data_saida"] or user["data_saida"].startswith("2026-11-30")

    assert client.post(f"/api/user/{uid}/reativar", headers=auth_headers).status_code == 200
    user = get_success_data(client.get(f"/api/user/{uid}", headers=auth_headers))
    assert user["status"] is True and user["data_saida"] is None


def test_desativar_sem_data_nao_mexe_na_data_e_data_invalida_nao_desativa(
    client: FlaskClient, auth_headers: dict[str, str], sample_user_data: dict[str, Any]
) -> None:
    uid = _usuario(client, auth_headers, sample_user_data, "semdata@gl.com")

    assert client.delete(f"/api/user/{uid}?data_saida=ontem", headers=auth_headers).status_code == 400
    assert get_success_data(client.get(f"/api/user/{uid}", headers=auth_headers))["status"] is True

    assert client.delete(f"/api/user/{uid}", headers=auth_headers).status_code == 200
    user = get_success_data(client.get(f"/api/user/{uid}", headers=auth_headers))
    assert user["status"] is False and user["data_saida"] is None


# --- CPF ----------------------------------------------------------------------


def test_atendido_recusa_cpf_invalido_e_duplicado_na_unidade(
    client: FlaskClient,
    auth_headers: dict[str, str],
    auth_headers_nl: dict[str, str],
    sample_atendido_data: dict[str, Any],
) -> None:
    invalido = client.post(
        "/api/atendido/", json={**sample_atendido_data, "cpf": "123.456.789-00"}, headers=auth_headers
    )
    assert invalido.status_code == 400
    assert invalido.get_json()["error"]["details"]["field"] == "cpf"

    primeiro = client.post("/api/atendido/", json=sample_atendido_data, headers=auth_headers)
    assert primeiro.status_code == 201
    existente = get_success_data(primeiro)["id"]

    # Mesmo CPF sem pontuação: a comparação é pelos dígitos.
    so_digitos = "".join(c for c in sample_atendido_data["cpf"] if c.isdigit())
    repetido = client.post(
        "/api/atendido/", json={**sample_atendido_data, "cpf": so_digitos}, headers=auth_headers
    )
    assert repetido.status_code == 400
    assert repetido.get_json()["error"]["details"] == {"field": "cpf", "existente_id": existente}

    simplificado = client.post(
        "/api/atendido/simplificado", json={"nome": "Parte repetida", "cpf": so_digitos}, headers=auth_headers
    )
    assert simplificado.status_code == 400

    # Outra unidade é outro cadastro: o mesmo CPF passa.
    outra = client.post("/api/atendido/", json=sample_atendido_data, headers=auth_headers_nl)
    assert outra.status_code == 201


def test_atendido_troca_de_cpf_confere_e_edicao_sem_trocar_passa(
    client: FlaskClient, auth_headers: dict[str, str], sample_atendido_data: dict[str, Any]
) -> None:
    a = get_success_data(client.post("/api/atendido/", json=sample_atendido_data, headers=auth_headers))
    b = get_success_data(
        client.post("/api/atendido/", json={**sample_atendido_data, "cpf": cpf_novo()}, headers=auth_headers)
    )

    mesma = client.put(
        f"/api/atendido/{b['id']}", json={"nome": "Outro nome", "cpf": b["cpf"]}, headers=auth_headers
    )
    assert mesma.status_code == 200

    troca = client.put(f"/api/atendido/{b['id']}", json={"cpf": a["cpf"]}, headers=auth_headers)
    assert troca.status_code == 400
    assert troca.get_json()["error"]["details"]["existente_id"] == a["id"]

    repres = client.put(
        f"/api/atendido/{b['id']}", json={"cpf_repres_legal": "111.111.111-11"}, headers=auth_headers
    )
    assert repres.status_code == 400


def test_edicao_de_assistido_tambem_confere_o_cpf(
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_atendido_data: dict[str, Any],
    sample_assistido_data: dict[str, Any],
) -> None:
    a = get_success_data(client.post("/api/atendido/", json=sample_atendido_data, headers=auth_headers))
    b = get_success_data(
        client.post("/api/atendido/", json={**sample_atendido_data, "cpf": cpf_novo()}, headers=auth_headers)
    )
    tornar = client.post(
        f"/api/atendido/{b['id']}/tornar-assistido", json=sample_assistido_data, headers=auth_headers
    )
    assert tornar.status_code in (200, 201)

    # A tela de assistido grava por esta rota, não pelo PUT do atendido.
    troca = client.put(f"/api/atendido/{b['id']}/assistido", json={"cpf": a["cpf"]}, headers=auth_headers)
    assert troca.status_code == 400
    assert troca.get_json()["error"]["details"]["existente_id"] == a["id"]

    mesma = client.put(
        f"/api/atendido/{b['id']}/assistido", json={"cpf": b["cpf"], "profissao": "Outra"}, headers=auth_headers
    )
    assert mesma.status_code == 200


def test_usuario_recusa_cpf_invalido_e_duplicado(
    client: FlaskClient, auth_headers: dict[str, str], sample_user_data: dict[str, Any]
) -> None:
    invalido = client.post(
        "/api/user/", json={**sample_user_data, "email": "cpfruim@gl.com", "cpf": "123.456.789-00"},
        headers=auth_headers,
    )
    assert invalido.status_code == 400

    uid = _usuario(client, auth_headers, sample_user_data, "cpf1@gl.com")
    repetido = client.post(
        "/api/user/", json={**sample_user_data, "email": "cpf2@gl.com"}, headers=auth_headers
    )
    assert repetido.status_code == 400
    assert repetido.get_json()["error"]["details"] == {"field": "cpf", "existente_id": uid}

    outro = _usuario(client, auth_headers, {**sample_user_data, "cpf": cpf_novo()}, "cpf3@gl.com")
    troca = client.put(f"/api/user/{outro}", json={"cpf": sample_user_data["cpf"]}, headers=auth_headers)
    assert troca.status_code == 400
    # Editar sem trocar o CPF continua valendo, mesmo reenviando o mesmo valor.
    mesma = client.put(
        f"/api/user/{uid}", json={"nome": "Nome novo", "cpf": sample_user_data["cpf"]}, headers=auth_headers
    )
    assert mesma.status_code == 200


def test_usuario_antigo_com_cpf_invalido_segue_editavel(
    client: FlaskClient, auth_headers: dict[str, str]
) -> None:
    # O admin dos testes é gravado direto no banco, com CPF que não passa na validação.
    eu = get_success_data(client.get("/api/user/me", headers=auth_headers))
    assert not cpf_valido(eu["cpf"])

    r = client.put(
        f"/api/user/{eu['id']}", json={"profissao": "Administrador", "cpf": eu["cpf"]}, headers=auth_headers
    )

    assert r.status_code == 200
