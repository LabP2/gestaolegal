"""Único ponto de contato com o filesystem dos anexos privados (#190).

Todo anexo — de caso, de evento ou geral — mora na raiz privada
(`PRIVATE_FILES_ROOT`), na pasta do tenant ativo e dentro de uma das
categorias declaradas em `PRIVATE_FILE_CATEGORIES`:
`<raiz>/<tenant_id>/<categoria>/<ref>` (docs/plano-multitenant.md, §8).

A pasta do tenant vem do `RequestContext`, sem fallback: fora de um tenant,
nenhum anexo é lido nem gravado. Não existe leitura no layout antigo
(`<raiz>/<categoria>`), porque um fallback seria o caminho por onde um NPJ
leria a pasta de outro. Os anexos de antes da multitenancy vão para `1/` com
`scripts/mover_arquivos_tenant.py`. O banco guarda a **referência** (o nome gerado,
relativo à categoria), nunca o caminho absoluto: assim a raiz pode mudar de
lugar sem reescrever registro nenhum.

A raiz é lida de `current_app.config` a cada chamada. Constante capturada no
import congelaria a config e impediria `monkeypatch` por teste.
"""

import logging
import mimetypes
import os
import uuid
from typing import Final

from flask import current_app
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

from gestaolegal.exceptions import ValidationException
from gestaolegal.utils.request_context import RequestContext

logger = logging.getLogger(__name__)

# A imagem slim não tem /etc/mime.types e o Python 3.11 não conhece .ogg nem .m4a:
# sem isto o download sairia como application/octet-stream.
for _ext, _tipo in {
    ".mp3": "audio/mpeg", ".mp4": "video/mp4", ".m4a": "audio/mp4", ".ogg": "audio/ogg",
    ".opus": "audio/ogg", ".tif": "image/tiff", ".tiff": "image/tiff", ".bmp": "image/bmp",
}.items():
    mimetypes.add_type(_tipo, _ext)

REF_MAX = 300
"""Teto da referência gravada no banco (as colunas são String(300))."""

NAME_MAX = 255
"""Teto de um componente de nome no filesystem (ext4, xfs, overlayfs).

Menor que `REF_MAX`: a coluna aceita 300, o disco não. O nome gerado respeita
os dois, e o excedente é cortado do nome original, nunca da extensão.
"""

DOWNLOAD_HEADERS: Final[dict[str, str]] = {
    "Content-Disposition": "attachment",
    "Cache-Control": "private, no-store",
}
"""Cabeçalhos exigidos em todo download de anexo privado."""


class PrivateFileError(ValidationException):
    """Referência ou categoria inaceitável para a raiz privada."""

    def __init__(self, message: str):
        super().__init__(message, field="arquivo")


def _root() -> str:
    root = current_app.config.get("PRIVATE_FILES_ROOT")
    if not root:
        raise PrivateFileError("Raiz privada dos anexos não configurada")
    return os.path.realpath(str(root))


def tenant_dir() -> str:
    """Pasta do tenant ativo dentro da raiz. Sem tenant, RuntimeError.

    Usa o id, não o slug: o id é imutável e é o que as FKs usam.
    """
    return os.path.join(_root(), str(RequestContext.get_tenant()))


def categoria_dir(categoria: str) -> str:
    """Diretório da categoria no tenant ativo, criado se ainda não existir."""
    categorias = current_app.config.get("PRIVATE_FILE_CATEGORIES", ())
    if categoria not in categorias:
        raise PrivateFileError(f"Categoria de arquivo desconhecida: {categoria!r}")
    caminho = os.path.join(tenant_dir(), categoria)
    os.makedirs(caminho, exist_ok=True)
    return os.path.realpath(caminho)


def _validar_ref(ref: str | None) -> str:
    if not ref or not ref.strip():
        raise PrivateFileError("Referência de arquivo vazia")
    ref = ref.strip()
    if len(ref) > REF_MAX:
        raise PrivateFileError(
            f"Referência de arquivo excede {REF_MAX} caracteres"
        )
    if os.path.isabs(ref) or ref.startswith("\\") or ":" in ref:
        raise PrivateFileError("Referência de arquivo não pode ser caminho absoluto")
    normalizada = ref.replace("\\", "/")
    partes = normalizada.split("/")
    if any(parte in ("", ".", "..") for parte in partes):
        raise PrivateFileError("Referência de arquivo inválida")
    return normalizada


def _confinar(base: str, caminho: str) -> str:
    """Realpath de `caminho` só é aceito se ficar dentro de `base`.

    Cobre o symlink que aponta para fora: o realpath segue o link, e o
    prefixo denuncia a fuga.
    """
    real = os.path.realpath(caminho)
    if real != base and not real.startswith(base + os.sep):
        raise PrivateFileError("Referência de arquivo fora da raiz privada")
    return real


def gerar_ref(filename: str | None) -> str:
    """`<uuid4>_<secure_filename>`, com a extensão preservada.

    O UUID substitui o timestamp de segundos usado até aqui, que colidia
    quando dois uploads caíam no mesmo segundo.
    """
    seguro = secure_filename(filename or "") or "arquivo"
    prefixo = f"{uuid.uuid4().hex}_"
    disponivel = min(REF_MAX, NAME_MAX) - len(prefixo)
    if len(seguro) > disponivel:
        raiz, extensao = os.path.splitext(seguro)
        extensao = extensao[:disponivel]
        seguro = raiz[: disponivel - len(extensao)] + extensao
    return prefixo + seguro


def nome_original(ref: str | None) -> str:
    """Nome que o usuário enviou, sem o prefixo de unicidade.

    A referência é `<uuid4hex>_<nome>`; o download devolve o `<nome>`. Se a
    referência não tiver o prefixo (registro herdado da 2.0), devolve ela
    mesma.
    """
    if not ref:
        return "arquivo"
    nome = ref.rsplit("/", 1)[-1]
    prefixo, separador, resto = nome.partition("_")
    if separador and len(prefixo) == 32 and all(c in "0123456789abcdef" for c in prefixo):
        return resto or nome
    return nome


def nome_exibicao(filename: str | None) -> str:
    """Nome enviado pelo usuário, com acentos, para mostrar e baixar.

    Só o último componente do caminho (navegadores antigos mandam o caminho
    inteiro), sem caracteres de controle e com no máximo `NAME_MAX`
    caracteres, cortados do nome e não da extensão. Nunca vai para o disco:
    lá vale a referência de `gerar_ref`.
    """
    nome = (filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    nome = " ".join("".join(c for c in nome if c.isprintable()).split())
    if not nome:
        return "arquivo"
    if len(nome) > NAME_MAX:
        raiz, extensao = os.path.splitext(nome)
        extensao = extensao[:NAME_MAX]
        nome = raiz[: NAME_MAX - len(extensao)] + extensao
    return nome


def aplicar_headers_download(resposta):
    """Marca a resposta como download privado, sem cache.

    O `Content-Disposition` só é escrito se ninguém já tiver posto um:
    `send_file(as_attachment=True)` põe, e o dele carrega o nome do arquivo.
    """
    for header, valor in DOWNLOAD_HEADERS.items():
        if header == "Content-Disposition" and header in resposta.headers:
            continue
        resposta.headers[header] = valor
    return resposta


def exists(categoria: str, ref: str | None) -> bool:
    """O anexo está de fato no volume? Referência inválida é erro, não `False`."""
    return os.path.isfile(resolve(categoria, ref))


def resolve(categoria: str, ref: str | None) -> str:
    """Caminho absoluto da referência, confinado à categoria do tenant ativo.

    O confinamento é o que impede ler a pasta de outro tenant: `..` e
    symlink que saiam de `<raiz>/<tenant>/<categoria>` são recusados.

    Não exige que o arquivo exista — quem lê é que decide o que fazer com a
    ausência.
    """
    base = categoria_dir(categoria)
    return _confinar(base, os.path.join(base, _validar_ref(ref)))


def save(categoria: str, file: FileStorage) -> str:
    """Grava o upload e devolve a referência a guardar no banco.

    Escreve num temporário dentro do próprio volume e publica com
    `os.replace` (atômico no mesmo filesystem). O destino é criado com
    `O_EXCL`: nunca sobrescreve um arquivo já existente. Em qualquer falha o
    temporário é removido.
    """
    base = categoria_dir(categoria)
    ref = gerar_ref(file.filename)
    destino = _confinar(base, os.path.join(base, ref))

    temporario = os.path.join(base, f".tmp_{uuid.uuid4().hex}")
    try:
        with open(temporario, "wb") as saida:
            file.save(saida)
        fd = os.open(destino, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        os.replace(temporario, destino)
    except Exception:
        _remover_temporario(temporario)
        raise
    logger.info(f"Anexo gravado em {categoria}/{ref}")
    return ref


def remove(categoria: str, ref: str | None) -> None:
    """Apaga o anexo. Ausência não é erro; referência inválida é."""
    caminho = resolve(categoria, ref)
    try:
        os.remove(caminho)
    except FileNotFoundError:
        logger.info(f"Anexo já ausente ao remover: {categoria}/{ref}")
    except OSError as e:
        logger.warning(f"Não foi possível remover {caminho}: {e}")


def _remover_temporario(caminho: str) -> None:
    try:
        os.remove(caminho)
    except OSError:
        pass
