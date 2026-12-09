"""Papéis do evento: envio, gestão, autoria e unidade nas rotas genéricas."""
from io import BytesIO
import pytest
from tests.api.conftest import criar_usuario, headers_para, get_success_data

@pytest.fixture(autouse=True)
def limpar_autores(app):
    yield
    from sqlalchemy import delete, select, or_
    from gestaolegal.database.session import get_session
    from gestaolegal.database.tables import usuarios, usuarios_unidades
    from gestaolegal.utils.request_context import sem_tenant
    with app.app_context(), sem_tenant("limpar autores exclusivos do teste"):
        session = get_session()
        filtro = or_(usuarios.c.email.like('evento-politica-%@example.test'), usuarios.c.email == 'criador-evento@example.test')
        ids = select(usuarios.c.id).where(filtro)
        session.execute(delete(usuarios_unidades).where(usuarios_unidades.c.usuario_id.in_(ids)))
        session.execute(delete(usuarios).where(filtro))
        session.commit()


PAPEIS = ("admin", "orient", "prof", "estag_direito", "colab_ext", "colab_proj")


@pytest.mark.parametrize("papel", PAPEIS)
def test_envio_e_gestao_de_anexo_do_evento(client, app, auth_headers, sample_caso_data, papel):
    with app.app_context():
        criar_usuario(f"evento-politica-{papel}@example.test", "senha-evento-123", papel, papel)
    headers = headers_para(client, f"evento-politica-{papel}@example.test", "senha-evento-123")
    caso = get_success_data(client.post('/api/caso/', json=sample_caso_data, headers=auth_headers))
    evento = get_success_data(client.post(f"/api/caso/{caso['id']}/eventos", data={
        'tipo':'Documento', 'data_evento':'2026-12-09'}, headers=auth_headers))
    rota = f"/api/evento/{evento['id']}/arquivos"
    r = client.post(rota, data={'arquivo':(BytesIO(b'%PDF-proprio'),'proprio.pdf')}, headers=headers)
    assert r.status_code == (403 if papel == 'colab_proj' else 201)
    if papel != 'colab_proj':
        proprio = get_success_data(r)
        assert client.delete(f"{rota}/{proprio['id']}", headers=headers).status_code == 200
    outro = get_success_data(client.post(rota, data={'arquivo':(BytesIO(b'%PDF-outro'),'outro.pdf')}, headers=auth_headers))
    esperado = 200 if papel in ('admin','orient','prof') else 403
    assert client.delete(f"{rota}/{outro['id']}", headers=headers).status_code == esperado


def test_criador_do_evento_gere_anexo_de_outro_autor(client, app, auth_headers, sample_caso_data):
    with app.app_context():
        criar_usuario('criador-evento@example.test','senha-evento-123','estag_direito','Criador')
    criador = headers_para(client,'criador-evento@example.test','senha-evento-123')
    caso = get_success_data(client.post('/api/caso/', json=sample_caso_data, headers=auth_headers))
    evento = get_success_data(client.post(f"/api/caso/{caso['id']}/eventos", data={
        'tipo':'Documento', 'data_evento':'2026-12-09'}, headers=criador))
    rota = f"/api/evento/{evento['id']}/arquivos"
    anexo = get_success_data(client.post(rota, data={'arquivo':(BytesIO(b'%PDF-outro'),'outro.pdf')}, headers=auth_headers))
    assert client.delete(f"{rota}/{anexo['id']}", headers=criador).status_code == 200
