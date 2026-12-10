from io import BytesIO
from unittest.mock import Mock
import json

import pytest

from gestaolegal.services import antivirus_service, private_file_storage
from gestaolegal.services.clamav_client import ClamAVUnavailable, ScanResult
from tests.api.conftest import get_success_data
from tests.api.test_caso_arquivos_navegador_api import caso_id  # noqa: F401


@pytest.fixture
def destinos(client, auth_headers, caso_id):
    atendido = get_success_data(client.post('/api/atendido/simplificado', headers=auth_headers,
                                json={'nome': 'Pessoa sintética'}))['id']
    orientacao = get_success_data(client.post('/api/orientacao_juridica/', headers=auth_headers,
        json={'area_direito': 'civel', 'descricao': 'Sintetica', 'atendidos_ids': []}))['id']
    evento = get_success_data(client.post(f'/api/caso/{caso_id}/eventos', headers=auth_headers,
        data={'tipo': 'Documento', 'data_evento': '2026-12-09'}))['id']
    processo = get_success_data(client.post(f'/api/caso/{caso_id}/processos', headers=auth_headers,
        json={'especie': 'Ação sintética'}))['id']
    return [f'/api/caso/{caso_id}/arquivos', f'/api/atendido/{atendido}/arquivos',
            f'/api/orientacao_juridica/{orientacao}/arquivos', f'/api/evento/{evento}/arquivos',
            f'/api/processos/{processo}/arquivos', '/api/arquivo/']


def upload(client, headers, route, *, method='post', content=b'conteudo limpo'):
    return getattr(client, method)(route, headers=headers,
        data={'titulo': 'Sintetico', 'arquivo': (BytesIO(content), 'sintetico.txt')})


@pytest.mark.parametrize(('result', 'code', 'status'), [
    ('detectado', 'ARQUIVO_AMEACA_DETECTADA', 422),
    ('inconclusivo', 'ARQUIVO_NAO_VERIFICAVEL', 422),
    ('indisponivel', 'VERIFICACAO_INDISPONIVEL', 503)])
def test_recusa_nao_persiste(client, auth_headers, destinos, antivirus_simulado,
                            monkeypatch, tmp_path, app, result, code, status):
    monkeypatch.setitem(app.config, 'PRIVATE_FILES_ROOT', str(tmp_path))
    save = Mock(wraps=private_file_storage.save)
    monkeypatch.setattr(private_file_storage, 'save', save)
    for route in destinos:
        antivirus_simulado.scan.side_effect = None
        antivirus_simulado.scan.return_value = ScanResult('limpo')
        original = get_success_data(upload(client, auth_headers, route))
        save.reset_mock()
        files = {p: p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}
        before = client.get(route, headers=auth_headers).json
        antivirus_simulado.scan.return_value = ScanResult(result)
        if result == 'indisponivel':
            antivirus_simulado.scan.side_effect = ClamAVUnavailable('falha sintética')
        response = upload(client, auth_headers, route)
        assert response.status_code == status
        assert response.json['error']['code'] == code
        assert client.get(route, headers=auth_headers).json == before
        response = upload(client, auth_headers, route.rstrip('/') + '/' + str(original['id']), method='put')
        assert response.status_code == status
        assert 'O arquivo original foi mantido.' in response.json['error']['message']
        assert client.get(route, headers=auth_headers).json == before
        assert {p: p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()} == files
        save.assert_not_called()


def test_autorizacao_validacao_e_metadados_nao_escaneiam(client, auth_headers,
                                                      estagiario_auth_headers, antivirus_simulado):
    assert upload(client, {}, '/api/arquivo/').status_code == 401
    assert upload(client, estagiario_auth_headers, '/api/arquivo/').status_code == 403
    response = client.post('/api/arquivo/', headers=auth_headers,
        data={'titulo': 'Sintetico', 'arquivo': (BytesIO(b'MZ'), 'sintetico.exe')})
    assert response.status_code == 400
    antivirus_simulado.scan.assert_not_called()
    original = get_success_data(upload(client, auth_headers, '/api/arquivo/'))
    antivirus_simulado.scan.reset_mock()
    assert client.put(f"/api/arquivo/{original['id']}", headers=auth_headers,
                      data={'titulo': 'Apenas metadados'}).status_code == 200
    antivirus_simulado.scan.assert_not_called()


def test_status_autenticado_cache_e_falha(client, auth_headers, app, antivirus_simulado, monkeypatch):
    app.extensions.pop('antivirus_status', None)
    assert client.get('/api/antivirus/status').status_code == 401
    antivirus_simulado.version.reset_mock()
    assert get_success_data(client.get('/api/antivirus/status', headers=auth_headers))['disponivel']
    assert get_success_data(client.get('/api/antivirus/status', headers=auth_headers))['engine'] == '1.5.5'
    antivirus_simulado.version.assert_called_once()
    app.extensions['antivirus_status'] = (0, {})
    antivirus_simulado.version.side_effect = ClamAVUnavailable('host secreto')
    response = client.get('/api/antivirus/status', headers=auth_headers)
    assert get_success_data(response)['disponivel'] is False
    assert 'host secreto' not in response.text
    assert get_success_data(client.get('/api/antivirus/status', headers=auth_headers))['engine'] is None
    assert antivirus_simulado.version.call_count == 2


def test_base_antiga_alerta_sem_bloquear_e_auditoria_sem_nome(client, auth_headers, app,
                                                          antivirus_simulado, monkeypatch):
    app.extensions.pop('antivirus_status', None)
    antivirus_simulado.version.return_value['atualizado_em'] = '2020-01-01T00:00:00+00:00'
    audit = Mock()
    monkeypatch.setattr(antivirus_service, 'security_logger', audit)
    assert upload(client, auth_headers, '/api/arquivo/').status_code == 201
    audit.warning.assert_called_once()
    record = json.loads(audit.info.call_args.args[0])
    assert record['event'] == 'upload_security_result'
    assert record['resultado'] == 'limpo'
    assert record['user_id'] and record['tenant_id']
    assert 'sintetico.txt' not in audit.info.call_args.args[0]
    assert 'conteudo limpo' not in audit.info.call_args.args[0]


def test_vagas_compartilhadas_recusam_terceiro():
    with antivirus_service.vaga_scan(), antivirus_service.vaga_scan():
        with pytest.raises(ClamAVUnavailable):
            with antivirus_service.vaga_scan():
                pytest.fail('terceiro scan')
    with antivirus_service.vaga_scan():
        pass


@pytest.mark.parametrize('size,accepted', [(100 * 1024 * 1024, True),
                                         (100 * 1024 * 1024 + 1, False)])
def test_limite_arquivo_independente_do_envelope(app, monkeypatch, size, accepted):
    import tempfile
    from werkzeug.datastructures import FileStorage
    from gestaolegal.services.anexo_service import AnexoService
    from gestaolegal.services import antivirus_service
    from gestaolegal.exceptions import ValidationException

    scanned = []
    monkeypatch.setattr(antivirus_service, 'verificar_stream', lambda stream, count, **kw: scanned.append(count))
    with app.app_context(), tempfile.TemporaryFile() as stream:
        stream.write(b'%PDF-1.4\n')
        stream.truncate(size)
        file = FileStorage(stream=stream, filename='limite.pdf')
        if accepted:
            assert AnexoService._validar_anexo(file) == size
            assert stream.tell() == 0
            assert scanned == [size]
        else:
            with pytest.raises(ValidationException, match='100 MB'):
                AnexoService._validar_anexo(file)
            assert scanned == []
