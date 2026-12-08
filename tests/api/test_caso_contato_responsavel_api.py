"""Contato dos responsáveis do caso (#324): quem vê o caso vê o contato.

GET /api/caso/<id>/responsaveis/<usuario_id> devolve só nome, papel, e-mail,
telefones e OAB de quem ocupa uma das quatro posições do caso. Vínculo falso,
outra unidade e outro NPJ dão 404; o perfil administrativo segue só do admin.
"""

from typing import Any

import pytest
from flask import Flask
from flask.testing import FlaskClient

from tests.api.conftest import (
    TENANT_OUTRO,
    UNIDADE_OUTRO,
    criar_usuario,
    get_success_data,
    headers_para,
)

PAPEIS = ("admin", "orient", "prof", "estag_direito", "colab_ext", "colab_proj")
SENHA = "senha-contato-123"
OUTRO_EMAIL = "admin@outro-npj.br"
OUTRO_SENHA = "outrasenha123"
CAMPOS = {"id", "nome", "urole", "email", "telefone", "celular", "oab", "posicoes"}


@pytest.fixture
def pessoas(app: Flask) -> dict[str, int]:
    with app.app_context():
        return {
            "orientador": criar_usuario("orient.contato@gl.com", SENHA, "orient", "Orientadora Contato"),
            # Inativo continua consultável: o vínculo com o caso é o que vale.
            "estagiario": criar_usuario(
                "estag.contato@gl.com", SENHA, "estag_direito", "Estagiário Contato", status=False
            ),
            "colaborador": criar_usuario("colab.contato@gl.com", SENHA, "colab_ext", "Colaborador Contato"),
            "estranho": criar_usuario("estranho.contato@gl.com", SENHA, "orient", "Fora do Caso"),
        }


def _caso(client: FlaskClient, headers: dict[str, str], pessoas: dict[str, int]) -> dict[str, Any]:
    resposta = client.post(
        "/api/caso/",
        json={
            "id_usuario_responsavel": pessoas["orientador"],
            "id_orientador": pessoas["orientador"],
            "id_estagiario": pessoas["estagiario"],
            "id_colaborador": pessoas["colaborador"],
            "area_direito": "civel",
            "situacao_deferimento": "ativo",
            "ids_clientes": [],
        },
        headers=headers,
    )
    assert resposta.status_code == 201, resposta.get_json()
    return get_success_data(resposta)


@pytest.fixture
def caso_bh(client, auth_headers, pessoas) -> dict[str, Any]:
    return _caso(client, auth_headers, pessoas)


@pytest.fixture(params=PAPEIS)
def headers_papel(request, client: FlaskClient, app: Flask) -> dict[str, str]:
    email = f"{request.param}@contato.gl.com"
    with app.app_context():
        criar_usuario(email, SENHA, request.param, f"Leitor {request.param}")
    return headers_para(client, email, SENHA)


def _contato(client, headers, caso_id, usuario_id):
    return client.get(f"/api/caso/{caso_id}/responsaveis/{usuario_id}", headers=headers)


def test_todo_papel_que_ve_o_caso_ve_o_contato_minimo(client, caso_bh, pessoas, headers_papel):
    assert client.get(f"/api/caso/{caso_bh['id']}", headers=headers_papel).status_code == 200
    resposta = _contato(client, headers_papel, caso_bh["id"], pessoas["orientador"])
    assert resposta.status_code == 200, resposta.get_json()
    dados = get_success_data(resposta)
    assert set(dados) == CAMPOS
    assert dados["nome"] == "Orientadora Contato"
    assert dados["urole"] == "orient"
    assert dados["celular"] == "(31) 90000-0000"
    assert dados["posicoes"] == ["Usuário responsável", "Orientador"]


@pytest.mark.parametrize("posicao", ["estagiario", "colaborador"])
def test_cada_posicao_do_caso_e_consultavel(client, caso_bh, pessoas, non_admin_auth_headers, posicao):
    resposta = _contato(client, non_admin_auth_headers, caso_bh["id"], pessoas[posicao])
    assert resposta.status_code == 200
    assert get_success_data(resposta)["id"] == pessoas[posicao]


def test_resposta_nao_traz_dados_pessoais(client, caso_bh, pessoas, non_admin_auth_headers):
    corpo = _contato(client, non_admin_auth_headers, caso_bh["id"], pessoas["orientador"]).get_data(
        as_text=True
    )
    for campo in ("cpf", "rg", "endereco", "nascimento", "senha", "111.111.111-11"):
        assert campo not in corpo


def test_vinculo_falso_da_404(client, caso_bh, pessoas, non_admin_auth_headers):
    assert _contato(client, non_admin_auth_headers, caso_bh["id"], pessoas["estranho"]).status_code == 404
    # Autor de auditoria não é responsável: o admin criou o caso, mas não está nele.
    criador = get_success_data(client.get("/api/user/me", headers=non_admin_auth_headers))["id"]
    assert _contato(client, non_admin_auth_headers, caso_bh["id"], criador).status_code == 404
    assert _contato(client, non_admin_auth_headers, 999999, pessoas["orientador"]).status_code == 404


def test_caso_de_outra_unidade_da_404(client, auth_headers_nl, pessoas, non_admin_auth_headers):
    caso_nl = _caso(client, auth_headers_nl, pessoas)
    assert client.get(f"/api/caso/{caso_nl['id']}", headers=non_admin_auth_headers).status_code == 404
    assert _contato(client, non_admin_auth_headers, caso_nl["id"], pessoas["orientador"]).status_code == 404


def test_outro_npj_da_404(client, app, caso_bh, pessoas):
    # Mesma conta de test_tenant_isolamento: o outro NPJ tem um usuário só.
    with app.app_context():
        criar_usuario(OUTRO_EMAIL, OUTRO_SENHA, "admin", "Admin Outro NPJ", tenant_id=TENANT_OUTRO)
    headers = headers_para(client, OUTRO_EMAIL, OUTRO_SENHA, unidade=UNIDADE_OUTRO)
    assert _contato(client, headers, caso_bh["id"], pessoas["orientador"]).status_code == 404


def test_perfil_administrativo_continua_so_do_admin(client, pessoas, non_admin_auth_headers, auth_headers):
    assert client.get(f"/api/user/{pessoas['orientador']}", headers=non_admin_auth_headers).status_code == 403
    assert client.get(f"/api/user/{pessoas['orientador']}", headers=auth_headers).status_code == 200


def test_sem_sessao_da_401(client, caso_bh, pessoas):
    assert _contato(client, {}, caso_bh["id"], pessoas["orientador"]).status_code == 401
