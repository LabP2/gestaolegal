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
