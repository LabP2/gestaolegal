from io import BytesIO
import pytest
from tests.api.conftest import get_success_data
from tests.api.test_caso_arquivos_navegador_api import caso_id, papel, headers, PDF, ANEXAM, GEREM  # noqa: F401


@pytest.fixture
def orientacao_id(client, auth_headers):
    return get_success_data(client.post('/api/orientacao_juridica/', headers=auth_headers,
        json={'area_direito': 'civel', 'descricao': 'Orientação de teste', 'atendidos_ids': []}))['id']


def enviar(client, h, id):
    return client.post(f'/api/orientacao_juridica/{id}/arquivos', headers=h,
                       data={'arquivo': (BytesIO(PDF), 'orientacao.pdf')})


def test_politica_orientacao(client, auth_headers, auth_headers_nl, orientacao_id, caso_id, papel, headers):
    base = f'/api/orientacao_juridica/{orientacao_id}/arquivos'
    antigo = get_success_data(enviar(client, auth_headers, orientacao_id))
    assert antigo['id_orientacao'] == orientacao_id and antigo['id_caso'] is None
    assert client.get(base, headers=headers).status_code == 200
    assert client.get(base, headers=auth_headers_nl).status_code == 404
    assert enviar(client, auth_headers_nl, orientacao_id).status_code == 404
    resposta = enviar(client, headers, orientacao_id)
    assert resposta.status_code == (201 if papel in ANEXAM else 403)
    if papel in ANEXAM:
        proprio = get_success_data(resposta)
        rota = f"{base}/{proprio['id']}"
        assert client.patch(rota, headers=headers, json={'nome': 'nova'}).status_code == 200
        assert client.put(rota, headers=headers, data={'arquivo': (BytesIO(PDF), 'substituto.pdf')}).status_code == (200 if papel in GEREM else 403)
        assert client.delete(rota, headers=headers).status_code == (200 if papel in GEREM else 403)
    assert client.patch(f"{base}/{antigo['id']}", headers=headers, json={'nome': 'outro autor'}).status_code == (200 if papel in GEREM else 403)
    assert client.get(f"/api/caso/{caso_id}/arquivos/{antigo['id']}/download", headers=auth_headers).status_code == 404
