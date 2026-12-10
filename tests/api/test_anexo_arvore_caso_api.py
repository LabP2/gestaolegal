"""A árvore aplica a mesma visibilidade das rotas de processo antes de contar."""
from io import BytesIO
import pytest
from sqlalchemy import insert, select, update
from gestaolegal.database.session import get_session
from gestaolegal.database.tables import processos, casos, usuarios
from gestaolegal.utils.request_context import sem_tenant
from tests.api.conftest import get_success_data
from tests.api.test_caso_arquivos_navegador_api import caso_id, papel, headers, PDF, ANEXAM, GEREM  # noqa: F401


@pytest.fixture
def processo_id(app, caso_id):
    with app.app_context(), sem_tenant('teste: processo da árvore'):
        session = get_session()
        caso = session.execute(select(casos).where(casos.c.id == caso_id)).mappings().one()
        uid = session.execute(select(usuarios.c.id).where(usuarios.c.tenant_id == caso['tenant_id'])).scalar()
        id = session.execute(insert(processos).values(especie='Ação', status=True,
            id_caso=caso_id, unidade_id=caso['unidade_id'], tenant_id=caso['tenant_id'],
            id_criado_por=uid, identificacao='Processo da árvore')).lastrowid
        session.commit()
        return id


def enviar(client, h, id):
    return client.post(f'/api/processos/{id}/arquivos', headers=h,
                       data={'arquivo': (BytesIO(PDF), 'prova.pdf')})


def test_participante_filtro_e_contador(client, app, auth_headers, caso_id, processo_id, papel, headers):
    arquivo = get_success_data(enviar(client, auth_headers, processo_id))
    assert arquivo['id_processo'] == processo_id
    assert arquivo['id_caso'] is None
    rota = f'/api/caso/{caso_id}/arvore'
    def lista():
        return get_success_data(client.get(rota + '?no=processos', headers=headers))
    if papel in ('estag_direito', 'colab_ext'):
        assert lista()['total'] == 0
        nos = get_success_data(client.get(rota, headers=headers))['itens']
        assert next(n for n in nos if n['chave'] == 'processos')['arquivos'] == 0
        assert client.get(f'/api/processos/{processo_id}/arquivos', headers=headers).status_code == 404
        with app.app_context(), sem_tenant('teste: vincular participante'):
            session = get_session()
            uid = session.execute(select(usuarios.c.id).where(usuarios.c.email == f'{papel}@navegador.gl.com')).scalar_one()
            session.execute(update(casos).where(casos.c.id == caso_id).values(id_estagiario=uid))
            session.commit()
    no = lista()['itens'][0]
    assert no['arquivos'] == 1
    assert no['pode_enviar'] == (papel in ANEXAM)
    resposta = enviar(client, headers, processo_id)
    assert resposta.status_code == (201 if papel in ANEXAM else 403)
    if papel in ANEXAM:
        proprio = get_success_data(resposta)
        assert client.patch(f"/api/processos/{processo_id}/arquivos/{proprio['id']}", headers=headers,
                            json={'nome': 'renomeado'}).status_code == 200
        assert client.delete(f"/api/processos/{processo_id}/arquivos/{proprio['id']}", headers=headers).status_code == (200 if papel in GEREM else 403)
    assert client.patch(f"/api/processos/{processo_id}/arquivos/{arquivo['id']}", headers=headers, json={'nome': 'outro autor'}).status_code == (200 if papel in GEREM else 403)
    assert client.get(f"/api/caso/{caso_id}/arquivos/{arquivo['id']}/download", headers=auth_headers).status_code == 404


def test_outra_unidade_e_todas_sem_envio(client, auth_headers, auth_headers_nl, caso_id, processo_id):
    assert client.get(f'/api/processos/{processo_id}/arquivos', headers=auth_headers_nl).status_code == 404
    assert enviar(client, auth_headers_nl, processo_id).status_code == 404
    no = get_success_data(client.get(f'/api/caso/{caso_id}/arvore?no=processos', headers={**auth_headers, "X-Unidade-Id": "todas"}))['itens'][0]
    assert no['pode_enviar'] is False


def test_avulso_invisivel_ao_participante(client, app, auth_headers, caso_id, processo_id, papel, headers):
    with app.app_context(), sem_tenant('teste: processo sem caso'):
        session = get_session()
        session.execute(update(processos).where(processos.c.id == processo_id).values(id_caso=None))
        session.commit()
    assert client.get(f'/api/processos/{processo_id}/arquivos', headers=headers).status_code == (404 if papel in ('estag_direito', 'colab_ext') else 200)
    assert get_success_data(client.get(f'/api/caso/{caso_id}/arvore?no=processos', headers=auth_headers))['total'] == 0


def test_aba_processos_do_caso_respeita_visibilidade(client, app, caso_id, processo_id, papel, headers):
    def verificar(esperados):
        ficha = get_success_data(client.get(f'/api/caso/{caso_id}', headers=headers))
        assert [p['id'] for p in ficha['processos']] == esperados
        for query in ('', '?show_inactive=true', '?page=1&per_page=1'):
            pagina = get_success_data(client.get(f'/api/caso/{caso_id}/processos' + query, headers=headers))
            assert pagina['total'] == len(esperados)
            assert [p['id'] for p in pagina['items']] == esperados
        assert client.get(f'/api/processos/{processo_id}', headers=headers).status_code == (200 if esperados else 404)

    restrito = papel in ('estag_direito', 'colab_ext')
    verificar([] if restrito else [processo_id])
    if restrito:
        with app.app_context(), sem_tenant('teste: participante na aba processos'):
            session = get_session()
            uid = session.execute(select(usuarios.c.id).where(usuarios.c.email == f'{papel}@navegador.gl.com')).scalar_one()
            session.execute(update(casos).where(casos.c.id == caso_id).values(id_colaborador=uid))
            session.commit()
        verificar([processo_id])
