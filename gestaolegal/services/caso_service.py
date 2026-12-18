import logging

from werkzeug.datastructures import FileStorage

from gestaolegal.services.processo_service import ProcessoService
from gestaolegal.common import PageParams, PaginatedResult
from gestaolegal.database.session import get_session, transaction
from gestaolegal.database.tables import casos
from gestaolegal.exceptions import (
    DatabaseException,
    ForbiddenException,
    NotFoundException,
    ValidationException,
)
from gestaolegal.models.arquivo_caso import ArquivoCaso, PastaCaso
from gestaolegal.models.caso import GRUPOS_SITUACAO, SITUACOES_EM_ANDAMENTO, Caso
from gestaolegal.models.caso_input import CasoCreateInput, CasoUpdateInput
from gestaolegal.models.user import User
from gestaolegal.repositories.anexo_repository import AnexoRepository as ArquivoCasoRepository
from gestaolegal.services.anexo_service import AnexoService, ZIP_MAX_ARQUIVOS, ZIP_MAX_BYTES
from gestaolegal.services.anexo_politicas import POLITICAS_ANEXO, PAPEIS_ANEXAM, PAPEIS_GEREM_ANEXOS
from gestaolegal.repositories.atendido_repository import AtendidoRepository
from gestaolegal.repositories.caso_repository import CasoRepository
from gestaolegal.repositories.processo_repository import ProcessoRepository
from gestaolegal.repositories.repository import (
    ComplexWhereClause,
    SearchParams,
    WhereClause,
    and_clauses,
    busca_descricao,
    or_clauses,
)
from gestaolegal.repositories.user_repository import UserRepository
from gestaolegal.services.historico_service import HistoricoService
from gestaolegal.services.notificacao_service import NotificacaoService
from gestaolegal.utils.request_context import RequestContext
from gestaolegal.utils.tempo import agora_utc
from gestaolegal.services.referencias import exigir_existente, exigir_existentes

logger = logging.getLogger(__name__)

# Quem defere e indefere casos, pela planilha de permissões (issue #203).
PAPEIS_DEFERIMENTO = ("admin", "prof")


def pode_deferir() -> bool:
    return RequestContext.get_current_user().urole in PAPEIS_DEFERIMENTO

# Papéis de responsabilidade no caso (filtro "participante", "Meus Casos", #323).
# O relator (id_usuario_responsavel) fica de fora; "Cadastrados por mim" é outro filtro.
PAPEIS_NO_CASO = (
    "id_estagiario",
    "id_orientador",
    "id_colaborador",
)

# Posições do caso cujo contato quem vê o caso pode consultar (#324).
POSICOES_CONTATO = (
    ("id_usuario_responsavel", "Relator do Caso"),
    ("id_orientador", "Orientador"),
    ("id_estagiario", "Estagiário"),
    ("id_colaborador", "Colaborador"),
)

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
        self.anexos = AnexoService(POLITICAS_ANEXO["caso"],
                                   zip_max_arquivos=ZIP_MAX_ARQUIVOS,
                                   zip_max_bytes=ZIP_MAX_BYTES)
        self.anexos._remover_do_volume = self._remover_do_volume
        self.arquivo_repository = self.anexos.arquivo_repository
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
        grupo: str | None = None,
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

        if grupo:
            clauses.append(
                WhereClause(
                    column="situacao_deferimento",
                    operator="in",
                    value=list(GRUPOS_SITUACAO[grupo]),
                )
            )

        # "em_andamento" é o nome antigo do grupo "em_aberto" (links e painel).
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
            # "Meus casos": orientador, estagiário ou colaborador do caso.
            clauses.append(
                or_clauses(
                    *(
                        WhereClause(column=coluna, operator="==", value=participante)
                        for coluna in PAPEIS_NO_CASO
                    )
                )
            )

        if search:
            search_clauses: list[WhereClause | ComplexWhereClause] = [
                busca_descricao(search)
            ]

            # Também casa casos cujas partes envolvidas (clientes) ou cujo
            # estagiário responsável têm o nome buscado.
            caso_ids = (
                self.repository.find_ids_by_atendido_nome(search)
                + self.repository.find_ids_by_estagiario_nome(search)
                + self.repository.ids_sem_sombra_com(casos, search)
            )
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

    def find_arquivos_by_caso_id(self, caso_id: int):
        return self.anexos.listar(caso_id)

    def _completar(self, arquivos: list[ArquivoCaso]):
        return self.anexos._completar(arquivos)


    def find_arquivo_by_id(self, arquivo_id: int, caso_id: int):
        return self.anexos.find_arquivo_by_id(arquivo_id, caso_id)

    def validate_arquivo_for_caso(self, arquivo_id: int, caso_id: int):
        return self.anexos.validar_arquivo(arquivo_id, caso_id)

    def get_arquivo_for_download(self, arquivo_id: int, caso_id: int):
        return self.anexos.get_arquivo_for_download(arquivo_id, caso_id)

    def upload_arquivo(self, caso_id: int, file: FileStorage, id_pasta: int | None=None):
        return self.anexos.upload_arquivo(caso_id, file, id_pasta)

    def replace_arquivo(self, arquivo_id: int, caso_id: int, file: FileStorage):
        return self.anexos.replace_arquivo(arquivo_id, caso_id, file)

    def rename_arquivo(self, arquivo_id: int, caso_id: int, nome: object):
        return self.anexos.rename_arquivo(arquivo_id, caso_id, nome)

    def mover_arquivo(self, arquivo_id: int, caso_id: int, id_pasta: object):
        return self.anexos.mover_arquivo(arquivo_id, caso_id, id_pasta)

    def pastas(self, caso_id: int):
        return self.anexos.pastas(caso_id)

    def criar_pasta(self, caso_id: int, nome: object):
        return self.anexos.criar_pasta(caso_id, nome)

    def renomear_pasta(self, pasta_id: int, caso_id: int, nome: object):
        return self.anexos.renomear_pasta(pasta_id, caso_id, nome)

    def excluir_pasta(self, pasta_id: int, caso_id: int):
        return self.anexos.excluir_pasta(pasta_id, caso_id)

    def montar_zip(self, caso_id: int, ids: list[int] | None):
        return self.anexos.montar_zip(caso_id, ids)

    def delete_arquivo(self, arquivo_id: int, caso_id: int):
        return self.anexos.delete_arquivo(arquivo_id, caso_id)

    @staticmethod
    def _remover_do_volume(ref: str | None, contexto: str) -> None:
        AnexoService(POLITICAS_ANEXO["caso"])._remover_do_volume(ref, contexto)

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

            processos = self.processo_repository.find_by_caso_id(
                caso.id, unidade_id=RequestContext.get_unidades_visiveis(),
                participante_id=ProcessoService._participante(RequestContext.get_current_user()),
            )
            for processo in processos:
                if processo.id_criado_por:
                    processo.criado_por = User.to_resumo_optional(
                        self.user_repository.find_by_id(processo.id_criado_por)
                    )
            caso.processos = processos

            caso.arquivos = self._completar(self.arquivo_repository.find_by_caso_id(caso.id))
