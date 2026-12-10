"""Valida os Composes reais sem iniciar containers ou ler credenciais locais."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def render(tmp_path):
    if not shutil.which('docker'):
        pytest.skip('Docker Compose não instalado')
    environment = {'PATH': os.environ['PATH'], 'HOME': os.environ['HOME']}
    version = subprocess.run(['docker', 'compose', 'version'], env=environment, capture_output=True)
    if version.returncode:
        pytest.skip('Docker Compose não instalado')
    config = tmp_path / '.env'
    config.write_text('DB_USER=teste\nDB_PASSWORD=senha-ficticia\nDB_NAME=teste\n'
                      'MYSQL_ROOT_PASSWORD=senha-ficticia\nIMAGE_TAG=a1ce0cf\n'
                      'MYSQL_VOLUME_NAME=gestaolegal_mysql_data\n'
                      'UPLOADS_VOLUME_NAME=gestaolegal_uploads\nDB_PORT=3336\n')

    def run(file, *args, env=None):
        result = subprocess.run(['docker', 'compose', '--project-directory', str(tmp_path),
                                 '--env-file', str(config), '-f', str(ROOT / file),
                                 *args, 'config', '--format', 'json'],
                                env={**environment, **(env or {})}, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)
    return run


def test_implantacao_usa_imagens_volumes_externos_e_migracao(render):
    model = render('docker-compose.yml', '--profile', '*')
    services = model['services']
    for name in ('api', 'web', 'migrate', 'djen-worker', 'djen-ml-worker'):
        assert services[name]['image'].endswith(':a1ce0cf')
        assert 'build' not in services[name]
    assert services['api']['environment']['DB_HOST'] == 'db'
    assert services['api']['environment']['DB_PORT'] == '3306'
    assert services['api']['depends_on']['migrate']['condition'] == 'service_completed_successfully'
    assert model['volumes']['mysql_data']['name'] == 'gestaolegal_mysql_data'
    assert model['volumes']['uploads']['name'] == 'gestaolegal_uploads'
    for volume in model['volumes'].values():
        assert volume['external'] is True
    for service in services.values():
        assert all(v['type'] == 'volume' for v in service.get('volumes', []))
        assert all(p['host_ip'] == '127.0.0.1' for p in service.get('ports', []))
    assert services['mailpit']['profiles'] == ['mailpit']
    assert services['adminer']['profiles'] == ['adminer']


def test_desenvolvimento_independente_com_mailpit_e_fontes(render):
    model = render('docker-compose.dev.yml')
    services = model['services']
    assert set(services) == {'api', 'web', 'migrate', 'db', 'mailpit', 'djen-worker', 'djen-ml-worker', 'clamd'}
    for name in ('api', 'web', 'migrate', 'djen-worker', 'djen-ml-worker'):
        assert services[name]['build']['target'] == 'dev'
    assert services['api']['environment']['FLASK_ENV'] == 'development'
    assert services['api']['environment']['MAIL_SERVER'] == 'mailpit'
    assert services['api']['environment']['DB_PORT'] == '3306'
    assert 'mailpit' in services['api']['depends_on']
    assert any(v['target'] == '/code/migrations' for v in services['migrate']['volumes'])
    assert all(not v.get('external') for v in model['volumes'].values())
    worker = services['djen-worker']
    assert worker['command'] == ['python', 'scripts/agendar_djen.py']
    assert worker['depends_on']['migrate']['condition'] == 'service_completed_successfully'
    assert worker['environment']['DB_HOST'] == 'db'
    assert any(v['target'] == '/code/scripts' and v['read_only'] for v in worker['volumes'])


def test_worker_modelos_em_ambos_composes(render):
    for arquivo in ('docker-compose.dev.yml', 'docker-compose.yml'):
        worker = render(arquivo)['services']['djen-ml-worker']
        assert worker['command'] == ['python', '-m', 'scripts.processar_djen_modelos']
        assert worker['depends_on']['migrate']['condition'] == 'service_completed_successfully'
        assert worker['environment']['DB_HOST'] == 'db'


@pytest.mark.parametrize('file', ['deploy/antivirus/compose.yml', 'docker-compose.dev.yml'])
def test_antivirus_isolamento_recursos_e_prontidao(render, file):
    model = render(file)
    scanner = model['services']['clamd']
    assert scanner['image'] == 'clamav/clamav:1.5.5@sha256:cc5dfc094ba3afcec914ce00a860e9263d24ac6625131fc69c943cdd2bae5f56'
    assert not scanner.get('ports')
    assert int(scanner['mem_limit']) == 4 * 1024**3
    assert int(scanner['mem_reservation']) == 3 * 1024**3
    assert set(scanner['networks']) == {'default', 'antivirus'}
    assert model['networks']['antivirus']['internal'] is True
    assert scanner['environment']['FRESHCLAM_CHECKS'] == '12'
    assert scanner['healthcheck']['test'] == ['CMD', 'clamdcheck.sh']
    assert len(scanner['configs']) == 2
    assert all(v['target'] != '/data/gestaolegal/uploads' for v in scanner['volumes'])
    if file == 'docker-compose.dev.yml':
        assert model['services']['api']['depends_on']['clamd']['condition'] == 'service_healthy'
    else:
        assert model['name'] == 'antivirus'
        assert model['networks']['antivirus']['name'] == 'clamav_shared'
        assert not model['networks']['default'].get('internal', False)
        assert model['volumes']['clamav_db']['name'] == 'antivirus_clamav_db'
        assert not model['volumes']['clamav_db'].get('external', False)
    for name, service in model['services'].items():
        if name not in ('api', 'clamd'):
            assert 'clamd' not in service.get('depends_on', {})
            assert 'antivirus' not in service.get('networks', {})


def test_implantacao_consumidora_do_antivirus_compartilhado(render):
    model = render('docker-compose.yml')
    assert 'clamd' not in model['services']
    assert 'clamav_db' not in model['volumes']
    assert not model.get('configs')
    assert model['networks']['antivirus']['name'] == 'clamav_shared'
    assert model['networks']['antivirus']['external'] is True
    api = model['services']['api']
    assert set(api['networks']) == {'default', 'antivirus'}
    assert api['environment']['CLAMAV_HOST'] == 'clamd'
    assert api['environment']['CLAMAV_PORT'] == '3310'
    assert 'clamd' not in api['depends_on']
    for name, service in model['services'].items():
        if name != 'api':
            assert 'antivirus' not in service.get('networks', {})


def test_antivirus_limites_e_reload_concorrente():
    config = (ROOT / 'docker/clamav/clamd.conf').read_text().splitlines()
    for directive in ('MaxThreads 4', 'MaxQueue 8', 'StreamMaxLength 100M',
                      'MaxFileSize 100M', 'ConcurrentDatabaseReload yes'):
        assert directive in config


def test_implantacao_aceita_endpoint_configurado(render):
    model = render('docker-compose.yml', env={'CLAMAV_HOST': 'scanner-alternativo',
                                             'CLAMAV_PORT': '13310'})
    assert model['services']['api']['environment']['CLAMAV_HOST'] == 'scanner-alternativo'
    assert model['services']['api']['environment']['CLAMAV_PORT'] == '13310'
