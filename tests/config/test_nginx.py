"""O proxy do front não pode barrar upload que a API aceita."""
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]

for nome in ('DB_USER', 'DB_PASSWORD', 'DB_HOST', 'DB_NAME', 'JWT_SECRET_KEY'):
    os.environ.setdefault(nome, 'teste')

from gestaolegal.config import Config  # noqa: E402


def test_nginx_aceita_o_maior_upload_da_api():
    conf = (ROOT / 'web/nginx.conf').read_text()
    bloco_api = conf[conf.index('location /api/'):]
    bloco_api = bloco_api[:bloco_api.index('}')]
    achado = re.search(r'client_max_body_size\s+(\d+)m;', bloco_api)
    assert achado, 'location /api/ sem client_max_body_size: nginx barra acima de 1 MB'
    assert int(achado.group(1)) * 1024 * 1024 > Config.MAX_CONTENT_LENGTH


def test_orcamento_upload_e_scan():
    assert Config.MAX_FILE_SIZE == 100 * 1024 * 1024
    assert Config.MAX_CONTENT_LENGTH == Config.MAX_FILE_SIZE + 1024 * 1024
    nginx = (ROOT / 'web/nginx.conf').read_text()
    assert 'proxy_request_buffering on;' in nginx
    assert 'client_body_timeout 210s;' in nginx
    assert 'proxy_read_timeout 210s;' in nginx
    assert 'proxy_send_timeout 210s;' in nginx
    assert 'error_page 413 = @upload_grande;' in nginx
    assert 'O arquivo excede o tamanho máximo de 100 MB' in nginx
    assert '"--timeout", "180"' in (ROOT / 'Dockerfile').read_text()
    clamd = (ROOT / 'docker/clamav/clamd.conf').read_text()
    for directive in ('StreamMaxLength 100M', 'MaxFileSize 100M', 'MaxScanSize 400M',
                      'AlertExceedsMax yes', 'MaxScanTime 90000', 'ReadTimeout 30'):
        assert directive in clamd.splitlines()
    assert Config.CLAMAV_TIMEOUT == 120
