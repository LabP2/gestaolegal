import logging
from dataclasses import asdict
from datetime import date
from typing import Any

from gestaolegal.common import PageParams, PaginatedResult
from gestaolegal.exceptions import (
    DatabaseException,
    ForbiddenException,
    NotFoundException,
    ValidationException,
)
from gestaolegal.models.processo import ParteProcesso, Processo, ProcessoListItem
from gestaolegal.models.processo_input import (
    ParteInput,
    ProcessoCreateInput,
    ProcessoSemCasoInput,
    ProcessoUpdateInput,
)
from gestaolegal.models.user import User, UserInfo
from gestaolegal.repositories.atendido_repository import AtendidoRepository
from gestaolegal.repositories.parte_repository import PartesRepository
from gestaolegal.repositories.caso_repository import CasoRepository
from gestaolegal.repositories.etiqueta_repository import EtiquetaRepository
from gestaolegal.repositories.processo_repository import ProcessoRepository
from gestaolegal.repositories.repository import (
    ComplexWhereClause,
    SearchParams,
    WhereClause,
)
from gestaolegal.repositories.user_repository import UserRepository
from gestaolegal.utils.cnj import normalizar_cnj
from gestaolegal.utils.cpf import so_digitos
from gestaolegal.utils.request_context import RequestContext
from gestaolegal.services.parte_service import (
    PAPEIS_PARTICIPANTE,
    PAPEIS_SEM_CASO,
    ParteService,
)
from gestaolegal.services.referencias import exigir_existente
from gestaolegal.utils.texto import normalizar_chave

logger = logging.getLogger(__name__)

# Processos sem caso (docs/plano-processos-avulsos.md, §2). Mesma régua da
# lista do DJEN (`PAPEIS_UNIDADE` em djen_service.py; o teste confere que as
# duas não divergem): veem toda a unidade e cadastram processo sem caso.
# `PAPEIS_PARTICIPANTE`: só os processos dos casos de que participam; nunca os
# sem caso. As duas réguas moram em parte_service.py e valem lá também.

# `posicao_assistido` em produção: "autor", "Autor", "reu", "Réu"...
POLO_DA_POSICAO = {"autor": "ativo", "reu": "passivo", "interessado": "outro", "terceiro": "outro"}
# Exclusão lógica de processo de caso: só admin, como na rota do caso.
PAPEIS_EXCLUIR_DE_CASO = ("admin",)
STATUS_LISTA = {"ativo": True, "inativo": False, "todos": None}
COM_CASO_LISTA = {"sim": True, "nao": False, "todos": None}


class ProcessoService:
    repository: ProcessoRepository
    user_repository: UserRepository
    caso_repository: CasoRepository

    def __init__(self):
        self.repository = ProcessoRepository()
        self.user_repository = UserRepository()
        self.caso_repository = CasoRepository()

    def _caso_da_unidade_ativa(self, caso_id: int) -> bool:
        """O processo segue a unidade do caso, não a do header.

        Caso de outra unidade se comporta como caso inexistente: dizer que ele
        existe mas não é seu já vazaria a existência do caso.
        """
        return (
            self.caso_repository.find_by_id(
                caso_id, unidade_id=RequestContext.get_unidades_visiveis()
            )
            is not None
        )

    def find_by_id(self, processo_id: int) -> Processo | None:
        logger.info(f"Finding processo by id: {processo_id}")
        processo = self.repository.find_by_id(processo_id)
        if not processo:
            logger.warning(f"Processo not found with id: {processo_id}")
            return None

        if processo.id_criado_por:
            processo.criado_por = User.to_resumo_optional(
                self.user_repository.find_by_id(processo.id_criado_por)
            )

        logger.info(f"Processo found with id: {processo_id}")
        return processo

    def search_by_caso(
        self,
        page_params: PageParams,
        caso_id: int,
        search: str = "",
        show_inactive: bool = False,
    ) -> PaginatedResult[Processo]:
        logger.info(
            f"Searching processos for caso {caso_id} with search: '{search}', show_inactive: {show_inactive}"
        )
        if not self._caso_da_unidade_ativa(caso_id):
            logger.warning(f"Caso {caso_id} is not in the active unidade")
            raise NotFoundException(resource="Caso", resource_id=caso_id)

        participante = self._participante(RequestContext.get_current_user())
        if participante is not None and not self.repository.participa_do_caso(caso_id, participante):
            return PaginatedResult(items=[], total=0, page=page_params["page"],
                                   per_page=page_params["per_page"])
        unidades = RequestContext.get_unidades_visiveis()
        unidades = unidades if isinstance(unidades, list) else [unidades]
        clauses: list[WhereClause] = [
            WhereClause(column="id_caso", operator="==", value=caso_id),
            WhereClause(column="unidade_id", operator="in", value=unidades),
        ]

        if not show_inactive:
            clauses.append(WhereClause(column="status", operator="==", value=True))

        if search:
            clauses.append(
                WhereClause(
                    column="identificacao", operator="ilike", value=f"%{search}%"
                )
            )

        where = (
            ComplexWhereClause(clauses=clauses, operator="and")
            if len(clauses) > 1
            else clauses[0]
        )

        params = SearchParams(page_params=page_params, where=where)
        result = self.repository.search(params=params)

        for processo in result.items:
            if processo.id_criado_por:
                processo.criado_por = User.to_resumo_optional(
                    self.user_repository.find_by_id(processo.id_criado_por)
                )

        logger.info(
            f"Returning {len(result.items)} processos of total {result.total} found for caso {caso_id}"
        )
        return result

    def validate_processo_for_caso(
        self, processo_id: int, caso_id: int
    ) -> Processo | None:
        logger.info(f"Validating processo {processo_id} for caso {caso_id}")
        if not self._caso_da_unidade_ativa(caso_id):
            logger.warning(f"Caso {caso_id} is not in the active unidade")
            return None

        processo = self.repository.find_by_id(processo_id)

        if not processo:
            logger.warning(f"Processo not found with id: {processo_id}")
            return None

        if processo.id_caso != caso_id:
            logger.warning(f"Processo {processo_id} does not belong to caso {caso_id}")
            return None

        if processo.id_criado_por:
            processo.criado_por = User.to_resumo_optional(
                self.user_repository.find_by_id(processo.id_criado_por)
            )

        return processo

    def create(
        self,
        caso_id: int,
        processo_input: ProcessoCreateInput,
        criado_por_id: int,
        partes: list[ParteInput] | None = None,
    ) -> Processo:
        """Processo de caso. Sem `partes`, os atendidos do caso entram como
        representados (docs/plano-partes-processo.md, §4)."""
        logger.info(
            f"Creating processo for caso {caso_id} with especie: {processo_input.especie}, created by: {criado_por_id}"
        )
        if not self._caso_da_unidade_ativa(caso_id):
            logger.warning(f"Caso {caso_id} is not in the active unidade")
            raise NotFoundException(resource="Caso", resource_id=caso_id)

        caso = self.caso_repository.find_by_id(caso_id)
        assert caso is not None
        processo_data = processo_input.model_dump()
        processo_data["id_caso"] = caso_id
        processo_data["unidade_id"] = caso.unidade_id
        processo_data["id_criado_por"] = criado_por_id
        # DJEN: o cadastro não chama a API; só marca o processo para a rotina
        # buscar o histórico (docs/plano-djen.md, §2).
        processo_data["numero_cnj"] = normalizar_cnj(processo_input.numero)
        processo_data["djen_pendente"] = processo_data["numero_cnj"] is not None

        processo_id = self.repository.create(processo_data)
        if partes is None:
            vinculos = self._partes_do_caso(caso_id, processo_input.posicao_assistido)
        else:
            vinculos = self._conferir_partes(partes)
        self._definir_partes(processo_id, vinculos)

        created_processo = self.find_by_id(processo_id)
        if not created_processo:
            logger.error("Failed to create processo")
            raise DatabaseException("Falha ao criar processo")

        logger.info(f"Processo created successfully with id: {processo_id}")
        return created_processo

    def update(
        self, processo_id: int, processo_input: ProcessoUpdateInput
    ) -> Processo | None:
        logger.info(f"Updating processo with id: {processo_id}")
        existing = self.repository.find_by_id(processo_id)
        if not existing:
            logger.error(f"Update failed: processo not found with id: {processo_id}")
            raise NotFoundException(resource="Processo", resource_id=processo_id)
        exigir_existente("casos", processo_input.id_caso, "id_caso")

        processo_data = processo_input.model_dump(exclude_none=True)
        if processo_input.id_caso is not None and processo_input.id_caso != existing.id_caso:
            # O processo segue a unidade do caso.
            novo_caso = self.caso_repository.find_by_id(
                processo_input.id_caso, unidade_id=RequestContext.get_unidade_ativa()
            )
            if novo_caso is None:
                raise NotFoundException(resource="Caso", resource_id=processo_input.id_caso)
            processo_data["unidade_id"] = novo_caso.unidade_id
        for field in ("numero", "link", "valor_causa_inicial", "valor_causa_atual"):
            if field in processo_input.model_fields_set:
                processo_data[field] = getattr(processo_input, field)
        if "numero" in processo_input.model_fields_set:
            numero_cnj = normalizar_cnj(processo_input.numero)
            if numero_cnj != existing.numero_cnj:
                processo_data["numero_cnj"] = numero_cnj
                processo_data["djen_pendente"] = numero_cnj is not None
        self.repository.update(processo_id, processo_data)

        logger.info(f"Processo updated successfully with id: {processo_id}")
        return self.find_by_id(processo_id)

    def soft_delete(self, processo_id: int) -> bool:
        logger.info(f"Soft deleting processo with id: {processo_id}")
        result = self.repository.delete(processo_id)
        if result:
            logger.info(f"Processo soft deleted successfully with id: {processo_id}")
        else:
            logger.warning(f"Soft delete failed for processo with id: {processo_id}")
        return result

    # --- lista geral e processo sem caso ------------------------------------
    # docs/plano-processos-avulsos.md, §2 e §3.

    @staticmethod
    def _participante(user: UserInfo) -> int | None:
        """None para quem vê a unidade toda; o id de quem só vê os seus casos."""
        if user.urole in PAPEIS_SEM_CASO:
            return None
        if user.urole in PAPEIS_PARTICIPANTE:
            return user.id
        raise ForbiddenException()

    def listar(
        self,
        user: UserInfo,
        unidade_id: int | list[int],
        page_params: PageParams,
        parte: str | None = None,
        numero: str | None = None,
        distribuicao_de: date | None = None,
        distribuicao_ate: date | None = None,
        status: str | None = None,
        com_caso: str | None = None,
        etiquetas: list[int] | None = None,
    ) -> PaginatedResult[ProcessoListItem]:
        if (status or "ativo") not in STATUS_LISTA:
            raise ValidationException("Status inválido", field="status")
        if (com_caso or "todos") not in COM_CASO_LISTA:
            raise ValidationException("Valor inválido", field="com_caso")
        resultado = self.repository.listar(
            page_params,
            unidade_id=unidade_id,
            participante_id=self._participante(user),
            parte=parte,
            numero=numero,
            distribuicao_de=distribuicao_de,
            distribuicao_ate=distribuicao_ate,
            status=STATUS_LISTA[status or "ativo"],
            com_caso=COM_CASO_LISTA[com_caso or "todos"],
            etiquetas=etiquetas,
        )
        nomes = PartesRepository().nomes_dos_processos([p.id for p in resultado.items])
        publicacoes = self.repository.total_publicacoes([p.id for p in resultado.items])
        etiquetas_por_processo = EtiquetaRepository().dos_processos(
            [p.id for p in resultado.items]
        )
        for item in resultado.items:
            item.partes = nomes.get(item.id, [])
            item.total_publicacoes = publicacoes.get(item.id, 0)
            item.etiquetas = etiquetas_por_processo.get(item.id, [])
        return resultado

    def _visivel(
        self, processo_id: int, user: UserInfo, unidade_id: int | list[int]
    ) -> Processo:
        """O processo, se a unidade e o papel permitem vê-lo; senão 404.

        Mesma resposta para id inexistente, de outra unidade ou de outro NPJ.
        """
        participante = self._participante(user)
        processo = self.repository.find_by_id(processo_id)
        unidades = unidade_id if isinstance(unidade_id, list) else [unidade_id]
        if processo is None or processo.unidade_id not in unidades:
            raise NotFoundException(resource="Processo", resource_id=processo_id)
        if participante is not None and (
            processo.id_caso is None
            or not self.repository.participa_do_caso(processo.id_caso, participante)
        ):
            raise NotFoundException(resource="Processo", resource_id=processo_id)
        return processo

    def detalhe(
        self, processo_id: int, user: UserInfo, unidade_id: int | list[int]
    ) -> dict[str, Any]:
        processo = self._visivel(processo_id, user, unidade_id)
        if processo.id_criado_por:
            processo.criado_por = User.to_resumo_optional(
                self.user_repository.find_by_id(processo.id_criado_por)
            )
        dados = asdict(processo)
        dados["partes"] = [asdict(p) for p in self._partes(processo, user)]
        dados["atendidos_do_caso_fora"] = self._atendidos_do_caso_fora(processo, dados["partes"])
        dados["total_publicacoes"] = self.repository.total_publicacoes([processo.id]).get(
            processo.id, 0
        )
        dados["etiquetas"] = EtiquetaRepository().dos_processos([processo.id])[processo.id]
        return dados

    def _partes(self, processo: Processo, user: UserInfo) -> list[ParteProcesso]:
        try:
            self._pode_editar(processo, user)
            pode = True
        except ForbiddenException:
            pode = False
        return [
            ParteProcesso(
                id=v["id"],
                id_parte=v["id_parte"],
                nome=v["nome"],
                tipo=v["tipo"],
                id_atendido=v["id_atendido"],
                polo=v["polo"],
                lado=v["lado"],
                sem_triagem=bool(v["sem_triagem"]),
                pode_editar=pode,
                ficha_visivel=ParteService.ficha_visivel(v["unidade_atendido"]),
            )
            for v in PartesRepository().do_processo(processo.id)
        ]

    def _atendidos_do_caso_fora(
        self, processo: Processo, partes: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Atendidos do caso que não estão entre as partes (§4): incluir no
        caso não cria vínculo em processo já existente."""
        if processo.id_caso is None:
            return []
        ja = {p["id_atendido"] for p in partes}
        ids = [
            i for i in self.caso_repository.get_atendido_ids_by_caso_id(processo.id_caso)
            if i not in ja
        ]
        return [
            {"id_atendido": a.id, "nome": a.nome}
            for a in sorted(AtendidoRepository().get_by_ids(ids), key=lambda a: a.nome)
        ]

    def _partes_do_caso(self, caso_id: int, posicao: str | None) -> list[dict[str, Any]]:
        polo = POLO_DA_POSICAO.get(normalizar_chave(posicao))
        servico = ParteService()
        vinculos = []
        for id_atendido in dict.fromkeys(self.caso_repository.get_atendido_ids_by_caso_id(caso_id)):
            vinculos.append({
                "id_parte": servico.parte_do_atendido(id_atendido, "tela_partes"),
                "id_atendido": id_atendido,
                "polo": polo,
                "lado": "representado",
            })
        return vinculos

    def _conferir_partes(
        self, partes: list[ParteInput], origem: str = "tela_partes"
    ) -> list[dict[str, Any]]:
        """Partes do catálogo do NPJ (o catálogo é do tenant inteiro, decisão 1).
        `id_atendido` cria a parte sob demanda; `nova`, a parte sem atendido,
        aqui, na transação do processo. Parte inexistente: 400 genérico,
        como em `services/referencias.py` (não revela se o id existe em outro NPJ)."""
        repo = PartesRepository()
        servico = ParteService()
        pedidas = {p.id_parte for p in partes if p.id_parte is not None}
        if pedidas - repo.ids_existentes(pedidas):
            raise ValidationException("Parte não encontrada", field="partes")
        vistos: set[int] = set()
        resultado = []
        for parte in partes:
            if parte.nova is not None:
                id_parte = servico.criar_avulsa(parte.nova, origem)
            else:
                id_parte = parte.id_parte or repo.por_atendido(parte.id_atendido)
            if id_parte is None:
                # Atendido que ainda não é parte: só da unidade visível (como a
                # ficha). Depois de virar parte, entra no catálogo do tenant.
                atendidos = AtendidoRepository()
                visivel = atendidos.find_by_id(
                    parte.id_atendido, unidade_id=RequestContext.get_unidades_visiveis()
                )
                if visivel is None:
                    # De outra unidade, só pelo documento do cadastro (§3.4).
                    outro = atendidos.find_by_id(parte.id_atendido)
                    digitos = so_digitos(parte.documento or "")
                    if not (outro and digitos and digitos in (
                        so_digitos(outro.cpf or ""), so_digitos(outro.cnpj or "")
                    )):
                        raise ValidationException("Parte não encontrada", field="partes")
                id_parte = servico.parte_do_atendido(parte.id_atendido, origem)
            if id_parte in vistos:
                continue
            vistos.add(id_parte)
            dados = repo.por_id(id_parte)
            assert dados is not None
            resultado.append({
                "id_parte": id_parte,
                "id_atendido": dados["id_atendido"],
                "polo": parte.polo,
                "lado": parte.lado,
            })
        return resultado

    def _definir_partes(self, processo_id: int, vinculos: list[dict[str, Any]]) -> None:
        """Troca as partes e audita o conjunto quando muda (§2.4)."""
        repo = PartesRepository()
        resumo = lambda vs: sorted(  # noqa: E731
            ({"id_parte": v["id_parte"], "polo": v["polo"], "lado": v["lado"]} for v in vs),
            key=lambda v: v["id_parte"],
        )
        antes = resumo(repo.do_processo(processo_id))
        repo.definir_do_processo(processo_id, vinculos)
        depois = resumo(vinculos)
        if antes != depois:
            repo.auditar(
                "processo_parte", processo_id, None, "tela_partes", "definir",
                antes or None, depois,
            )

    def criar_sem_caso(
        self,
        dados: ProcessoSemCasoInput,
        user: UserInfo,
        unidade_id: int,
        origem: str = "tela_partes",
    ) -> dict[str, Any]:
        """Processo sem caso; importação DJEN pode adiar as partes. Não faz commit."""
        if user.urole not in PAPEIS_SEM_CASO:
            raise ForbiddenException()
        partes = self._conferir_partes(dados.partes, origem)
        registro = dados.model_dump(exclude={"partes", "id_caso"})
        registro["id_caso"] = None
        registro["unidade_id"] = unidade_id
        registro["id_criado_por"] = user.id
        # DJEN: mesmas regras do processo de caso (docs/plano-djen.md, §2).
        registro["numero_cnj"] = normalizar_cnj(dados.numero)
        registro["djen_pendente"] = registro["numero_cnj"] is not None
        processo_id = self.repository.create(registro)
        self._definir_partes(processo_id, partes)
        logger.info(f"Processo sem caso {processo_id} criado por {user.id}")
        return self.detalhe(processo_id, user, unidade_id)

    def pode_editar_processos_do_caso(self, caso_id: int, user: UserInfo) -> bool:
        """Se `PUT /api/processos/<id>` aceita os processos deste caso
        (`_visivel` + `_pode_editar`), para a tela do caso esconder a edição."""
        if user.urole in PAPEIS_SEM_CASO:
            return True
        if user.urole in PAPEIS_PARTICIPANTE:
            return self.repository.participa_do_caso(caso_id, user.id)
        return False

    def _pode_editar(self, processo: Processo, user: UserInfo) -> None:
        # O processo de caso segue a régua do caso: quem o vê, edita. O sem
        # caso, só os papéis da unidade.
        if processo.id_caso is None and user.urole not in PAPEIS_SEM_CASO:
            raise ForbiddenException()

    def atualizar(
        self,
        processo_id: int,
        dados: ProcessoUpdateInput,
        partes: list[ParteInput] | None,
        user: UserInfo,
        unidade_id: int,
    ) -> dict[str, Any]:
        processo = self._visivel(processo_id, user, unidade_id)
        self._pode_editar(processo, user)
        if "id_caso" in dados.model_fields_set:
            raise ValidationException(
                "O caso do processo não muda por esta rota", field="id_caso"
            )
        if partes is not None:
            self.definir_partes_validadas(processo_id, partes)
        self.update(processo_id, dados)
        return self.detalhe(processo_id, user, unidade_id)

    def definir_partes_validadas(self, processo_id: int, partes: list[ParteInput]) -> None:
        """Com e sem caso: as partes de todo processo ficam em `processo_partes`."""
        if not partes:
            raise ValidationException("Informe ao menos uma parte", field="partes")
        self._definir_partes(processo_id, self._conferir_partes(partes))

    def definir_etiquetas(
        self, processo_id: int, ids: Any, user: UserInfo, unidade_id: int | list[int]
    ) -> list[dict[str, Any]]:
        """Troca as etiquetas do processo. Quem edita o processo aplica as que
        já existem; criar etiqueta é outra rota (só PAPEIS_ETIQUETA)."""
        from gestaolegal.services.etiqueta_service import EtiquetaService

        processo = self._visivel(processo_id, user, unidade_id)
        self._pode_editar(processo, user)
        repositorio = EtiquetaRepository()
        repositorio.definir_do_processo(processo_id, EtiquetaService().conferir_ids(ids))
        return repositorio.dos_processos([processo_id])[processo_id]

    def vincular_caso(
        self, processo_id: int, caso_id: Any, user: UserInfo, unidade_id: int
    ) -> dict[str, Any]:
        from gestaolegal.services.djen_service import DJENService

        if user.urole not in PAPEIS_SEM_CASO:
            raise ForbiddenException()
        if isinstance(caso_id, bool) or not isinstance(caso_id, int) or caso_id <= 0:
            raise ValidationException("Informe um caso válido", field="caso_id")
        processo = self.repository.bloquear(processo_id)
        self._visivel(processo_id, user, unidade_id)
        assert processo is not None
        caso = self.caso_repository.find_by_id(caso_id, unidade_id=unidade_id)
        if caso is None or not caso.status:
            raise ValidationException("Caso ativo não encontrado nesta unidade", field="caso_id")
        if not processo.status:
            raise ValidationException("O processo está inativo")
        if processo.id_caso is not None and processo.id_caso != caso.id:
            raise ValidationException("O processo já está vinculado a outro caso")
        try:
            self.repository.update(processo.id, {"id_caso": caso.id})
            quantidade = DJENService().associar_processo_ao_caso(processo, caso, user.id)
            resultado = {"processo": self.detalhe(processo.id, user, unidade_id),
                         "eventos_criados": quantidade}
            self.repository.session.commit()
        except Exception:
            self.repository.session.rollback()
            raise
        return resultado

    def excluir(self, processo_id: int, user: UserInfo, unidade_id: int) -> None:
        processo = self._visivel(processo_id, user, unidade_id)
        permitidos = PAPEIS_EXCLUIR_DE_CASO if processo.id_caso else PAPEIS_SEM_CASO
        if user.urole not in permitidos:
            raise ForbiddenException()
        self.repository.delete(processo_id)
