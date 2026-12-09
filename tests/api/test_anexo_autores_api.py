"""A listagem resolve todos os autores em uma consulta, isolada pelo tenant."""
from io import BytesIO

import pytest
from sqlalchemy import event, delete

from gestaolegal.database.session import get_session
from gestaolegal.database.tables import usuarios, usuarios_unidades
from gestaolegal.utils.request_context import sem_tenant

from tests.api.conftest import get_success_data, test_engine, criar_usuario, headers_para
from tests.api.test_caso_arquivos_navegador_api import caso_id


@pytest.fixture
def autor_headers(app, client):
    # Não antecipar a fixture de sessão non_admin: testes anteriores a casos
    # recriam usuários, e essa fixture só roda uma vez na suíte inteira.
    with app.app_context():
        uid = criar_usuario("autor-lote@example.test", "senha-lote-123", "orient", "Autor em lote")
    try:
        yield headers_para(client, "autor-lote@example.test", "senha-lote-123")
    finally:
        with app.app_context(), sem_tenant("limpar autor exclusivo deste teste"):
            session = get_session()
            session.execute(delete(usuarios_unidades).where(usuarios_unidades.c.usuario_id == uid))
            session.execute(delete(usuarios).where(usuarios.c.id == uid))
            session.commit()


def test_listagem_busca_autores_em_um_in(
    client, auth_headers, autor_headers, caso_id
):
    autores = {}
    for i, headers in enumerate((auth_headers, autor_headers, auth_headers)):
        arquivo = get_success_data(client.post(
            f"/api/caso/{caso_id}/arquivos", headers=headers,
            data={"arquivo": (BytesIO(b"%PDF-conteudo"), f"autor-{i}.pdf")},
        ))
        autores[arquivo["id"]] = arquivo["criado_por"]
    assert len({a["id"] for a in autores.values()}) == 2

    consultas = []

    def registrar(conn, cursor, statement, parameters, context, executemany):
        if "FROM usuarios" in statement:
            consultas.append(statement)

    event.listen(test_engine, "before_cursor_execute", registrar)
    try:
        resposta = client.get(f"/api/caso/{caso_id}/arquivos", headers=auth_headers)
    finally:
        event.remove(test_engine, "before_cursor_execute", registrar)
    arquivos = get_success_data(resposta)["arquivos"]
    assert {a["id"]: a["criado_por"] for a in arquivos} == autores
    # A consulta de autenticação é separada. Nenhum SELECT individual por autor.
    em_lote = [s for s in consultas if "usuarios.id IN (" in s]
    assert len(em_lote) == 1
    assert "usuarios.tenant_id" in em_lote[0]
    individuais = [s for s in consultas if "usuarios.id =" in s]
    assert len(individuais) <= 1
