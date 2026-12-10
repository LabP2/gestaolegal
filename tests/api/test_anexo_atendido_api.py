from io import BytesIO
import pytest
from tests.api.conftest import get_success_data
from tests.api.test_caso_arquivos_navegador_api import caso_id, papel, headers, PDF, ANEXAM, GEREM  # noqa: F401


@pytest.fixture
def atendido_id(client, auth_headers):
    return get_success_data(client.post('/api/atendido/simplificado', headers=auth_headers,
        json={'nome': 'Pessoa dos documentos'}))['id']


def enviar(client, h, id):
    return client.post(f'/api/atendido/{id}/arquivos', headers=h,
                       data={'arquivo': (BytesIO(PDF), 'atendido.pdf')})


def test_politica_atendido(client, auth_headers, auth_headers_nl, atendido_id, caso_id, papel, headers):
    base = f'/api/atendido/{atendido_id}/arquivos'
    antigo = get_success_data(enviar(client, auth_headers, atendido_id))
    assert antigo['id_atendido'] == atendido_id and antigo['id_caso'] is None
    assert client.get(base, headers=headers).status_code == 200
    assert client.get(base, headers=auth_headers_nl).status_code == 404
    assert enviar(client, auth_headers_nl, atendido_id).status_code == 404
    resposta = enviar(client, headers, atendido_id)
    assert resposta.status_code == (201 if papel in ANEXAM else 403)
    if papel in ANEXAM:
        proprio = get_success_data(resposta)
        rota = f"{base}/{proprio['id']}"
        assert client.patch(rota, headers=headers, json={'nome': 'nova'}).status_code == 200
        assert client.put(rota, headers=headers, data={'arquivo': (BytesIO(PDF), 'substituto.pdf')}).status_code == (200 if papel in GEREM else 403)
        assert client.delete(rota, headers=headers).status_code == (200 if papel in GEREM else 403)
    assert client.patch(f"{base}/{antigo['id']}", headers=headers, json={'nome': 'outro autor'}).status_code == (200 if papel in GEREM else 403)
    assert client.get(f"/api/caso/{caso_id}/arquivos/{antigo['id']}/download", headers=auth_headers).status_code == 404
