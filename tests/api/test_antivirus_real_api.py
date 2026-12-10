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


@pytest.mark.parametrize('size,status', [(95 * 1024 * 1024, 201),
                                         (100 * 1024 * 1024, 201),
                                         (100 * 1024 * 1024 + 1, 400),
                                         (105 * 1024 * 1024, 413)])
def test_upload_grande_real(client, auth_headers, monkeypatch, app, tmp_path,
                           antivirus_simulado, size, status):
    """Multipart em disco e scanner real, incluindo a fronteira do arquivo."""
    import hashlib
    import tempfile
    import time
    monkeypatch.setattr(antivirus_service, 'cliente', lambda timeout=None: ClamAVClient(timeout=timeout or 120))
    monkeypatch.setitem(app.config, 'PRIVATE_FILES_ROOT', str(tmp_path))
    app.extensions.pop('antivirus_status', None)
    digest = hashlib.sha256()
    started = time.monotonic()
    with tempfile.TemporaryFile() as stream:
        remaining = size
        while remaining:
            chunk = b'a' * min(65536, remaining)
            stream.write(chunk)
            digest.update(chunk)
            remaining -= len(chunk)
        stream.seek(0)
        response = client.post('/api/arquivo/', headers=auth_headers,
            data={'titulo': 'Limite sintético', 'arquivo': (stream, 'limite.txt')})
    assert response.status_code == status, response.json
    files = [p for p in tmp_path.rglob('*') if p.is_file()]
    if status == 201:
        assert len(files) == 1
        assert files[0].stat().st_size == size
        with files[0].open('rb') as saved:
            assert hashlib.file_digest(saved, 'sha256').digest() == digest.digest()
    else:
        assert response.json['error']['message'] == 'O arquivo excede o tamanho máximo de 100 MB'
        assert files == []
    print(f'upload {size} bytes: HTTP {status}, {time.monotonic() - started:.2f}s')
