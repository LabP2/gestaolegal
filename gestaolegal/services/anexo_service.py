from gestaolegal.services.anexo_politicas import PASTAS_PROFUNDIDADE_MAX, PASTAS_RESERVADAS_RAIZ
import logging
import os
import tempfile
import zipfile
import ntpath
from xml.parsers import expat
import olefile
from typing import IO, Final

from flask import current_app
from werkzeug.datastructures import FileStorage

from gestaolegal.database.session import get_session, transaction
from gestaolegal.exceptions import (ConflictException, DatabaseException, FileOperationException,
    ForbiddenException, GestaoLegalException, NotFoundException, ValidationException)
from gestaolegal.models.arquivo_caso import ArquivoCaso, PastaCaso
from gestaolegal.repositories.anexo_repository import AnexoRepository
from gestaolegal.repositories.user_repository import UserRepository
from gestaolegal.services import private_file_storage, antivirus_service
from gestaolegal.services.anexo_politicas import PoliticaAnexo
from gestaolegal.utils.request_context import RequestContext
from gestaolegal.utils.tempo import agora_utc
from gestaolegal.utils.texto import normalizar_chave

logger = logging.getLogger(__name__)

# Os mesmos tipos do anexo de evento. Cada extensão exige a assinatura do
# conteúdo: um executável renomeado para .pdf não passa.
ASSINATURAS_ANEXO: Final[dict[str, tuple[bytes, ...]]] = {
    ".pdf": (b"%PDF-",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".doc": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",),
    ".xls": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",),
    ".xlsx": (b"PK\x03\x04",),
    ".pptx": (b"PK\x03\x04",),
    ".odp": (b"PK\x03\x04",),
    ".ods": (b"PK\x03\x04",),
    ".docx": (b"PK\x03\x04",),
    ".odt": (b"PK\x03\x04",),
    ".rtf": (b"{\\rtf",),
    ".txt": (),
    # Áudio e vídeo: MP3 aceita também quadro MPEG sem ID3 (ver _conteudo_confere).
    ".mp3": (b"ID3",),
    ".mp4": (),
    ".m4a": (),
    ".ogg": (b"OggS",),
    ".opus": (b"OggS",),
    ".tif": (b"II*\x00", b"MM\x00*"),
    ".tiff": (b"II*\x00", b"MM\x00*"),
    ".bmp": (b"BM",),
}
EXTENSOES_ANEXO: Final = frozenset(ASSINATURAS_ANEXO)
BOMS_UTF16: Final = (b"\xff\xfe", b"\xfe\xff")

# Teto do zip montado no volume: o download em lote não pode virar cópia do acervo.
ZIP_MAX_ARQUIVOS: Final = 100
PASTA_NOME_MAX: Final = 100
PASTA_EVENTOS: Final = "Eventos"
ZIP_MAX_BYTES: Final = 200 * 1024 * 1024


def _conteudo_confere(extensao: str, inicio: bytes) -> bool:
    if extensao == ".txt":
        return inicio.startswith(BOMS_UTF16) or b"\x00" not in inicio
    if extensao == ".pdf":
        # Leitores de PDF aceitam lixo antes do cabeçalho no primeiro KB.
        return b"%PDF-" in inicio[:1024]
    if extensao in (".mp4", ".m4a"):
        return inicio[4:8] == b"ftyp"
    if extensao == ".mp3" and len(inicio) >= 2 and inicio[0] == 0xFF:
        # Quadro MPEG: sync de 11 bits, versão e camada não reservadas.
        b = inicio[1]
        return b & 0xE0 == 0xE0 and b & 0x18 != 0x08 and b & 0x06 != 0
    if extensao == ".opus":
        # O primeiro pacote Ogg de um Opus é o cabeçalho OpusHead.
        return inicio.startswith(b"OggS") and b"OpusHead" in inicio[:300]
    return inicio.startswith(ASSINATURAS_ANEXO[extensao])


MIMETYPE_ODT: Final = b"application/vnd.oasis.opendocument.text"
MIMETYPE_ODS: Final = b"application/vnd.oasis.opendocument.spreadsheet"
MIMETYPE_ODP: Final = b"application/vnd.oasis.opendocument.presentation"
PACOTES_OOXML: Final = {".docx": "word/", ".xlsx": "xl/", ".pptx": "ppt/"}
PACOTES_ODF: Final = {".odt": MIMETYPE_ODT, ".ods": MIMETYPE_ODS, ".odp": MIMETYPE_ODP}
CONTEUDO_ATIVO: Final = "Arquivo com macro ou conteúdo executável não é aceito."


# Limites de inspeção independentes do limite de upload de 100 MB.
PACOTE_MAX_BYTES: Final = 200 * 1024 * 1024
PACOTE_MAX_ENTRADAS: Final = 10_000
PACOTE_MAX_TAXA: Final = 100
PACOTE_ENTRADA_GRANDE: Final = 1024 * 1024
PACOTE_XML_MAX_BYTES: Final = 1024 * 1024
PACOTE_LIMITES: Final = "Pacote Office excede os limites de descompactação."


def _validar_limites_pacote(zf: zipfile.ZipFile) -> None:
    entradas = zf.infolist()
    if len(entradas) > PACOTE_MAX_ENTRADAS or sum(e.file_size for e in entradas) > PACOTE_MAX_BYTES:
        raise ValidationException(PACOTE_LIMITES, field="arquivo")
    for entrada in entradas:
        nome = entrada.filename.replace("\\", "/")
        if ntpath.isabs(nome) or ntpath.splitdrive(nome)[0] or ".." in nome.split("/"):
            raise ValidationException("Pacote Office contém caminho de entrada inválido.", field="arquivo")
        if entrada.file_size >= PACOTE_ENTRADA_GRANDE and entrada.file_size > max(entrada.compress_size, 1) * PACOTE_MAX_TAXA:
            raise ValidationException(PACOTE_LIMITES, field="arquivo")


def _ler_entrada_limitada(zf, entrada, limite):
    # Não confiar no tamanho do diretório central para limitar a leitura real.
    with zf.open(entrada) as stream:
        dados = stream.read(limite + 1)
    if len(dados) > limite:
        raise ValidationException(PACOTE_LIMITES, field="arquivo")
    return dados


def _validar_xml_pacote(dados: bytes, *, relacoes=False) -> None:
    # Expat não constrói árvore; DTD é proibido antes de declarar/expandir entidades.
    # Nenhum resolver externo é instalado. O chamador limita os bytes de entrada.
    parser = expat.ParserCreate(namespace_separator="}")

    def recusar_dtd(*args):
        raise ValidationException("Pacote Office contém XML com DTD ou entidades não permitidas.", field="arquivo")

    def elemento(nome, atributos):
        if relacoes and nome.rsplit("}", 1)[-1].casefold() == "relationship":
            tipo = atributos.get("Type", "").rstrip("/").rsplit("/", 1)[-1].casefold()
            if tipo in ("oleobject", "package"):
                raise ValidationException(CONTEUDO_ATIVO, field="arquivo")

    parser.StartDoctypeDeclHandler = recusar_dtd
    parser.EntityDeclHandler = recusar_dtd
    parser.ExternalEntityRefHandler = recusar_dtd
    parser.StartElementHandler = elemento
    parser.Parse(dados, True)


def _recusar_conteudo_ativo(zf: zipfile.ZipFile, extensao: str) -> None:
    for entrada in zf.infolist():
        partes = [p.casefold() for p in entrada.filename.replace("\\", "/").split("/") if p not in ("", ".")]
        if not partes:
            continue
        ativo = False
        if extensao in PACOTES_OOXML:
            ativo = partes[-1] == "vbaproject.bin"
            if partes[-1].endswith(".rels") and not entrada.is_dir():
                _validar_xml_pacote(_ler_entrada_limitada(zf, entrada, PACOTE_XML_MAX_BYTES), relacoes=True)
            if "embeddings" in partes[:-1] and not entrada.is_dir():
                nome = partes[-1]
                ativo = ativo or (nome.startswith("oleobject") and nome.endswith(".bin"))
                if not ativo:
                    with zf.open(entrada) as embutido:
                        inicio = embutido.read(8)
                    ativo = inicio.startswith((b"MZ", b"\x7fELF", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", b"PK\x03\x04", b"PK\x05\x06"))
        elif extensao in PACOTES_ODF:
            ativo = partes[0] in ("basic", "scripts")
        if ativo:
            raise ValidationException(CONTEUDO_ATIVO, field="arquivo")


def _ole_confere(stream) -> bool:
    try:
        with olefile.OleFileIO(stream, raise_defects=olefile.DEFECT_INCORRECT) as ole:
            for caminho in ole.listdir(streams=True, storages=True):
                partes = [p.casefold() for p in caminho]
                if "_vba_project" in partes or any(
                    partes[i:i + 2] == ["macros", "vba"] for i in range(len(partes) - 1)
                ):
                    raise ValidationException(CONTEUDO_ATIVO, field="arquivo")
        return True
    except (OSError, ValueError):
        return False
    finally:
        stream.seek(0)


def _pacote_confere(extensao: str, stream) -> bool:
    """Documentos e planilhas ZIP precisam ter a estrutura do formato anunciado."""
    try:
        with zipfile.ZipFile(stream) as zf:
            _validar_limites_pacote(zf)
            _recusar_conteudo_ativo(zf, extensao)
            nomes = set(zf.namelist())
            if extensao in PACOTES_OOXML:
                if "[Content_Types].xml" in nomes:
                    _validar_xml_pacote(_ler_entrada_limitada(zf, "[Content_Types].xml", PACOTE_XML_MAX_BYTES))
                prefixo = PACOTES_OOXML[extensao]
                return "[Content_Types].xml" in nomes and any(
                    n.startswith(prefixo) for n in nomes
                )
            mimetype = PACOTES_ODF[extensao]
            return (
                "mimetype" in nomes
                and zf.getinfo("mimetype").file_size <= len(mimetype) + 2
                and _ler_entrada_limitada(zf, "mimetype", len(mimetype) + 2).strip() == mimetype
            )
    except (zipfile.BadZipFile, expat.ExpatError, KeyError, OSError, RuntimeError, NotImplementedError):
        return False
    finally:
        stream.seek(0)


def _sem_repetir(nome: str, usados: set[str]) -> str:
    """"nome (2).ext", "nome (3).ext"... até não colidir, sem passar de NAME_MAX."""
    raiz, extensao = os.path.splitext(nome)
    candidato, n = nome, 1
    while candidato.casefold() in usados:
        n += 1
        sufixo = f" ({n}){extensao}"
        candidato = raiz[: private_file_storage.NAME_MAX - len(sufixo)] + sufixo
    usados.add(candidato.casefold())
    return candidato


def _max_arquivo_bytes() -> int:
    return int(current_app.config["MAX_FILE_SIZE"])


class AnexoService:
    def __init__(self, politica: PoliticaAnexo, *, zip_max_arquivos=ZIP_MAX_ARQUIVOS,
                 zip_max_bytes=ZIP_MAX_BYTES):
        self.politica = politica
        self.arquivo_repository = AnexoRepository()
        self.user_repository = UserRepository()
        self.zip_max_arquivos = zip_max_arquivos
        self.zip_max_bytes = zip_max_bytes

    def _dono_visivel(self, dono_id: int) -> bool:
        return self.politica.visivel(dono_id) is not None

    def listar(self, dono_id: int) -> list[ArquivoCaso]:
        logger.info(f"Finding arquivos for caso id: {dono_id}")
        if not self._dono_visivel(dono_id):
            raise NotFoundException(resource=self.politica.rotulo, resource_id=dono_id)
        arquivos = self._completar(self.arquivo_repository.do_dono(self.politica.coluna, dono_id))
        logger.info(f"Found {len(arquivos)} arquivos for caso id: {dono_id}")
        return arquivos

    def _completar(self, arquivos: list[ArquivoCaso]) -> list[ArquivoCaso]:
        """Nome de exibição (com fallback na referência) e autor resumido."""
        ids = list({a.id_criado_por for a in arquivos if a.id_criado_por is not None})
        autores = {u.id: {"id": u.id, "nome": u.nome}
                   for u in self.user_repository.get_by_ids(ids)}
        for arquivo in arquivos:
            arquivo.nome = arquivo.nome or private_file_storage.nome_original(arquivo.link_arquivo)
            arquivo.criado_por = autores.get(arquivo.id_criado_por)
        return arquivos


    def find_arquivo_by_id(self, arquivo_id: int, dono_id: int) -> ArquivoCaso | None:
        """Anexo pelo id, **sempre** dentro de um caso da unidade ativa.

        O `dono_id` não é opcional de propósito: sem ele, qualquer id de anexo
        de qualquer unidade voltaria.
        """
        return self.validar_arquivo(arquivo_id, dono_id)

    def validar_arquivo(
        self, arquivo_id: int, dono_id: int
    ) -> ArquivoCaso | None:
        logger.info(f"Validating arquivo {arquivo_id} for caso {dono_id}")
        if not self._dono_visivel(dono_id):
            logger.warning(f"Caso {dono_id} is not in the active unidade")
            return None

        arquivo = self.arquivo_repository.find_by_id(arquivo_id)

        if not arquivo:
            logger.warning(f"Arquivo not found with id: {arquivo_id}")
            return None

        if getattr(arquivo, self.politica.coluna) != dono_id:
            logger.warning(f"Arquivo {arquivo_id} does not belong to caso {dono_id}")
            return None

        return arquivo

    def get_arquivo_for_download(
        self, arquivo_id: int, dono_id: int
    ) -> tuple[str, str]:
        """
        Get the file path for downloading an arquivo.

        Args:
            arquivo_id: ID of the arquivo
            dono_id: ID of the caso (for validation)

        Returns:
            Tupla (caminho absoluto no volume privado, nome a oferecer ao
            usuário). O caminho nunca sai daqui para o banco nem para a
            resposta da API.

        Raises:
            NotFoundException: If arquivo is not found or doesn't belong to caso
            FileOperationException: If file doesn't exist in filesystem
        """
        logger.info(f"Getting arquivo {arquivo_id} for download from caso {dono_id}")

        arquivo = self.validar_arquivo(arquivo_id, dono_id)
        if not arquivo:
            raise NotFoundException(resource="Arquivo", resource_id=arquivo_id)

        if arquivo.indisponivel_origem:
            raise FileOperationException("Arquivo indisponível no acervo original", operation="download")

        if not arquivo.link_arquivo:
            logger.warning(f"Arquivo {arquivo_id} has no file path")
            raise FileOperationException(
                "Arquivo não possui link no sistema", operation="download"
            )

        if not private_file_storage.exists(self.politica.categoria, arquivo.link_arquivo):
            logger.error(f"Anexo ausente no volume privado: {arquivo.link_arquivo}")
            raise FileOperationException(
                "Arquivo não encontrado no servidor", operation="download"
            )

        logger.info(f"Arquivo {arquivo_id} ready for download: {arquivo.link_arquivo}")
        return (
            private_file_storage.resolve(self.politica.categoria, arquivo.link_arquivo),
            arquivo.nome or private_file_storage.nome_original(arquivo.link_arquivo),
        )

    def upload_arquivo(
        self, dono_id: int, file: FileStorage, id_pasta: int | None = None
    ) -> ArquivoCaso:
        """
        Upload a file for a caso.

        Args:
            dono_id: ID of the caso
            file: File to upload

        Returns:
            Created ArquivoCaso instance

        Raises:
            NotFoundException: If caso is not found
            ValidationException: If file is invalid
            FileOperationException: If file upload fails
        """
        logger.info(f"Uploading arquivo for caso id: {dono_id}")

        caso = self.politica.visivel(dono_id, envio=True)
        if not caso:
            logger.error(f"Caso not found with id: {dono_id}")
            raise NotFoundException(resource=self.politica.rotulo, resource_id=dono_id)

        if RequestContext.get_current_user().urole not in self.politica.papeis_anexam:
            raise ForbiddenException("Sem permissão para enviar arquivos")
        if id_pasta is not None:
            self._pasta_do_dono(id_pasta, dono_id)
        tamanho = self._validar_anexo(file, dono=self.politica.categoria, registro_id=dono_id)
        nome = self._nome_livre(
            dono_id, id_pasta, private_file_storage.nome_exibicao(file.filename)
        )
        user_id = RequestContext.get_current_user().id

        ref = None
        try:
            ref = private_file_storage.save(self.politica.categoria, file)

            with transaction():
                arquivo_id = self.arquivo_repository.create(
                    {
                        self.politica.coluna: dono_id,
                        "link_arquivo": ref,
                        "nome": nome,
                        "tamanho": tamanho,
                        "criado_em": agora_utc(),
                        "id_criado_por": user_id,
                        "id_pasta": id_pasta,
                    }
                )
                self.politica.registrar(
                    dono_id, user_id, "arquivo_envio", f"Arquivo enviado: {nome}"[:500]
                )
                arquivo = self.arquivo_repository.find_by_id(arquivo_id)
                if not arquivo:
                    raise DatabaseException("Falha ao criar arquivo no banco de dados")
        except Exception as e:
            # A transação não confirmou: o arquivo recém-gravado não é
            # referenciado por ninguém e não pode ficar no volume.
            if ref:
                private_file_storage.remove(self.politica.categoria, ref)
            if isinstance(e, GestaoLegalException):
                raise
            logger.error(
                f"Error uploading arquivo for caso {dono_id}: {str(e)}", exc_info=True
            )
            raise FileOperationException(
                f"Erro ao fazer upload do arquivo: {str(e)}", operation="upload"
            )

        logger.info(f"Arquivo created successfully with id: {arquivo_id}")
        return self._completar([arquivo])[0]

    @staticmethod
    def _validar_anexo(file: FileStorage, **contexto) -> int:
        """Tipo (extensão e conteúdo) e tamanho do anexo. Devolve o tamanho."""
        if not file or not file.filename:
            logger.warning("Invalid file provided for upload")
            raise ValidationException("Arquivo inválido", field="arquivo")

        extensao = os.path.splitext(file.filename)[1].lower()
        if extensao not in ASSINATURAS_ANEXO:
            logger.warning(f"Rejected caso upload of type {extensao!r}")
            permitidas = ", ".join(sorted(ASSINATURAS_ANEXO))
            raise ValidationException(
                f"Tipo de arquivo não permitido. Aceitos: {permitidas}",
                field="arquivo",
            )

        file.stream.seek(0)
        inicio = file.stream.read(8192)
        file.stream.seek(0, os.SEEK_END)
        size = file.stream.tell()
        file.stream.seek(0)
        limite = _max_arquivo_bytes()
        if size > limite:
            logger.warning("Rejected oversized upload (%s bytes)", size)
            raise ValidationException(
                f"O arquivo excede o tamanho máximo de {limite // (1024 * 1024)} MB",
                field="arquivo",
            )
        if not _conteudo_confere(extensao, inicio) or (
            extensao in (*PACOTES_OOXML, *PACOTES_ODF) and not _pacote_confere(extensao, file.stream)
        ) or (
            extensao in (".doc", ".xls") and not _ole_confere(file.stream)
        ):
            logger.warning("Rejected upload with mismatched content")
            raise ValidationException(
                f"O conteúdo do arquivo não corresponde a um {extensao}",
                field="arquivo",
            )
        antivirus_service.verificar_stream(file.stream, size, **contexto)
        return size

    def replace_arquivo(
        self, arquivo_id: int, dono_id: int, file: FileStorage
    ) -> ArquivoCaso:
        """Substitui o PDF de um anexo existente, mantendo o mesmo registro.

        Equivale ao "editar arquivo do caso" da v2. O arquivo antigo só é
        apagado do disco depois que o novo foi gravado e o banco atualizado.
        """
        logger.info(f"Replacing arquivo {arquivo_id} of caso {dono_id}")

        arquivo = self.validar_arquivo(arquivo_id, dono_id)
        if not arquivo:
            raise NotFoundException(resource="Arquivo", resource_id=arquivo_id)

        if self.politica.autor_pode_excluir:
            self._exigir_edicao(arquivo, "gerir")
        elif RequestContext.get_current_user().urole not in self.politica.papeis_gerem:
            raise ForbiddenException("Sem permissão para gerir arquivos")

        tamanho = self._validar_anexo(file, dono=self.politica.categoria,
                                      operacao="substituicao", registro_id=arquivo_id)
        nome = self._nome_livre(
            dono_id,
            arquivo.id_pasta,
            private_file_storage.nome_exibicao(file.filename),
            ignorar=arquivo_id,
        )
        anterior = arquivo.nome or private_file_storage.nome_original(arquivo.link_arquivo)

        nova_ref = None
        try:
            nova_ref = private_file_storage.save(self.politica.categoria, file)
            with transaction():
                self.arquivo_repository.update(
                    arquivo_id,
                    {
                        "link_arquivo": nova_ref,
                        "indisponivel_origem": False,
                        "nome": nome,
                        "tamanho": tamanho,
                    },
                )
                self.politica.registrar(
                    dono_id,
                    RequestContext.get_current_user().id,
                    "arquivo_substituicao",
                    f"Arquivo substituído: {anterior} → {nome}"[:500],
                )
        except Exception as e:
            # Nada confirmado: some com o novo e o anexo anterior segue de pé.
            if nova_ref:
                private_file_storage.remove(self.politica.categoria, nova_ref)
            if isinstance(e, GestaoLegalException):
                raise
            logger.error(f"Error replacing arquivo {arquivo_id}: {e}", exc_info=True)
            raise FileOperationException(
                f"Erro ao substituir o arquivo: {e}", operation="upload"
            )

        # Dentro de uma requisição transaction() não confirma; o anexo antigo
        # só sai do volume depois que o banco aponta para o novo.
        get_session().commit()
        antigo = arquivo.link_arquivo
        if antigo and antigo != nova_ref:
            self._remover_do_volume(antigo, contexto=f"anexo {arquivo_id} substituído")

        atualizado = self.arquivo_repository.find_by_id(arquivo_id)
        if not atualizado:
            raise DatabaseException("Falha ao atualizar arquivo no banco de dados")
        return self._completar([atualizado])[0]

    def rename_arquivo(self, arquivo_id: int, dono_id: int, nome: object) -> ArquivoCaso:
        """Troca só o nome de exibição; o arquivo no volume fica intacto.

        Renomeiam os gerentes de anexos e quem enviou o arquivo, se o papel
        ainda anexa: colab_proj é só leitura e isso prevalece sobre a autoria.
        Anexo sem autor (anterior aos metadados) só pelos gerentes.
        """
        arquivo = self.validar_arquivo(arquivo_id, dono_id)
        if not arquivo:
            raise NotFoundException(resource="Arquivo", resource_id=arquivo_id)

        user = self._exigir_edicao(arquivo, "renomear")

        anterior = arquivo.nome or private_file_storage.nome_original(arquivo.link_arquivo)
        novo = self._nome_livre(
            dono_id, arquivo.id_pasta, self._validar_novo_nome(nome, anterior), ignorar=arquivo_id
        )
        if novo != anterior:
            with transaction():
                self.arquivo_repository.update(arquivo_id, {"nome": novo})
                self.politica.registrar(
                    dono_id,
                    user.id,
                    "arquivo_renomeado",
                    f"Arquivo renomeado: {anterior} → {novo}"[:500],
                )

        atualizado = self.arquivo_repository.find_by_id(arquivo_id)
        if not atualizado:
            raise DatabaseException("Falha ao atualizar arquivo no banco de dados")
        return self._completar([atualizado])[0]

    def _nome_livre(
        self, dono_id: int, id_pasta: int | None, nome: str, ignorar: int | None = None
    ) -> str:
        """Nome que não repete outro arquivo da mesma pasta (sem distinguir caixa)."""
        usados = {
            (a.nome or private_file_storage.nome_original(a.link_arquivo)).casefold()
            for a in self.arquivo_repository.do_dono(self.politica.coluna, dono_id)
            if a.id != ignorar and a.id_pasta == id_pasta
        }
        return _sem_repetir(nome, usados)

    def _exigir_edicao(self, arquivo: ArquivoCaso, acao: str):
        user = RequestContext.get_current_user()
        autor = (arquivo.id_criado_por is not None and arquivo.id_criado_por == user.id) or self.politica.gestor_adicional(getattr(arquivo, self.politica.coluna), user.id)
        if user.urole not in self.politica.papeis_gerem and not (
            autor and user.urole in self.politica.papeis_anexam
        ):
            raise ForbiddenException(f"Sem permissão para {acao} este arquivo")
        return user

    def mover_arquivo(
        self, arquivo_id: int, dono_id: int, id_pasta: object
    ) -> ArquivoCaso:
        """Põe o arquivo numa pasta do caso, ou na raiz com `id_pasta` nulo.

        Mesma permissão de renomear: gerentes e o autor, se o papel anexa.
        """
        arquivo = self.validar_arquivo(arquivo_id, dono_id)
        if not arquivo:
            raise NotFoundException(resource="Arquivo", resource_id=arquivo_id)
        user = self._exigir_edicao(arquivo, "mover")
        if id_pasta is not None and (isinstance(id_pasta, bool) or not isinstance(id_pasta, int)):
            raise ValidationException("Pasta inválida", field="id_pasta")
        destino = self._pasta_do_dono(id_pasta, dono_id) if id_pasta is not None else None
        if arquivo.id_pasta != id_pasta:
            nome = arquivo.nome or private_file_storage.nome_original(arquivo.link_arquivo)
            # No destino pode já haver um arquivo com o mesmo nome: ganha "(2)".
            livre = self._nome_livre(dono_id, id_pasta, nome, ignorar=arquivo_id)
            dados: dict = {"id_pasta": id_pasta}
            if livre != nome:
                dados["nome"] = livre
            onde = destino.nome if destino else "raiz do caso"
            with transaction():
                self.arquivo_repository.update(arquivo_id, dados)
                self.politica.registrar(
                    dono_id,
                    user.id,
                    "arquivo_movido",
                    (
                        f"Arquivo movido: {nome} → {onde}"
                        + (f" (como {livre})" if livre != nome else "")
                    )[:500],
                )
        atualizado = self.arquivo_repository.find_by_id(arquivo_id)
        if not atualizado:
            raise DatabaseException("Falha ao atualizar arquivo no banco de dados")
        return self._completar([atualizado])[0]

    # --- Pastas aninhadas ---------------------------------------------

    def pastas(self, dono_id: int) -> list[PastaCaso]:
        if not self._dono_visivel(dono_id):
            raise NotFoundException(resource=self.politica.rotulo, resource_id=dono_id)
        return self.arquivo_repository.pastas_do_dono(self.politica.coluna, dono_id)

    def _pasta_do_dono(self, pasta_id: int, dono_id: int) -> PastaCaso:
        pasta = (
            self.arquivo_repository.pasta(pasta_id)
            if self._dono_visivel(dono_id)
            else None
        )
        if not pasta or getattr(pasta, self.politica.coluna) != dono_id:
            raise NotFoundException(resource="Pasta", resource_id=pasta_id)
        return pasta

    def _validar_nome_pasta(
        self, dono_id: int, nome: object, ignorar: int | None = None, pai: int | None = None, pastas=None
    ) -> str:
        if not isinstance(nome, str) or not nome.strip():
            raise ValidationException("Informe o nome da pasta", field="nome")
        novo = " ".join(nome.split())
        if any(c in novo for c in "/\\") or not novo.isprintable():
            raise ValidationException(
                "O nome não pode conter barras nem caracteres de controle", field="nome"
            )
        if len(novo) > PASTA_NOME_MAX:
            raise ValidationException(
                f"O nome deve ter no máximo {PASTA_NOME_MAX} caracteres", field="nome"
            )
        chave = normalizar_chave(novo)
        reservados = PASTAS_RESERVADAS_RAIZ.get(self.politica.coluna, ()) if pai is None else ()
        for reservado in reservados:
            if chave == normalizar_chave(reservado):
                raise ValidationException(f'O nome "{reservado}" é reservado', field="nome")
        if any(
            p.id != ignorar and p.id_pasta_pai == pai and normalizar_chave(p.nome) == chave
            for p in (pastas if pastas is not None else self.pastas(dono_id))
        ):
            raise ConflictException("Já existe uma pasta com esse nome neste local")
        return novo

    @staticmethod
    def _validar_pai(pai, por_id):
        if pai is not None and (type(pai) is not int or pai <= 0):
            raise ValidationException("Pasta inválida", field="id_pasta_pai")
        if pai is not None and pai not in por_id:
            raise NotFoundException(resource="Pasta", resource_id=pai)

    @staticmethod
    def _validar_arvore(por_id, alterada, pai):
        pais = {id: p.id_pasta_pai for id, p in por_id.items()}
        pais[alterada] = pai
        for inicio in pais:
            visitados = set()
            atual = inicio
            while atual is not None:
                if atual in visitados:
                    raise ValidationException("Uma pasta não pode conter a si mesma ou formar um ciclo", field="id_pasta_pai")
                visitados.add(atual)
                if len(visitados) > PASTAS_PROFUNDIDADE_MAX:
                    raise ValidationException(f"São permitidos até {PASTAS_PROFUNDIDADE_MAX} níveis de pastas", field="id_pasta_pai")
                if atual not in pais:
                    raise ValidationException("A árvore de pastas está inconsistente", field="id_pasta_pai")
                atual = pais[atual]

    def criar_pasta(self, dono_id: int, nome: object, pai: int | None = None) -> PastaCaso:
        if not self._dono_visivel(dono_id):
            raise NotFoundException(resource=self.politica.rotulo, resource_id=dono_id)
        user_id = RequestContext.get_current_user().id
        with transaction():
            pastas = self.arquivo_repository.travar_pastas(self.politica.coluna, dono_id)
            por_id = {p.id: p for p in pastas}
            self._validar_pai(pai, por_id)
            self._validar_arvore(por_id, -1, pai)
            novo = self._validar_nome_pasta(dono_id, nome, pai=pai, pastas=pastas)
            pasta_id = self.arquivo_repository.criar_pasta(
                {self.politica.coluna: dono_id, "nome": novo, "criado_em": agora_utc(),
                 "id_criado_por": user_id, "id_pasta_pai": pai}
            )
            self.politica.registrar(dono_id, user_id, "pasta_criada", f"Pasta criada: {novo}"[:500])
        return self._pasta_do_dono(pasta_id, dono_id)

    def renomear_pasta(self, pasta_id: int, dono_id: int, nome: object) -> PastaCaso:
        self._pasta_do_dono(pasta_id, dono_id)
        with transaction():
            pastas = self.arquivo_repository.travar_pastas(self.politica.coluna, dono_id)
            pasta = next(p for p in pastas if p.id == pasta_id)
            novo = self._validar_nome_pasta(dono_id, nome, ignorar=pasta_id, pai=pasta.id_pasta_pai, pastas=pastas)
            if novo != pasta.nome:
                self.arquivo_repository.renomear_pasta(pasta_id, novo)
                self.politica.registrar(dono_id, RequestContext.get_current_user().id,
                    "pasta_renomeada", f"Pasta renomeada: {pasta.nome} → {novo}"[:500])
        return self._pasta_do_dono(pasta_id, dono_id)

    def mover_pasta(self, pasta_id: int, dono_id: int, pai: int | None) -> PastaCaso:
        self._pasta_do_dono(pasta_id, dono_id)
        with transaction():
            pastas = self.arquivo_repository.travar_pastas(self.politica.coluna, dono_id)
            por_id = {p.id: p for p in pastas}
            self._validar_pai(pai, por_id)
            self._validar_arvore(por_id, pasta_id, pai)
            pasta = por_id[pasta_id]
            self._validar_nome_pasta(dono_id, pasta.nome, ignorar=pasta_id, pai=pai, pastas=pastas)
            self.arquivo_repository.mover_pasta(pasta_id, pai)
            self.politica.registrar(dono_id, RequestContext.get_current_user().id,
                "pasta_movida", f"Pasta movida: {pasta.nome}"[:500])
        return self._pasta_do_dono(pasta_id, dono_id)

    def excluir_pasta(self, pasta_id: int, dono_id: int) -> None:
        """Remove de baixo para cima, somente se toda a subárvore estiver vazia."""
        pasta = self._pasta_do_dono(pasta_id, dono_id)
        with transaction():
            pastas = self.arquivo_repository.travar_pastas(self.politica.coluna, dono_id)
            ordem = [pasta_id]
            visitados = {pasta_id}
            for atual in ordem:
                for p in pastas:
                    if p.id_pasta_pai == atual:
                        if p.id in visitados:
                            raise ValidationException("A árvore de pastas contém um ciclo", field="id_pasta_pai")
                        visitados.add(p.id)
                        ordem.append(p.id)
            quantos = sum(self.arquivo_repository.arquivos_na_pasta(id) for id in ordem)
            if quantos:
                raise ConflictException(
                    f"A pasta tem {quantos} arquivo(s). Mova ou exclua os arquivos antes.",
                    details={"arquivos": quantos})
            for id in reversed(ordem):
                self.arquivo_repository.excluir_pasta(id)
            self.politica.registrar(dono_id, RequestContext.get_current_user().id,
                "pasta_excluida", f"Pasta excluída: {pasta.nome}"[:500])

    @staticmethod
    def _validar_novo_nome(nome: object, anterior: str) -> str:
        if not isinstance(nome, str) or not nome.strip():
            raise ValidationException("Informe o novo nome do arquivo", field="nome")
        novo = " ".join(nome.split())
        if any(c in novo for c in "/\\") or not novo.isprintable():
            raise ValidationException(
                "O nome não pode conter barras nem caracteres de controle", field="nome"
            )
        # A extensão é a do conteúdo; renomear não muda o tipo do arquivo.
        extensao = os.path.splitext(anterior)[1]
        so_extensao = novo.lower() == extensao.lower()
        if extensao and os.path.splitext(novo)[1].lower() != extensao.lower():
            novo += extensao
        if len(novo) > private_file_storage.NAME_MAX or so_extensao:
            raise ValidationException(
                f"O nome deve ter entre 1 e {private_file_storage.NAME_MAX} caracteres",
                field="nome",
            )
        return novo

    def montar_zip(self, dono_id: int, ids: list[int] | None) -> IO[bytes]:
        """Zip dos anexos pedidos (ou de todos), num temporário do volume.

        O temporário não tem nome no disco e some ao ser fechado; quem envia a
        resposta fecha. Indisponíveis e ausentes vão listados no LEIA-ME.txt.
        """
        arquivos = self.listar(dono_id)
        if ids is not None:
            por_id = {a.id: a for a in arquivos}
            faltando = [i for i in ids if i not in por_id]
            if faltando:
                raise NotFoundException(resource="Arquivo", resource_id=faltando[0])
            arquivos = [por_id[i] for i in dict.fromkeys(ids)]
        if not arquivos:
            raise ValidationException("Nenhum arquivo para baixar", field="ids")
        if len(arquivos) > self.zip_max_arquivos:
            raise ValidationException(
                f"Selecione no máximo {self.zip_max_arquivos} arquivos por download", field="ids"
            )

        presentes: list[tuple[str, str]] = []
        ausentes: list[str] = []
        total = 0
        for arquivo in arquivos:
            nome = arquivo.nome or private_file_storage.nome_original(arquivo.link_arquivo)
            caminho = (
                None
                if arquivo.indisponivel_origem or not arquivo.link_arquivo
                else private_file_storage.resolve(self.politica.categoria, arquivo.link_arquivo)
            )
            if caminho is None or not os.path.isfile(caminho):
                ausentes.append(nome)
                continue
            total += os.path.getsize(caminho)
            presentes.append((caminho, nome))
        if total > self.zip_max_bytes:
            raise ValidationException(
                f"Os arquivos somam mais de {self.zip_max_bytes // (1024 * 1024)} MB; "
                "baixe em partes",
                field="ids",
            )

        saida = tempfile.TemporaryFile(dir=private_file_storage.tenant_dir())
        try:
            usados: set[str] = set()
            with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as zf:
                for caminho, nome in presentes:
                    zf.write(caminho, _sem_repetir(nome, usados))
                if ausentes:
                    zf.writestr(
                        _sem_repetir("LEIA-ME.txt", usados),
                        "Arquivos não incluídos (indisponíveis no acervo original "
                        "ou ausentes no servidor):\n"
                        + "".join(f"- {n}\n" for n in ausentes),
                    )
            saida.seek(0)
        except Exception:
            saida.close()
            raise
        return saida

    def delete_arquivo(self, arquivo_id: int, dono_id: int) -> None:
        """
        Delete an arquivo from a caso.

        Args:
            arquivo_id: ID of the arquivo to delete
            dono_id: ID of the caso (for validation)

        Raises:
            NotFoundException: If arquivo is not found or doesn't belong to caso
            DatabaseException: If database deletion fails
        """
        logger.info(f"Deleting arquivo with id: {arquivo_id}")

        arquivo = self.validar_arquivo(arquivo_id, dono_id)
        if not arquivo:
            raise NotFoundException(resource="Arquivo", resource_id=arquivo_id)

        if self.politica.autor_pode_excluir:
            self._exigir_edicao(arquivo, "gerir")
        elif RequestContext.get_current_user().urole not in self.politica.papeis_gerem:
            raise ForbiddenException("Sem permissão para gerir arquivos")

        # O banco manda: o registro sai primeiro, e só depois o anexo deixa o
        # volume. Apagar o arquivo antes deixaria o registro apontando para o
        # nada se a transação não confirmasse.
        try:
            with transaction():
                result = self.arquivo_repository.delete(arquivo_id)
                if not result:
                    logger.warning(f"Failed to delete arquivo with id: {arquivo_id}")
                    raise DatabaseException("Erro ao deletar arquivo do banco de dados")
                nome = arquivo.nome or private_file_storage.nome_original(arquivo.link_arquivo)
                self.politica.registrar(
                    dono_id,
                    RequestContext.get_current_user().id,
                    "arquivo_exclusao",
                    f"Arquivo excluído: {nome}"[:500],
                )
                logger.info(f"Arquivo deleted successfully with id: {arquivo_id}")
        except DatabaseException:
            raise
        except Exception as e:
            logger.error(
                f"Error deleting arquivo from database: {str(e)}", exc_info=True
            )
            raise DatabaseException(
                f"Erro ao deletar arquivo do banco de dados: {str(e)}"
            )

        get_session().commit()
        self._remover_do_volume(
            arquivo.link_arquivo, contexto=f"anexo {arquivo_id} excluído"
        )

    def _remover_do_volume(self, ref: str | None, contexto: str) -> None:
        """Limpeza **pós-commit**: falha aqui vira log de reconciliação.

        O banco já confirmou. Levantar exceção agora simularia um rollback que
        não existe — o registro sumiu de qualquer jeito. O que sobra é um
        órfão no volume, e um órfão é problema de faxina, não de requisição.
        """
        if not ref:
            return
        try:
            private_file_storage.remove(self.politica.categoria, ref)
        except Exception as e:
            logger.error(
                f"Reconciliação pendente: {contexto}, mas {self.politica.categoria}/{ref} "
                f"continua no volume ({e})"
            )
