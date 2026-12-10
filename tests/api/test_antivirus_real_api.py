"""API com scanner real e armazenamento temporário, executada só no gate real."""
import os
from io import BytesIO
import pytest

from gestaolegal.services import antivirus_service
from gestaolegal.services.clamav_client import ClamAVClient
from tests.integration.clamav_real import eicar
from tests.api.conftest import get_success_data

pytestmark = pytest.mark.skipif(os.getenv('CLAMAV_INTEGRATION') != '1', reason='gate real separado')


def test_real_recusa_preserva_bytes_e_banco(client, auth_headers, monkeypatch, app, tmp_path, antivirus_simulado):
    monkeypatch.setattr(antivirus_service, 'cliente', lambda timeout=None: ClamAVClient(timeout=timeout or 120))
    monkeypatch.setitem(app.config, 'PRIVATE_FILES_ROOT', str(tmp_path))
    app.extensions.pop('antivirus_status', None)
    def send(content, id=None):
        return (client.post if id is None else client.put)(
            '/api/arquivo/' if id is None else f'/api/arquivo/{id}', headers=auth_headers,
            data={'titulo': 'Sintetico', 'arquivo': (BytesIO(content), 'sintetico.txt')})
    original = get_success_data(send(b'arquivo limpo'))
    before = {p: p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}
    for id in (None, original['id']):
        response = send(eicar(), id)
        assert response.status_code == 422
        assert response.json['error']['code'] == 'ARQUIVO_AMEACA_DETECTADA'
        assert {p: p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()} == before
    assert get_success_data(client.get(f"/api/arquivo/{original['id']}", headers=auth_headers)) == original
    monkeypatch.setattr(antivirus_service, 'cliente', lambda timeout=None: ClamAVClient(port=1, timeout=1))
    assert send(b'outro conteudo', original['id']).status_code == 503
    assert {p: p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()} == before


def test_zip_membro_acima_do_limite_recusado_antes_do_ok_do_daemon(
        client, auth_headers, monkeypatch, app, tmp_path, antivirus_simulado):
    import zipfile
    import tempfile
    monkeypatch.setattr(antivirus_service, 'cliente', lambda timeout=None: ClamAVClient(timeout=timeout or 120))
    monkeypatch.setitem(app.config, 'PRIVATE_FILES_ROOT', str(tmp_path))
    # A taxa fica abaixo de 100 e o pacote abaixo de 10 MiB: passa pelas
    # validações Office existentes, mas o membro ultrapassa MaxFileSize.
    with tempfile.TemporaryFile() as stream:
        with zipfile.ZipFile(stream, 'w', zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('[Content_Types].xml', b'<Types/>')
            with archive.open('word/document.xml', 'w') as member:
                member.write(os.urandom(9 * 1024 * 1024))
                for _ in range(92):
                    member.write(b'a' * 1024 * 1024)
        assert stream.tell() < 10 * 1024 * 1024
        stream.seek(0)
        response = client.post('/api/arquivo/', headers=auth_headers,
            data={'titulo': 'Sintetico', 'arquivo': (stream, 'sintetico.docx')})
    assert response.status_code == 422
    assert response.json['error']['code'] == 'ARQUIVO_NAO_VERIFICAVEL'
    assert not [p for p in tmp_path.rglob('*') if p.is_file()]
