"""Usuários embutidos em respostas de terceiros saem resumidos (issue #477).

Quem abre um caso, evento, processo etc. vê de orientador, estagiário e demais
só id, nome, papel e e-mail; CPF, RG, nascimento e endereço ficam no perfil,
servido apenas ao admin e ao próprio usuário.
"""

from typing import Any

from flask.testing import FlaskClient

from tests.api.conftest import get_success_data

CAMPOS_RESUMO = {"id", "nome", "urole", "email"}


def _resumido(usuario: Any) -> None:
    assert isinstance(usuario, dict), usuario
    assert set(usuario) == CAMPOS_RESUMO, sorted(usuario)


def test_usuarios_de_terceiros_saem_resumidos(
    client: FlaskClient,
    auth_headers: dict[str, str],
    estagiario_auth_headers: dict[str, str],
    sample_caso_data: dict[str, Any],
    sample_orientacao_data: dict[str, Any],
) -> None:
    id_estagiario = get_success_data(
        client.get("/api/user/me", headers=estagiario_auth_headers)
    )["id"]
    caso_id = get_success_data(
        client.post(
            "/api/caso/",
            json={**sample_caso_data, "id_orientador": 1, "id_estagiario": id_estagiario},
            headers=auth_headers,
        )
    )["id"]
    # A alteração grava histórico e "modificado_por".
    assert (
        client.put(
            f"/api/caso/{caso_id}",
            json={**sample_caso_data, "id_orientador": 1, "id_estagiario": id_estagiario,
                  "id_colaborador": 1, "descricao": "alterado"},
            headers=auth_headers,
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/caso/{caso_id}/processos",
            json={"especie": "Ação", "status": True},
            headers=auth_headers,
        ).status_code
        == 201
    )
    evento_id = get_success_data(
        client.post(
            f"/api/caso/{caso_id}/eventos",
            data={"tipo": "Audiência", "data_evento": "2026-06-20",
                  "descricao": "Audiência", "status": "true",
                  "id_usuario_responsavel": str(id_estagiario)},
            headers=auth_headers,
            content_type="multipart/form-data",
        )
    )["id"]
    lembrete_id = get_success_data(
        client.post(
            f"/api/caso/{caso_id}/lembretes",
            json={"id_usuario": id_estagiario, "data_lembrete": "2026-09-15T00:00:00",
                  "descricao": "Protocolar"},
            headers=auth_headers,
        )
    )["id"]
    orientacao_id = get_success_data(
        client.post(
            "/api/orientacao_juridica/", json=sample_orientacao_data, headers=auth_headers
        )
    )["id"]

    # Visto pelo estagiário ligado ao caso, não pelo admin.
    def ver(url: str) -> Any:
        resposta = client.get(url, headers=estagiario_auth_headers)
        assert resposta.status_code == 200, (url, resposta.get_json())
        return get_success_data(resposta)

    caso = ver(f"/api/caso/{caso_id}")
    for papel in ("usuario_responsavel", "criado_por", "orientador", "estagiario",
                  "colaborador", "modificado_por"):
        _resumido(caso[papel])
    assert caso["processos"]
    for processo in caso["processos"]:
        _resumido(processo["criado_por"])

    listagem = ver(f"/api/caso/?search=&per_page=100")["items"]
    item = next(c for c in listagem if c["id"] == caso_id)
    for papel in ("usuario_responsavel", "orientador", "estagiario"):
        if item.get(papel) is not None:
            _resumido(item[papel])

    for processo in ver(f"/api/caso/{caso_id}/processos")["items"]:
        _resumido(processo["criado_por"])
        _resumido(ver(f"/api/processos/{processo['id']}")["criado_por"])

    evento = ver(f"/api/caso/{caso_id}/eventos/{evento_id}")
    _resumido(evento["criado_por"])
    _resumido(evento["usuario_responsavel"])

    lembrete = ver(f"/api/caso/{caso_id}/lembretes/{lembrete_id}")
    _resumido(lembrete["criador"])
    _resumido(lembrete["usuario"])
    for item in ver(f"/api/caso/{caso_id}/lembretes"):
        _resumido(item["usuario"])

    historico = ver(f"/api/caso/{caso_id}/historico")["items"]
    assert historico
    for item in historico:
        _resumido(item["usuario"])

    _resumido(ver(f"/api/orientacao_juridica/{orientacao_id}")["usuario"])
    for item in ver("/api/orientacao_juridica/")["items"]:
        if item.get("usuario") is not None:
            _resumido(item["usuario"])


def test_proprio_perfil_continua_completo(
    client: FlaskClient, estagiario_auth_headers: dict[str, str]
) -> None:
    me = get_success_data(client.get("/api/user/me", headers=estagiario_auth_headers))
    assert {"cpf", "rg", "nascimento", "endereco"} <= set(me)
