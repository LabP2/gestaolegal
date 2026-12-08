import logging
import os
import tempfile
import zipfile
from typing import IO, Final

from flask import current_app
from werkzeug.datastructures import FileStorage

from gestaolegal.common import PageParams, PaginatedResult
from gestaolegal.database.session import get_session, transaction
from gestaolegal.exceptions import (
    ConflictException,
    DatabaseException,
    FileOperationException,
    ForbiddenException,
    GestaoLegalException,
    NotFoundException,
    ValidationException,
)
from gestaolegal.models.arquivo_caso import AnexoEventoDoCaso, ArquivoCaso, PastaCaso
from gestaolegal.models.caso import SITUACOES_EM_ANDAMENTO, Caso
from gestaolegal.models.caso_input import CasoCreateInput, CasoUpdateInput
from gestaolegal.models.user import User
from gestaolegal.repositories.arquivo_caso_repository import ArquivoCasoRepository
from gestaolegal.repositories.atendido_repository import AtendidoRepository
from gestaolegal.repositories.caso_repository import CasoRepository
from gestaolegal.repositories.processo_repository import ProcessoRepository
from gestaolegal.repositories.repository import (
    ComplexWhereClause,
    SearchParams,
    WhereClause,
    and_clauses,
    or_clauses,
)
from gestaolegal.repositories.user_repository import UserRepository
from gestaolegal.services import private_file_storage
from gestaolegal.services.historico_service import HistoricoService
from gestaolegal.services.notificacao_service import NotificacaoService
from gestaolegal.utils.request_context import RequestContext
from gestaolegal.services.referencias import exigir_existente, exigir_existentes
from gestaolegal.utils.tempo import agora_utc
from gestaolegal.utils.texto import normalizar_chave

logger = logging.getLogger(__name__)

# Quem defere e indefere casos, pela planilha de permissões (issue #203).
PAPEIS_DEFERIMENTO = ("admin", "prof")


def pode_deferir() -> bool:
    return RequestContext.get_current_user().urole in PAPEIS_DEFERIMENTO

# Colunas em que um usuário participa do caso (filtro "participante").
PAPEIS_NO_CASO = (
    "id_usuario_responsavel",
    "id_estagiario",
    "id_orientador",
    "id_colaborador",
)

# Posições do caso cujo contato quem vê o caso pode consultar (#324).
POSICOES_CONTATO = (
    ("id_usuario_responsavel", "Usuário responsável"),
    ("id_orientador", "Orientador"),
    ("id_estagiario", "Estagiário"),
    ("id_colaborador", "Colaborador"),
)

CASO_CATEGORIA = "casos"

# Quem envia e quem gere (substitui, exclui, renomeia qualquer) anexo do caso (#159).
PAPEIS_ANEXAM: Final = ("admin", "orient", "prof", "estag_direito", "colab_ext")
PAPEIS_GEREM_ANEXOS: Final = ("admin", "orient", "prof")

# Os mesmos tipos do anexo de evento. Cada extensão exige a assinatura do
# conteúdo: um executável renomeado para .pdf não passa.
ASSINATURAS_ANEXO: Final[dict[str, tuple[bytes, ...]]] = {
    ".pdf": (b"%PDF-",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".doc": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",),
    ".docx": (b"PK\x03\x04",),
    ".odt": (b"PK\x03\x04",),
    ".rtf": (b"{\\rtf",),
    ".txt": (),
}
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
    return inicio.startswith(ASSINATURAS_ANEXO[extensao])


MIMETYPE_ODT: Final = b"application/vnd.oasis.opendocument.text"


def _pacote_confere(extensao: str, stream) -> bool:
    """docx e odt são ZIP: um ZIP qualquer renomeado não passa."""
    try:
        with zipfile.ZipFile(stream) as zf:
            nomes = set(zf.namelist())
            if extensao == ".docx":
                return "[Content_Types].xml" in nomes and any(
                    n.startswith("word/") for n in nomes
                )
            return (
                "mimetype" in nomes
                and zf.getinfo("mimetype").file_size <= len(MIMETYPE_ODT) + 2
                and zf.read("mimetype").strip() == MIMETYPE_ODT
            )
    except (zipfile.BadZipFile, KeyError, OSError):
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
    return int(current_app.config["MAX_CONTENT_LENGTH"])


class CasoService:
    repository: CasoRepository
    user_repository: UserRepository
    atendido_repository: AtendidoRepository
    processo_repository: ProcessoRepository
    arquivo_repository: ArquivoCasoRepository

    def __init__(self):
        self.repository = CasoRepository()
        self.user_repository = UserRepository()
        self.atendido_repository = AtendidoRepository()
        self.processo_repository = ProcessoRepository()
        self.arquivo_repository = ArquivoCasoRepository()
        self.historico_service = HistoricoService()
        self.notificacao_service = NotificacaoService()

    def find_by_id(self, id: int) -> Caso | None:
        logger.info(f"Finding caso by id: {id}")
        caso = self.repository.find_by_id(
            id, unidade_id=RequestContext.get_unidades_visiveis()
        )
        if not caso:
            logger.warning(f"Caso not found with id: {id}")
            return None

        self._load_caso_dependencies(caso)
        logger.info(f"Caso found with id: {id}")
        return caso

    def contato_responsavel(self, caso_id: int, usuario_id: int) -> dict:
        """Contato de um responsável, para quem pode ver o caso (#324).

        Só nome, papel, telefones, e-mail e OAB: nada de CPF, RG, endereço ou
        nascimento. Fora do caso (ou da unidade, ou do NPJ) é 404, sem dizer
        se o usuário existe.
        """
        caso = self.repository.find_by_id(
            caso_id, unidade_id=RequestContext.get_unidades_visiveis()
        )
        posicoes = [
            rotulo
            for coluna, rotulo in POSICOES_CONTATO
            if caso and getattr(caso, coluna) == usuario_id
        ]
        usuario = self.user_repository.find_by_id(usuario_id) if posicoes else None
        if not usuario:
            raise NotFoundException(resource="Responsável", resource_id=usuario_id)
        return {
            "id": usuario.id,
            "nome": usuario.nome,
            "urole": usuario.urole,
            "email": usuario.email,
            "telefone": usuario.telefone,
            "celular": usuario.celular,
            "oab": usuario.oab,
            "posicoes": posicoes,
        }

    def search(
        self,
        page_params: PageParams,
        search: str = "",
        show_inactive: bool = False,
        situacao_deferimento: str | None = None,
        responsible_user: int | None = None,
        atendido_id: int | None = None,
        criado_por: int | None = None,
        numero_caso: int | None = None,
        participante: int | None = None,
        estagiario: int | None = None,
    ) -> PaginatedResult[Caso]:
        logger.info(
            f"Searching casos with search: '{search}', situacao_deferimento: {situacao_deferimento}, responsible_user: {responsible_user}, show_inactive: {show_inactive}, atendido_id: {atendido_id}, page: {page_params['page']}, per_page: {page_params['per_page']}"
        )
        clauses: list[WhereClause | ComplexWhereClause] = [
            WhereClause(
                column="unidade_id",
                operator="in",
                value=RequestContext.get_unidades_visiveis(),
            )
        ]

        if not show_inactive:
            clauses.append(WhereClause(column="status", operator="==", value=True))

        if numero_caso is not None:
            clauses.append(WhereClause(column="id", operator="==", value=numero_caso))

        if atendido_id is not None:
            # Restringe aos casos vinculados a este atendido/assistido.
            # [-1] garante resultado vazio quando não há vínculos (em vez de todos).
            caso_ids = self.repository.find_caso_ids_by_atendido_id(atendido_id) or [-1]
            clauses.append(WhereClause(column="id", operator="in", value=caso_ids))

        if situacao_deferimento == "em_andamento":
            clauses.append(
                WhereClause(
                    column="situacao_deferimento",
                    operator="in",
                    value=list(SITUACOES_EM_ANDAMENTO),
                )
            )
        elif situacao_deferimento and situacao_deferimento != "todos":
            clauses.append(
                WhereClause(
                    column="situacao_deferimento",
                    operator="==",
                    value=situacao_deferimento,
                )
            )

        if responsible_user is not None:
            clauses.append(
                WhereClause(
                    column="id_usuario_responsavel",
                    operator="==",
                    value=responsible_user,
                )
            )

        if criado_por is not None:
            clauses.append(
                WhereClause(column="id_criado_por", operator="==", value=criado_por)
            )

        if estagiario is not None:
            clauses.append(
                WhereClause(column="id_estagiario", operator="==", value=estagiario)
            )

        if participante is not None:
            # "Meus casos": o usuário em qualquer papel do caso, não só como
            # responsável (que no cadastro é sempre quem cadastrou).
            clauses.append(
                or_clauses(
                    *(
                        WhereClause(column=coluna, operator="==", value=participante)
                        for coluna in PAPEIS_NO_CASO
                    )
                )
            )

        if search:
            search_clauses: list[WhereClause] = [
                WhereClause(column="descricao", operator="ilike", value=f"%{search}%")
            ]

            # Também casa casos cujas partes envolvidas (clientes) ou cujo
            # estagiário responsável têm o nome buscado.
            caso_ids = self.repository.find_ids_by_atendido_nome(
                search
            ) + self.repository.find_ids_by_estagiario_nome(search)
            if caso_ids:
                search_clauses.append(
                    WhereClause(column="id", operator="in", value=caso_ids)
                )

            clauses.append(or_clauses(*search_clauses))

        where = None
        if len(clauses) > 1:
            where = and_clauses(*clauses)
        elif len(clauses) == 1:
            where = clauses[0]

        params = SearchParams(
            page_params=page_params,
            where=where,
        )

        logger.info(f"Performing search with processed params: {params}")

        result = self.repository.search(params=params)

        for caso in result.items:
            self._load_caso_dependencies(caso)

        logger.info(
            f"Returning {len(result.items)} casos of total {result.total} found"
        )
        return result

    @staticmethod
    def _conferir_referencias(caso_input: CasoCreateInput | CasoUpdateInput) -> None:
        for campo in ("id_usuario_responsavel", "id_orientador", "id_estagiario", "id_colaborador"):
            exigir_existente("usuarios", getattr(caso_input, campo), campo)
        if caso_input.ids_clientes:
            exigir_existentes("atendidos", caso_input.ids_clientes, "ids_clientes")

    def create(self, caso_input: CasoCreateInput, criado_por_id: int) -> Caso:
        logger.info(
            f"Creating caso with area_direito: {caso_input.area_direito}, created by: {criado_por_id}, clients count: {len(caso_input.ids_clientes) if caso_input.ids_clientes else 0}"
        )

        self._conferir_referencias(caso_input)

        with transaction():
            caso_data = caso_input.model_dump(exclude={"ids_clientes"})
            if not pode_deferir():
                caso_data["situacao_deferimento"] = "aguardando_deferimento"
                caso_data["justif_indeferimento"] = None

            caso_data["data_criacao"] = agora_utc()
            caso_data["data_modificacao"] = agora_utc()
            caso_data["id_criado_por"] = criado_por_id
            caso_data["id_modificado_por"] = criado_por_id
            caso_data["numero_ultimo_processo"] = None
            caso_data["status"] = True
            caso_data["unidade_id"] = RequestContext.get_unidade_ativa()

            caso_id = self.repository.create(caso_data)

            if caso_input.ids_clientes:
                self.repository.link_atendidos(caso_id, caso_input.ids_clientes)
                logger.info(
                    f"Linked {len(caso_input.ids_clientes)} atendidos to caso: {caso_id}"
                )

            self.historico_service.registrar(
                caso_id, criado_por_id, "criacao", "Caso criado"
            )

            created_caso = self.find_by_id(caso_id)
            if not created_caso:
                logger.error("Failed to create caso")
                raise DatabaseException("Falha ao criar caso")

            self.notificacao_service.caso_cadastrado(created_caso, criado_por_id)

            logger.info(f"Caso created successfully with id: {caso_id}")
            return created_caso

    def update(
        self,
        caso_id: int,
        caso_input: CasoUpdateInput,
        modificado_por_id: int,
    ) -> Caso | None:
        logger.info(
            f"Updating caso with id: {caso_id}, modified by: {modificado_por_id}"
        )
        existing = self.repository.find_by_id(
            caso_id, unidade_id=RequestContext.get_unidade_ativa()
        )
        if not existing:
            logger.error(f"Update failed: caso not found with id: {caso_id}")
            raise NotFoundException(resource="Caso", resource_id=caso_id)

        self._conferir_referencias(caso_input)

        with transaction():
            caso_data = caso_input.model_dump(
                exclude_none=True, exclude={"ids_clientes"}
            )
            if not pode_deferir():
                # O formulário reenvia a situação inteira; para os demais papéis ela é ignorada.
                caso_data.pop("situacao_deferimento", None)
                caso_data.pop("justif_indeferimento", None)

            caso_data["data_modificacao"] = agora_utc()
            caso_data["id_modificado_por"] = modificado_por_id

            self.repository.update(caso_id, caso_data)

            if caso_input.ids_clientes is not None:
                self.repository.link_atendidos(caso_id, caso_input.ids_clientes)
                logger.info(
                    f"Updated caso {caso_id} with {len(caso_input.ids_clientes)} linked atendidos"
                )

            self.historico_service.registrar(
                caso_id, modificado_por_id, "edicao", "Caso editado"
            )

            atualizado = self.find_by_id(caso_id)
            if atualizado:
                self.notificacao_service.caso_editado(
                    existing, atualizado, modificado_por_id
                )

            logger.info(f"Caso updated successfully with id: {caso_id}")
            return atualizado

    def soft_delete(self, caso_id: int) -> bool:
        logger.info(f"Soft deleting caso with id: {caso_id}")
        existing = self.repository.find_by_id(
            caso_id, unidade_id=RequestContext.get_unidade_ativa()
        )
        if not existing:
            logger.warning(f"Soft delete failed: caso not found with id: {caso_id}")
            return False
        result = self.repository.delete(caso_id)
        if result:
            logger.info(f"Caso soft deleted successfully with id: {caso_id}")
        else:
            logger.warning(f"Soft delete failed for caso with id: {caso_id}")
        return result

    def indeferir_lote(
        self, caso_ids: list[int], justificativa: str, modificado_por_id: int
    ) -> int:
        """Indefere vários casos de uma vez; tudo ou nada."""
        unidade_id = RequestContext.get_unidade_ativa()
        caso_data = {
            "situacao_deferimento": "indeferido",
            "justif_indeferimento": justificativa,
            "data_modificacao": agora_utc(),
            "id_modificado_por": modificado_por_id,
        }
        with transaction():
            for caso_id in caso_ids:
                # Um id fora da unidade ativa desfaz o lote inteiro.
                if not self.repository.find_by_id(caso_id, unidade_id=unidade_id):
                    raise NotFoundException(resource="Caso", resource_id=caso_id)
                self.repository.update(caso_id, caso_data)
                self.historico_service.registrar(
                    caso_id,
                    modificado_por_id,
                    "indeferimento",
                    f"Caso indeferido: {justificativa}",
                )
        logger.info(f"{len(caso_ids)} casos indeferidos em lote por {modificado_por_id}")
        return len(caso_ids)

    def find_arquivos_by_caso_id(self, caso_id: int) -> list[ArquivoCaso]:
        logger.info(f"Finding arquivos for caso id: {caso_id}")
        if not self._caso_da_unidade_ativa(caso_id):
            raise NotFoundException(resource="Caso", resource_id=caso_id)
        arquivos = self._completar(self.arquivo_repository.find_by_caso_id(caso_id))
        logger.info(f"Found {len(arquivos)} arquivos for caso id: {caso_id}")
        return arquivos

    def _completar(self, arquivos: list[ArquivoCaso]) -> list[ArquivoCaso]:
        """Nome de exibição (com fallback na referência) e autor resumido."""
        autores: dict[int, dict | None] = {}
        for arquivo in arquivos:
            arquivo.nome = arquivo.nome or private_file_storage.nome_original(
                arquivo.link_arquivo
            )
            uid = arquivo.id_criado_por
            if uid is None:
                continue
            if uid not in autores:
                user = self.user_repository.find_by_id(uid)
                autores[uid] = {"id": uid, "nome": user.nome} if user else None
            arquivo.criado_por = autores[uid]
        return arquivos

    def anexos_de_eventos(self, caso_id: int) -> list[AnexoEventoDoCaso]:
        """Anexos dos eventos do caso, para a pasta virtual "Eventos" (somente leitura)."""
        if not self._caso_da_unidade_ativa(caso_id):
            raise NotFoundException(resource="Caso", resource_id=caso_id)
        return [
            AnexoEventoDoCaso(
                id=row["id"],
                id_evento=row["id_evento"],
                nome=private_file_storage.nome_original(row["link_arquivo"]),
                indisponivel_origem=row["indisponivel_origem"],
                evento_tipo=row["evento_tipo"],
                evento_descricao=row["evento_descricao"],
                data_evento=row["data_evento"],
            )
            for row in self.arquivo_repository.anexos_de_eventos(caso_id)
        ]

    def find_arquivo_by_id(self, arquivo_id: int, caso_id: int) -> ArquivoCaso | None:
        """Anexo pelo id, **sempre** dentro de um caso da unidade ativa.

        O `caso_id` não é opcional de propósito: sem ele, qualquer id de anexo
        de qualquer unidade voltaria.
        """
        return self.validate_arquivo_for_caso(arquivo_id, caso_id)

    def validate_arquivo_for_caso(
        self, arquivo_id: int, caso_id: int
    ) -> ArquivoCaso | None:
        logger.info(f"Validating arquivo {arquivo_id} for caso {caso_id}")
        if not self._caso_da_unidade_ativa(caso_id):
            logger.warning(f"Caso {caso_id} is not in the active unidade")
            return None

        arquivo = self.arquivo_repository.find_by_id(arquivo_id)

        if not arquivo:
            logger.warning(f"Arquivo not found with id: {arquivo_id}")
            return None

        if arquivo.id_caso != caso_id:
            logger.warning(f"Arquivo {arquivo_id} does not belong to caso {caso_id}")
            return None

        return arquivo

    def get_arquivo_for_download(
        self, arquivo_id: int, caso_id: int
    ) -> tuple[str, str]:
        """
        Get the file path for downloading an arquivo.

        Args:
            arquivo_id: ID of the arquivo
            caso_id: ID of the caso (for validation)

        Returns:
            Tupla (caminho absoluto no volume privado, nome a oferecer ao
            usuário). O caminho nunca sai daqui para o banco nem para a
            resposta da API.

        Raises:
            NotFoundException: If arquivo is not found or doesn't belong to caso
            FileOperationException: If file doesn't exist in filesystem
        """
        logger.info(f"Getting arquivo {arquivo_id} for download from caso {caso_id}")

        arquivo = self.validate_arquivo_for_caso(arquivo_id, caso_id)
        if not arquivo:
            raise NotFoundException(resource="Arquivo", resource_id=arquivo_id)

        if arquivo.indisponivel_origem:
            raise FileOperationException("Arquivo indisponível no acervo original", operation="download")

        if not arquivo.link_arquivo:
            logger.warning(f"Arquivo {arquivo_id} has no file path")
            raise FileOperationException(
                "Arquivo não possui link no sistema", operation="download"
            )

        if not private_file_storage.exists(CASO_CATEGORIA, arquivo.link_arquivo):
            logger.error(f"Anexo ausente no volume privado: {arquivo.link_arquivo}")
            raise FileOperationException(
                "Arquivo não encontrado no servidor", operation="download"
            )

        logger.info(f"Arquivo {arquivo_id} ready for download: {arquivo.link_arquivo}")
        return (
            private_file_storage.resolve(CASO_CATEGORIA, arquivo.link_arquivo),
            arquivo.nome or private_file_storage.nome_original(arquivo.link_arquivo),
        )

    def upload_arquivo(
        self, caso_id: int, file: FileStorage, id_pasta: int | None = None
    ) -> ArquivoCaso:
        """
        Upload a file for a caso.

        Args:
            caso_id: ID of the caso
            file: File to upload

        Returns:
            Created ArquivoCaso instance

        Raises:
            NotFoundException: If caso is not found
            ValidationException: If file is invalid
            FileOperationException: If file upload fails
        """
        logger.info(f"Uploading arquivo for caso id: {caso_id}")

        caso = self.repository.find_by_id(
            caso_id, unidade_id=RequestContext.get_unidade_ativa()
        )
        if not caso:
            logger.error(f"Caso not found with id: {caso_id}")
            raise NotFoundException(resource="Caso", resource_id=caso_id)

        if id_pasta is not None:
            self._pasta_do_caso(id_pasta, caso_id)
        tamanho = self._validar_anexo(file)
        nome = self._nome_livre(
            caso_id, id_pasta, private_file_storage.nome_exibicao(file.filename)
        )
        user_id = RequestContext.get_current_user().id

        ref = None
        try:
            ref = private_file_storage.save(CASO_CATEGORIA, file)

            with transaction():
                arquivo_id = self.arquivo_repository.create(
                    {
                        "id_caso": caso_id,
                        "link_arquivo": ref,
                        "nome": nome,
                        "tamanho": tamanho,
                        "criado_em": agora_utc(),
                        "id_criado_por": user_id,
                        "id_pasta": id_pasta,
                    }
                )
                self.historico_service.registrar(
                    caso_id, user_id, "arquivo_envio", f"Arquivo enviado: {nome}"[:500]
                )
                arquivo = self.arquivo_repository.find_by_id(arquivo_id)
                if not arquivo:
                    raise DatabaseException("Falha ao criar arquivo no banco de dados")
        except Exception as e:
            # A transação não confirmou: o arquivo recém-gravado não é
            # referenciado por ninguém e não pode ficar no volume.
            if ref:
                private_file_storage.remove(CASO_CATEGORIA, ref)
            if isinstance(e, GestaoLegalException):
                raise
            logger.error(
                f"Error uploading arquivo for caso {caso_id}: {str(e)}", exc_info=True
            )
            raise FileOperationException(
                f"Erro ao fazer upload do arquivo: {str(e)}", operation="upload"
            )

        logger.info(f"Arquivo created successfully with id: {arquivo_id}")
        return self._completar([arquivo])[0]

    @staticmethod
    def _validar_anexo(file: FileStorage) -> int:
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
            logger.warning(f"Rejected oversized upload ({size} bytes): {file.filename}")
            raise ValidationException(
                f"O arquivo excede o tamanho máximo de {limite // (1024 * 1024)} MB",
                field="arquivo",
            )
        if not _conteudo_confere(extensao, inicio) or (
            extensao in (".docx", ".odt") and not _pacote_confere(extensao, file.stream)
        ):
            logger.warning(f"Rejected caso upload with mismatched content: {file.filename}")
            raise ValidationException(
                f"O conteúdo do arquivo não corresponde a um {extensao}",
                field="arquivo",
            )
        return size

    def replace_arquivo(
        self, arquivo_id: int, caso_id: int, file: FileStorage
    ) -> ArquivoCaso:
        """Substitui o PDF de um anexo existente, mantendo o mesmo registro.

        Equivale ao "editar arquivo do caso" da v2. O arquivo antigo só é
        apagado do disco depois que o novo foi gravado e o banco atualizado.
        """
        logger.info(f"Replacing arquivo {arquivo_id} of caso {caso_id}")

        arquivo = self.validate_arquivo_for_caso(arquivo_id, caso_id)
        if not arquivo:
            raise NotFoundException(resource="Arquivo", resource_id=arquivo_id)

        tamanho = self._validar_anexo(file)
        nome = self._nome_livre(
            caso_id,
            arquivo.id_pasta,
            private_file_storage.nome_exibicao(file.filename),
            ignorar=arquivo_id,
        )
        anterior = arquivo.nome or private_file_storage.nome_original(arquivo.link_arquivo)

        nova_ref = None
        try:
            nova_ref = private_file_storage.save(CASO_CATEGORIA, file)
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
                self.historico_service.registrar(
                    caso_id,
                    RequestContext.get_current_user().id,
                    "arquivo_substituicao",
                    f"Arquivo substituído: {anterior} → {nome}"[:500],
                )
        except Exception as e:
            # Nada confirmado: some com o novo e o anexo anterior segue de pé.
            if nova_ref:
                private_file_storage.remove(CASO_CATEGORIA, nova_ref)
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

    def rename_arquivo(self, arquivo_id: int, caso_id: int, nome: object) -> ArquivoCaso:
        """Troca só o nome de exibição; o arquivo no volume fica intacto.

        Renomeiam os gerentes de anexos e quem enviou o arquivo, se o papel
        ainda anexa: colab_proj é só leitura e isso prevalece sobre a autoria.
        Anexo sem autor (anterior aos metadados) só pelos gerentes.
        """
        arquivo = self.validate_arquivo_for_caso(arquivo_id, caso_id)
        if not arquivo:
            raise NotFoundException(resource="Arquivo", resource_id=arquivo_id)

        user = self._exigir_edicao(arquivo, "renomear")

        anterior = arquivo.nome or private_file_storage.nome_original(arquivo.link_arquivo)
        novo = self._nome_livre(
            caso_id, arquivo.id_pasta, self._validar_novo_nome(nome, anterior), ignorar=arquivo_id
        )
        if novo != anterior:
            with transaction():
                self.arquivo_repository.update(arquivo_id, {"nome": novo})
                self.historico_service.registrar(
                    caso_id,
                    user.id,
                    "arquivo_renomeado",
                    f"Arquivo renomeado: {anterior} → {novo}"[:500],
                )

        atualizado = self.arquivo_repository.find_by_id(arquivo_id)
        if not atualizado:
            raise DatabaseException("Falha ao atualizar arquivo no banco de dados")
        return self._completar([atualizado])[0]

    def _nome_livre(
        self, caso_id: int, id_pasta: int | None, nome: str, ignorar: int | None = None
    ) -> str:
        """Nome que não repete outro arquivo da mesma pasta (sem distinguir caixa)."""
        usados = {
            (a.nome or private_file_storage.nome_original(a.link_arquivo)).casefold()
            for a in self.arquivo_repository.find_by_caso_id(caso_id)
            if a.id != ignorar and a.id_pasta == id_pasta
        }
        return _sem_repetir(nome, usados)

    @staticmethod
    def _exigir_edicao(arquivo: ArquivoCaso, acao: str):
        user = RequestContext.get_current_user()
        autor = arquivo.id_criado_por is not None and arquivo.id_criado_por == user.id
        if user.urole not in PAPEIS_GEREM_ANEXOS and not (
            autor and user.urole in PAPEIS_ANEXAM
        ):
            raise ForbiddenException(f"Sem permissão para {acao} este arquivo")
        return user

    def mover_arquivo(
        self, arquivo_id: int, caso_id: int, id_pasta: object
    ) -> ArquivoCaso:
        """Põe o arquivo numa pasta do caso, ou na raiz com `id_pasta` nulo.

        Mesma permissão de renomear: gerentes e o autor, se o papel anexa.
        """
        arquivo = self.validate_arquivo_for_caso(arquivo_id, caso_id)
        if not arquivo:
            raise NotFoundException(resource="Arquivo", resource_id=arquivo_id)
        user = self._exigir_edicao(arquivo, "mover")
        if id_pasta is not None and (isinstance(id_pasta, bool) or not isinstance(id_pasta, int)):
            raise ValidationException("Pasta inválida", field="id_pasta")
        destino = self._pasta_do_caso(id_pasta, caso_id) if id_pasta is not None else None
        if arquivo.id_pasta != id_pasta:
            nome = arquivo.nome or private_file_storage.nome_original(arquivo.link_arquivo)
            # No destino pode já haver um arquivo com o mesmo nome: ganha "(2)".
            livre = self._nome_livre(caso_id, id_pasta, nome, ignorar=arquivo_id)
            dados: dict = {"id_pasta": id_pasta}
            if livre != nome:
                dados["nome"] = livre
            onde = destino.nome if destino else "raiz do caso"
            with transaction():
                self.arquivo_repository.update(arquivo_id, dados)
                self.historico_service.registrar(
                    caso_id,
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

    # --- Pastas (um nível só) ---------------------------------------------

    def pastas(self, caso_id: int) -> list[PastaCaso]:
        if not self._caso_da_unidade_ativa(caso_id):
            raise NotFoundException(resource="Caso", resource_id=caso_id)
        return self.arquivo_repository.pastas_do_caso(caso_id)

    def _pasta_do_caso(self, pasta_id: int, caso_id: int) -> PastaCaso:
        pasta = (
            self.arquivo_repository.pasta(pasta_id)
            if self._caso_da_unidade_ativa(caso_id)
            else None
        )
        if not pasta or pasta.id_caso != caso_id:
            raise NotFoundException(resource="Pasta", resource_id=pasta_id)
        return pasta

    def _validar_nome_pasta(
        self, caso_id: int, nome: object, ignorar: int | None = None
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
        # "Eventos" é a pasta virtual dos anexos de eventos.
        if chave == normalizar_chave(PASTA_EVENTOS):
            raise ValidationException(f'O nome "{PASTA_EVENTOS}" é reservado', field="nome")
        if any(
            p.id != ignorar and normalizar_chave(p.nome) == chave
            for p in self.arquivo_repository.pastas_do_caso(caso_id)
        ):
            raise ConflictException("Já existe uma pasta com esse nome neste caso")
        return novo

    def criar_pasta(self, caso_id: int, nome: object) -> PastaCaso:
        if not self._caso_da_unidade_ativa(caso_id):
            raise NotFoundException(resource="Caso", resource_id=caso_id)
        novo = self._validar_nome_pasta(caso_id, nome)
        user_id = RequestContext.get_current_user().id
        with transaction():
            pasta_id = self.arquivo_repository.criar_pasta(
                {"id_caso": caso_id, "nome": novo, "criado_em": agora_utc(),
                 "id_criado_por": user_id}
            )
            self.historico_service.registrar(
                caso_id, user_id, "pasta_criada", f"Pasta criada: {novo}"[:500]
            )
        return self._pasta_do_caso(pasta_id, caso_id)

    def renomear_pasta(self, pasta_id: int, caso_id: int, nome: object) -> PastaCaso:
        pasta = self._pasta_do_caso(pasta_id, caso_id)
        novo = self._validar_nome_pasta(caso_id, nome, ignorar=pasta_id)
        if novo != pasta.nome:
            with transaction():
                self.arquivo_repository.renomear_pasta(pasta_id, novo)
                self.historico_service.registrar(
                    caso_id,
                    RequestContext.get_current_user().id,
                    "pasta_renomeada",
                    f"Pasta renomeada: {pasta.nome} → {novo}"[:500],
                )
        return self._pasta_do_caso(pasta_id, caso_id)

    def excluir_pasta(self, pasta_id: int, caso_id: int) -> None:
        """Só pasta vazia: com arquivo dentro, recusa (o banco também recusa)."""
        pasta = self._pasta_do_caso(pasta_id, caso_id)
        with transaction():
            if quantos := self.arquivo_repository.arquivos_na_pasta(pasta_id):
                raise ConflictException(
                    f"A pasta tem {quantos} arquivo(s). Mova ou exclua os arquivos antes.",
                    details={"arquivos": quantos},
                )
            self.arquivo_repository.excluir_pasta(pasta_id)
            self.historico_service.registrar(
                caso_id,
                RequestContext.get_current_user().id,
                "pasta_excluida",
                f"Pasta excluída: {pasta.nome}"[:500],
            )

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

    def montar_zip(self, caso_id: int, ids: list[int] | None) -> IO[bytes]:
        """Zip dos anexos pedidos (ou de todos), num temporário do volume.

        O temporário não tem nome no disco e some ao ser fechado; quem envia a
        resposta fecha. Indisponíveis e ausentes vão listados no LEIA-ME.txt.
        """
        arquivos = self.find_arquivos_by_caso_id(caso_id)
        if ids is not None:
            por_id = {a.id: a for a in arquivos}
            faltando = [i for i in ids if i not in por_id]
            if faltando:
                raise NotFoundException(resource="Arquivo", resource_id=faltando[0])
            arquivos = [por_id[i] for i in dict.fromkeys(ids)]
        if not arquivos:
            raise ValidationException("Nenhum arquivo para baixar", field="ids")
        if len(arquivos) > ZIP_MAX_ARQUIVOS:
            raise ValidationException(
                f"Selecione no máximo {ZIP_MAX_ARQUIVOS} arquivos por download", field="ids"
            )

        presentes: list[tuple[str, str]] = []
        ausentes: list[str] = []
        total = 0
        for arquivo in arquivos:
            nome = arquivo.nome or private_file_storage.nome_original(arquivo.link_arquivo)
            caminho = (
                None
                if arquivo.indisponivel_origem or not arquivo.link_arquivo
                else private_file_storage.resolve(CASO_CATEGORIA, arquivo.link_arquivo)
            )
            if caminho is None or not os.path.isfile(caminho):
                ausentes.append(nome)
                continue
            total += os.path.getsize(caminho)
            presentes.append((caminho, nome))
        if total > ZIP_MAX_BYTES:
            raise ValidationException(
                f"Os arquivos somam mais de {ZIP_MAX_BYTES // (1024 * 1024)} MB; "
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

    def delete_arquivo(self, arquivo_id: int, caso_id: int) -> None:
        """
        Delete an arquivo from a caso.

        Args:
            arquivo_id: ID of the arquivo to delete
            caso_id: ID of the caso (for validation)

        Raises:
            NotFoundException: If arquivo is not found or doesn't belong to caso
            DatabaseException: If database deletion fails
        """
        logger.info(f"Deleting arquivo with id: {arquivo_id}")

        arquivo = self.validate_arquivo_for_caso(arquivo_id, caso_id)
        if not arquivo:
            raise NotFoundException(resource="Arquivo", resource_id=arquivo_id)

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
                self.historico_service.registrar(
                    caso_id,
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

    @staticmethod
    def _remover_do_volume(ref: str | None, contexto: str) -> None:
        """Limpeza **pós-commit**: falha aqui vira log de reconciliação.

        O banco já confirmou. Levantar exceção agora simularia um rollback que
        não existe — o registro sumiu de qualquer jeito. O que sobra é um
        órfão no volume, e um órfão é problema de faxina, não de requisição.
        """
        if not ref:
            return
        try:
            private_file_storage.remove(CASO_CATEGORIA, ref)
        except Exception as e:
            logger.error(
                f"Reconciliação pendente: {contexto}, mas {CASO_CATEGORIA}/{ref} "
                f"continua no volume ({e})"
            )

    def _caso_da_unidade_ativa(self, caso_id: int) -> bool:
        """Anexos e derivados do caso só existem se o caso for da unidade ativa."""
        return (
            self.repository.find_by_id(
                caso_id, unidade_id=RequestContext.get_unidades_visiveis()
            )
            is not None
        )

    def _load_caso_dependencies(self, caso: Caso) -> None:
        caso.usuario_responsavel = User.to_resumo_optional(
            self.user_repository.find_by_id(caso.id_usuario_responsavel)
        )

        if caso.id_criado_por:
            caso.criado_por = User.to_resumo_optional(
                self.user_repository.find_by_id(caso.id_criado_por)
            )

        if caso.id_orientador:
            caso.orientador = User.to_resumo_optional(
                self.user_repository.find_by_id(caso.id_orientador)
            )

        if caso.id_estagiario:
            caso.estagiario = User.to_resumo_optional(
                self.user_repository.find_by_id(caso.id_estagiario)
            )

        if caso.id_colaborador:
            caso.colaborador = User.to_resumo_optional(
                self.user_repository.find_by_id(caso.id_colaborador)
            )

        if caso.id_modificado_por:
            caso.modificado_por = User.to_resumo_optional(
                self.user_repository.find_by_id(caso.id_modificado_por)
            )

        if caso.id:
            atendido_ids = self.repository.get_atendido_ids_by_caso_id(caso.id)
            caso.clientes = self.atendido_repository.get_by_ids(atendido_ids)

            processos = self.processo_repository.find_by_caso_id(caso.id)
            for processo in processos:
                if processo.id_criado_por:
                    processo.criado_por = User.to_resumo_optional(
                        self.user_repository.find_by_id(processo.id_criado_por)
                    )
            caso.processos = processos

            caso.arquivos = self._completar(self.arquivo_repository.find_by_caso_id(caso.id))
