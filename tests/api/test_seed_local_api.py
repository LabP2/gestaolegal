"""scripts/seed_local.py: rodar de novo não duplica casos (descrição volta em HTML)."""

import ast
from pathlib import Path

from tests.api.conftest import get_success_data

FONTE = Path(__file__).resolve().parents[2] / "scripts" / "seed_local.py"


def _funcoes(*nomes, **globais):
    # O módulo faz login na importação; aqui só as funções, sem efeito colateral.
    arvore = ast.parse(FONTE.read_text())
    defs = [n for n in arvore.body if isinstance(n, ast.FunctionDef) and n.name in nomes]
    assert {d.name for d in defs} == set(nomes)
    ns = {"__builtins__": __builtins__, **globais}
    exec("import html, re, sys, urllib.parse", ns)
    exec(compile(ast.Module(body=defs, type_ignores=[]), str(FONTE), "exec"), ns)
    return ns


def test_reexecutar_caso_nao_duplica(client, auth_headers, sample_caso_data):
    posts = []

    def call(method, path, token=None, body=None, files=None, unidade=None):
        if method == "POST":
            posts.append(path)
        resposta = client.open(f"/api/{path}", method=method, json=body, headers=auth_headers)
        return resposta.json if resposta.status_code < 400 else None

    ns = _funcoes("itens", "mesma_descricao", "caso", call=call, admin="token")
    desc = "Caso do seed com <sinais> & acentuação (seed BH)"
    responsavel = sample_caso_data["id_usuario_responsavel"]
    primeiro = ns["caso"](1, "token", responsavel, "civel", desc, [])
    segundo = ns["caso"](1, "token", responsavel, "civel", desc, [])

    assert primeiro == segundo
    assert posts == ["caso/"]
    gravado = get_success_data(client.get(f"/api/caso/{primeiro}", headers=auth_headers))
    assert gravado["descricao"] == "<p>Caso do seed com &lt;sinais&gt; &amp; acentuação (seed BH)</p>"
    # O seed_local grava pela API, então o repositório grava a sombra de busca.
    from sqlalchemy import select

    from gestaolegal.database.session import get_session
    from gestaolegal.database.tables import casos
    from gestaolegal.utils.request_context import sem_tenant

    with get_session() as session, sem_tenant("teste: sombra do seed_local"):
        sombra = session.execute(
            select(casos.c.descricao_busca).where(casos.c.id == primeiro)
        ).scalar_one()
    assert sombra == desc
