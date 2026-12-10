"""O preenchimento de tamanhos só mexe nos nulos e pode ser repetido."""
from io import BytesIO
from sqlalchemy import update, select
from gestaolegal.database.tables import anexos
from gestaolegal.utils.request_context import sem_tenant
from scripts.preencher_tamanho_anexos import preencher
from tests.api.conftest import get_success_data, test_engine


def test_preenchimento_idempotente(client, app, auth_headers, sample_caso_data):
    caso = get_success_data(client.post('/api/caso/', json=sample_caso_data, headers=auth_headers))
    conteudo = b'%PDF-arquivo com tamanho'
    anexo = get_success_data(client.post(f"/api/caso/{caso['id']}/arquivos", headers=auth_headers,
        data={'arquivo':(BytesIO(conteudo),'tamanho.pdf')}))
    with app.app_context(), sem_tenant('preparar tamanho legado'), test_engine.begin() as conn:
        conn.execute(update(anexos).where(anexos.c.id == anexo['id']).values(tamanho=None))
    with app.app_context():
        assert preencher(test_engine) >= 1
        assert preencher(test_engine) == 0
    with sem_tenant('conferir tamanho'), test_engine.connect() as conn:
        assert conn.execute(select(anexos.c.tamanho).where(anexos.c.id == anexo['id'])).scalar_one() == len(conteudo)
