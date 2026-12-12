"""Áudio, vídeo e imagens TIFF/BMP: assinatura do conteúdo e download como anexo."""
from io import BytesIO

import pytest
from werkzeug.datastructures import FileStorage

from gestaolegal.exceptions import ValidationException
from gestaolegal.services.anexo_service import AnexoService
from tests.api.conftest import get_success_data
from tests.api.test_caso_arquivos_navegador_api import caso_id, _enviar  # noqa: F401

FTYP = b"\x00\x00\x00\x18ftyp"
OGG = b"OggS\x00\x02" + b"\x00" * 20 + b"\x01\x13"
# Arquivos mínimos sintéticos: só a assinatura e alguns bytes.
VALIDOS = [
    (".mp3", b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 32, "audio/mpeg"),
    (".mp3", b"\xff\xfb\x90\x64" + b"\x00" * 32, "audio/mpeg"),
    (".mp4", FTYP + b"isom\x00\x00\x02\x00" + b"\x00" * 16, "video/mp4"),
    (".m4a", FTYP + b"M4A \x00\x00\x00\x00" + b"\x00" * 16, "audio/mp4"),
    (".ogg", OGG + b"\x01vorbis" + b"\x00" * 16, "audio/ogg"),
    (".opus", OGG + b"OpusHead\x01\x02" + b"\x00" * 16, "audio/ogg"),
    (".tif", b"II*\x00\x08\x00\x00\x00" + b"\x00" * 16, "image/tiff"),
    (".tiff", b"MM\x00*\x00\x00\x00\x08" + b"\x00" * 16, "image/tiff"),
    (".bmp", b"BM" + b"\x00" * 52, "image/bmp"),
]


@pytest.mark.parametrize(("ext", "conteudo", "mime"), VALIDOS)
def test_midia_aceita_e_baixada_como_anexo(client, auth_headers, caso_id, ext, conteudo, mime):
    a = get_success_data(_enviar(client, auth_headers, caso_id, conteudo, "gravacao" + ext))
    download = client.get(f"/api/caso/{caso_id}/arquivos/{a['id']}/download", headers=auth_headers)
    assert download.status_code == 200
    assert download.data == conteudo
    assert download.mimetype == mime
    assert download.headers["Content-Disposition"].startswith("attachment")


@pytest.mark.parametrize(("ext", "conteudo", "_mime"), VALIDOS)
def test_validacao_compartilhada_aceita_midia(app, ext, conteudo, _mime):
    """Evento, orientação, atendido e arquivos gerais usam este mesmo validador."""
    with app.app_context():
        AnexoService._validar_anexo(FileStorage(stream=BytesIO(conteudo), filename="a" + ext))


FALSOS = [
    (".mp3", b"isto nao e audio, so texto" * 4),
    (".mp3", b"\xff\xd8\xff\xe0" + b"\x00" * 32),  # JPEG renomeado
    (".m4a", b"MZ\x90\x00" + b"\x00" * 32),
    (".mp4", b"\x00\x00\x00\x18moov" + b"\x00" * 16),
    (".ogg", b"ID3\x04" + b"\x00" * 32),
    (".opus", OGG + b"\x01vorbis" + b"\x00" * 16),  # Ogg Vorbis não é Opus
    (".tif", b"BM" + b"\x00" * 32),
    (".bmp", b"\x89PNG\r\n\x1a\n" + b"\x00" * 32),
]


@pytest.mark.parametrize(("ext", "conteudo"), FALSOS)
def test_conteudo_falso_recusado(client, auth_headers, caso_id, ext, conteudo):
    resposta = _enviar(client, auth_headers, caso_id, conteudo, "falso" + ext)
    assert resposta.status_code == 400
    assert f"não corresponde a um {ext}" in resposta.json["error"]["message"]


@pytest.mark.parametrize("ext", [".zip", ".rar", ".htm", ".html", ".xml"])
def test_formatos_fora_da_lista_continuam_recusados(app, ext):
    with app.app_context(), pytest.raises(ValidationException, match="não permitido"):
        AnexoService._validar_anexo(FileStorage(stream=BytesIO(b"PK\x03\x04"), filename="a" + ext))
