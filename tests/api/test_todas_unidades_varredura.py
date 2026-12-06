"""Varredura do modo "Todas as unidades" sobre todo o `app.url_map`.

Reaproveita a classificação de rotas e os dados de `test_tenant_vazamento.py`:
toda rota nova precisa entrar em `ROTAS` (senão `test_toda_rota_esta_classificada`
falha) e, com isso, passa a ser conferida aqui também.

Os dados da DAJ ficam todos em Belo Horizonte, marcados com `VAZOU-DAJ`.

- Escrita: o admin (BH + NL) repete cada rota de escrita com
  `X-Unidade-Id: todas`. Fora as que não tocam dado de unidade (`LIVRES`), a
  resposta tem de ser o 400 que pede uma unidade, e nada pode mudar no banco
  nem no volume de anexos.
- Leitura: um usuário de Nova Lima e de uma terceira unidade, sem vínculo com
  BH, chama cada GET nas duas unidades e em "todas". "Todas" não pode mostrar
  nada além da soma das duas. O mesmo vale para quem tem vínculo com BH, mas
  com BH desativada.
- Nenhum GET em "todas" grava, fora a reconciliação já existente dos
  monitoramentos do DJEN.
"""

import os
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import text

from gestaolegal.database import session as db_session_module
from gestaolegal.utils.request_context import sem_tenant

from .conftest import (
    cpf_novo,
    TENANT_DAJ,
    TEST_ADMIN_EMAIL,
    TEST_ADMIN_PASSWORD,
    TEST_PRIVATE_FILES_ROOT,
    UNIDADE_BH,
    UNIDADE_NL,
    criar_usuario,
    headers_para,
    vincular_unidades,
)
from .test_tenant_vazamento import (  # noqa: F401 (fixtures de módulo)
    MARCA,
    ROTAS,
    Ids,
    _atendido,
    _chamar,
    _criar_dados_da_daj,
    _fotografia_da_daj,
    _id_teste,
    _ok,
    banco_preservado,
    djen_sem_rede,
)

MENSAGEM = "Escolha uma unidade no topo para cadastrar"
SENHA = "senhateste123"

# Escritas que não tocam dado de unidade e seguem valendo em "todas": arquivos
# gerais (compartilhados, decisão nº 1 de docs/unidades.md), usuários, unidades,
# roteiro e notificações. A rotina do DJEN é do NPJ inteiro, não de uma unidade.
# O catálogo de etiquetas também é do NPJ; aplicar etiqueta a um processo
# (`/api/processos/<id>/etiquetas`) continua exigindo a unidade.
PREFIXOS_LIVRES = (
    "/api/etiquetas",
    "/api/arquivo/",
    "/api/user/",
    "/api/unidades/",
    "/api/roteiro/",
    "/api/notificacao/",
)
LIVRES = {("POST", "/api/djen/sincronizar")}

# GET que grava desde antes do modo "todas": a lista de monitoramentos cria os
# monitores automáticos dos processos (unidade do próprio processo).
GET_QUE_GRAVA = {("GET", "/api/djen/monitoramentos")}


def _livre(chave: tuple[str, str]) -> bool:
    return chave in LIVRES or chave[1].startswith(PREFIXOS_LIVRES)


_DO_APP = [c for c, r in ROTAS.items() if r.categoria != "publica"]
ESCRITAS = [c for c in _DO_APP if c[0] != "GET" and not _livre(c)]
LEITURAS = [c for c in _DO_APP if c[0] == "GET"]


@dataclass
class Cenario:
    ids: Ids
    admin_todas: dict[str, str]
    # Usuário de NL e da terceira unidade, sem vínculo com BH.
    leitor: dict[int | str, dict[str, str]]
    # Usuário de BH, NL e da terceira unidade (para o teste de BH desativada).
    com_bh: dict[int | str, dict[str, str]]
    terceira: int


def _executar(sql: str, **params: Any) -> Any:
    with sem_tenant("teste: varredura do modo todas"):
        session = db_session_module.get_session()
        try:
            resultado = session.execute(text(sql), params)
            valor = resultado.scalar() if resultado.returns_rows else None
            session.commit()
            return valor
        finally:
            session.close()


def _por_unidade(headers: dict[str, str], *unidades: int) -> dict[int | str, dict[str, str]]:
    return {u: {**headers, "X-Unidade-Id": str(u)} for u in (*unidades, "todas")}


@pytest.fixture(scope="module")
def cenario(app: Flask, client: FlaskClient, create_admin_user: None, banco_preservado) -> Cenario:
    admin = headers_para(client, TEST_ADMIN_EMAIL, TEST_ADMIN_PASSWORD)
    _executar("UPDATE tenants SET djen_ativo = 1")
    terceira = _executar("SELECT MAX(id) + 1 FROM unidades")
    _executar(
        "INSERT INTO unidades (tenant_id, id, nome, sigla, ativa, criado) "
        "VALUES (:t, :id, 'Terceira unidade', 'TER', 1, :criado)",
        t=TENANT_DAJ,
        id=terceira,
        criado=datetime.now(),
    )

    ids = _criar_dados_da_daj(client, admin)
    # As escritas da matriz referenciam "meu_*": aqui, registros da própria DAJ.
    ids |= {"meu_usuario": ids["usuario"], "meu_atendido": ids["atendido_livre"]}

    with app.app_context():
        leitor_id = criar_usuario("todas-leitor@teste.br", SENHA, "admin", "Leitor sem BH")
        vincular_unidades(leitor_id, [UNIDADE_NL, terceira])
        com_bh_id = criar_usuario("todas-com-bh@teste.br", SENHA, "admin", "Leitor com BH")
        vincular_unidades(com_bh_id, [UNIDADE_NL, terceira])
    # `criar_usuario` vincula a BH; o leitor não pode ter esse vínculo.
    _executar(
        "DELETE FROM usuarios_unidades WHERE usuario_id = :u AND unidade_id = :bh",
        u=leitor_id,
        bh=UNIDADE_BH,
    )
    leitor = _por_unidade(
        headers_para(client, "todas-leitor@teste.br", SENHA, unidade=UNIDADE_NL),
        UNIDADE_NL,
        terceira,
    )
    # Dados próprios do leitor, sem a marca, para a soma das unidades não ser vazia.
    for n, unidade in enumerate((UNIDADE_NL, terceira)):
        atendido = {**_atendido({}), "nome": f"Do leitor {n}", "cpf": cpf_novo()}
        atendido_id = _ok(client.post("/api/atendido/", json=atendido, headers=leitor[unidade]))["id"]
        caso = {
            "id_usuario_responsavel": leitor_id,
            "area_direito": "civel",
            "descricao": f"Caso do leitor {n}",
            "situacao_deferimento": "ativo",
            "ids_clientes": [atendido_id],
        }
        _ok(client.post("/api/caso/", json=caso, headers=leitor[unidade]))

    com_bh = _por_unidade(
        headers_para(client, "todas-com-bh@teste.br", SENHA, unidade=UNIDADE_NL),
        UNIDADE_NL,
        terceira,
    )
    return Cenario(
        ids=ids,
        admin_todas={**admin, "X-Unidade-Id": "todas"},
        leitor=leitor,
        com_bh=com_bh,
        terceira=terceira,
    )


def _estado() -> tuple[dict[str, list[str]], int]:
    """Banco da DAJ e quantidade de arquivos no volume de anexos."""
    arquivos = sum(len(nomes) for _, _, nomes in os.walk(TEST_PRIVATE_FILES_ROOT))
    return _fotografia_da_daj(), arquivos


def _tabelas_alteradas(antes: tuple, depois: tuple) -> list[str]:
    alteradas = [t for t in antes[0] if antes[0][t] != depois[0].get(t)]
    return alteradas + (["<volume de anexos>"] if antes[1] != depois[1] else [])


def _ids_listados(response) -> set[int] | None:
    """Ids dos itens de uma listagem; None quando a resposta não é listagem."""
    corpo = response.get_json(silent=True)
    dados = corpo.get("data") if isinstance(corpo, dict) else None
    itens = dados.get("items") if isinstance(dados, dict) else dados
    if not isinstance(itens, list) or not all(isinstance(i, dict) and "id" in i for i in itens):
        return None
    return {i["id"] for i in itens}


def _conferir_soma(client: FlaskClient, chave, ids: Ids, headers: dict, unidades: tuple) -> None:
    rota = ROTAS[chave]
    separadas = [_chamar(client, *chave, rota, ids, headers[u]) for u in unidades]
    todas = _chamar(client, *chave, rota, ids, headers["todas"])
    contexto = (chave, todas.status_code, [r.status_code for r in separadas])

    assert todas.status_code < 500, (contexto, todas.get_json(silent=True))
    if todas.status_code < 400:
        assert any(r.status_code < 400 for r in separadas), contexto
    if MARCA in todas.get_data(as_text=True):
        assert any(MARCA in r.get_data(as_text=True) for r in separadas), contexto
    listados = _ids_listados(todas)
    if todas.status_code == 200 and listados is not None:
        soma = set().union(*(_ids_listados(r) or set() for r in separadas))
        assert listados <= soma, (contexto, listados - soma)


def test_matriz_cobre_as_rotas_do_modo_todas():
    assert len(ESCRITAS) > 60 and len(LEITURAS) > 60
    # As escritas livres continuam existindo: nome errado aqui esconderia rota.
    assert all(any(c[1].startswith(p) for c in _DO_APP) for p in PREFIXOS_LIVRES)
    assert LIVRES <= set(_DO_APP) and GET_QUE_GRAVA <= set(_DO_APP)


def test_todas_mostra_a_soma_das_unidades_do_usuario(client: FlaskClient, cenario: Cenario):
    """Controle positivo: a varredura abaixo não passa por resposta vazia."""
    h = cenario.leitor
    for rota in ("/api/caso/", "/api/atendido/"):
        por_unidade = [_ids_listados(client.get(rota, headers=h[u])) for u in (UNIDADE_NL, cenario.terceira)]
        assert all(len(ids) == 1 for ids in por_unidade), (rota, por_unidade)
        assert _ids_listados(client.get(rota, headers=h["todas"])) == set().union(*por_unidade)
    # E quem tem BH vê em "todas" os dados marcados de BH.
    resposta = client.get("/api/atendido/", headers=cenario.admin_todas)
    assert MARCA in resposta.get_data(as_text=True)
    assert cenario.ids["atendido"] in _ids_listados(resposta)


@pytest.mark.parametrize("chave", ESCRITAS, ids=_id_teste)
def test_escrita_em_todas_e_recusada_e_nao_grava(client: FlaskClient, cenario: Cenario, chave):
    antes = _estado()

    response = _chamar(client, *chave, ROTAS[chave], cenario.ids, cenario.admin_todas)

    assert _tabelas_alteradas(antes, _estado()) == []
    corpo = response.get_json(silent=True) or {}
    assert response.status_code == 400, (response.status_code, corpo)
    assert MENSAGEM in corpo["error"]["message"], corpo


@pytest.mark.parametrize("chave", LEITURAS, ids=_id_teste)
def test_leitura_em_todas_nao_grava(client: FlaskClient, cenario: Cenario, chave):
    antes = _estado()

    response = _chamar(client, *chave, ROTAS[chave], cenario.ids, cenario.admin_todas)

    assert response.status_code < 500, response.get_json(silent=True)
    if chave not in GET_QUE_GRAVA:
        assert _tabelas_alteradas(antes, _estado()) == []


@pytest.mark.parametrize("chave", LEITURAS, ids=_id_teste)
def test_todas_nao_alcanca_unidade_sem_vinculo(client: FlaskClient, cenario: Cenario, chave):
    _conferir_soma(client, chave, cenario.ids, cenario.leitor, (UNIDADE_NL, cenario.terceira))


def test_todas_nao_alcanca_unidade_desativada(client: FlaskClient, cenario: Cenario):
    _executar("UPDATE unidades SET ativa = 0 WHERE id = :bh", bh=UNIDADE_BH)
    try:
        for chave in LEITURAS:
            _conferir_soma(client, chave, cenario.ids, cenario.com_bh, (UNIDADE_NL, cenario.terceira))
        # Com uma única unidade ativa não há "todas", mesmo havendo três vínculos.
        _executar("UPDATE unidades SET ativa = 0 WHERE id = :u", u=cenario.terceira)
        assert client.get("/api/caso/", headers=cenario.com_bh["todas"]).status_code == 403
    finally:
        _executar(
            "UPDATE unidades SET ativa = 1 WHERE id IN (:bh, :u)", bh=UNIDADE_BH, u=cenario.terceira
        )
