import logging
from typing import Any

from gestaolegal.common import PageParams, PaginatedResult
from gestaolegal.exceptions import NotFoundException, ValidationException
from gestaolegal.models.assistido import Assistido
from gestaolegal.models.assistido_input import (
    AssistidoCreateInput,
    AssistidoUpdateInput,
)
from gestaolegal.models.atendido import Atendido
from gestaolegal.models.atendido_input import (
    AtendidoCreateInput,
    AtendidoSimplificadoInput,
    AtendidoUpdateInput,
    ListAtendido,
)
from gestaolegal.repositories.atendido_repository import AtendidoRepository
from gestaolegal.repositories.endereco_repository import EnderecoRepository
from gestaolegal.repositories.repository import (
    ComplexWhereClause,
    SearchParams,
    WhereClause,
)
from gestaolegal.utils.request_context import RequestContext
from gestaolegal.utils.cpf import cnpj_valido, cpf_valido, so_digitos

logger = logging.getLogger(__name__)

# Decisão pendente (PR #512): apagar na edição um CPF já informado. Enquanto não
# houver decisão, segue recusado; o front espelha em legacyEditSchema.
PERMITE_APAGAR_CPF_NA_EDICAO = False


class AtendidoService:
    repository: AtendidoRepository
    endereco_repository: EnderecoRepository

    def __init__(self):
        self.repository = AtendidoRepository()
        self.endereco_repository = EnderecoRepository()

    def find_by_id(self, atendido_id: int) -> Atendido | None:
        logger.info(f"Finding atendido by id: {atendido_id}")
        atendido = self.repository.find_by_id(
            atendido_id, unidade_id=RequestContext.get_unidades_visiveis()
        )
        if atendido:
            if atendido.endereco_id:
                atendido.endereco = self.endereco_repository.find_by_id(
                    atendido.endereco_id
                )
            atendido.assistido = self.repository.find_assistido_by_atendido_id(
                atendido_id
            )
            logger.info(
                f"Atendido found with id: {atendido_id}, has assistido: {atendido.assistido is not None}"
            )
        else:
            logger.warning(f"Atendido not found with id: {atendido_id}")
        return atendido

    def search(
        self,
        search: str,
        page_params: PageParams,
        tipo_busca: str = "todos",
        show_inactive: bool = False,
    ) -> PaginatedResult[ListAtendido]:
        logger.info(
            f"AtendidoService.search called with search_term: '{search}', tipo_busca: {tipo_busca}, "
            + f"page_params: {page_params}, show_inactive: {show_inactive}"
        )

        clauses: list[WhereClause] = [
            WhereClause(
                column="unidade_id",
                operator="in",
                value=RequestContext.get_unidades_visiveis(),
            )
        ]

        if not show_inactive:
            clauses.append(WhereClause(column="status", operator="==", value=1))

        where = None
        if len(clauses) > 1:
            where = ComplexWhereClause(clauses=clauses, operator="and")
        elif len(clauses) == 1:
            where = clauses[0]

        params = SearchParams(
            page_params=page_params,
            where=where,
        )

        result = self.repository.search(params=params, tipo_busca=tipo_busca, search=search)

        endereco_ids = [a["endereco_id"] for a in result.items if a["endereco_id"]]
        endereco_map = {}
        if endereco_ids:
            enderecos = self.endereco_repository.get_by_ids(endereco_ids)
            endereco_map = {e.id: e for e in enderecos}

        for atendido in result.items:
            atendido["endereco"] = (
                endereco_map.get(atendido["endereco_id"])
                if atendido["endereco_id"]
                else None
            )
            del atendido["endereco_id"]
            if "total_count" in atendido:
                del atendido["total_count"]

        converted_result = PaginatedResult(
            items=[
                ListAtendido(**a) if isinstance(a, dict) else a for a in result.items
            ],
            total=result.total,
            page=result.page,
            per_page=result.per_page,
        )

        logger.info(
            f"AtendidoService.search returning {result.total} total results, {len(result.items)} items on this page"
        )

        return converted_result

    def _exigir_cpf(self, cpf: str, ignorar_id: int | None = None) -> None:
        """CPF com dígitos válidos e ainda não cadastrado nesta unidade."""
        if not cpf_valido(cpf):
            raise ValidationException("CPF inválido", field="cpf")
        existente = self.repository.id_por_cpf(
            so_digitos(cpf), RequestContext.get_unidade_ativa(), ignorar_id
        )
        if existente:
            erro = ValidationException(
                "Já existe um cadastro com este CPF nesta unidade", field="cpf"
            )
            erro.details["existente_id"] = existente
            raise erro

    @staticmethod
    def _exigir_cpf_representante(cpf: str | None) -> None:
        if cpf and not cpf_valido(cpf):
            raise ValidationException(
                "CPF do representante legal inválido", field="cpf_repres_legal"
            )

    def _exigir_cnpj(self, cnpj: str | None) -> str | None:
        """CNPJ informado é conferido e gravado na máscara canônica."""
        if not cnpj:
            return cnpj
        if not cnpj_valido(cnpj):
            raise ValidationException("CNPJ inválido", field="cnpj")
        return self._documento(cnpj, 14, "cnpj", "CNPJ")

    @staticmethod
    def _validar_criacao(dados: dict[str, Any]) -> None:
        """Cadastro novo (#365): respostas que controlam os campos condicionais.
        Os escondidos já saíram em AtendidoCreateInput.descartar_escondidos."""
        for campo in ("pj_constituida", "procurou_outro_local"):
            if dados[campo] not in ("sim", "nao"):
                raise ValidationException("Responda Sim ou Não", field=campo)
        if dados["procurou_outro_local"] == "sim" and not (dados["procurou_qual_local"] or "").strip():
            raise ValidationException("Informe qual local procurou", field="procurou_qual_local")
        if dados["pj_constituida"] == "sim":
            if dados["repres_legal"] is None:
                raise ValidationException(
                    "Informe se o atendido é o representante", field="repres_legal")
            if dados["repres_legal"] is False and not (dados["nome_repres_legal"] or "").strip():
                raise ValidationException(
                    "Nome do representante é obrigatório", field="nome_repres_legal")
        if dados["pretende_constituir_pj"] not in (None, "sim", "nao", "talvez"):
            raise ValidationException(
                "Resposta inválida para pretende constituir PJ", field="pretende_constituir_pj")

    def _exigir_cpf_alterado(self, existing: Atendido, update_data: dict[str, Any]) -> None:
        # Só o documento que muda é conferido: cadastro antigo segue editável.
        if update_data.get("cpf") and update_data["cpf"] != existing.cpf:
            self._exigir_cpf(update_data["cpf"], ignorar_id=existing.id)
        if update_data.get("cnpj") and update_data["cnpj"] != existing.cnpj:
            update_data["cnpj"] = self._exigir_cnpj(update_data["cnpj"])
        if update_data.get("cpf_repres_legal") != existing.cpf_repres_legal:
            self._exigir_cpf_representante(update_data.get("cpf_repres_legal"))

    def create(self, atendido_input: AtendidoCreateInput) -> Atendido:
        logger.info(f"Creating atendido with nome: {atendido_input.nome}")
        # CPF e CNPJ são opcionais (#176, #365); o que vier é conferido.
        if atendido_input.cpf:
            self._exigir_cpf(atendido_input.cpf)
        atendido_data = atendido_input.model_dump()
        atendido_data["cnpj"] = self._exigir_cnpj(atendido_input.cnpj)
        self._validar_criacao(atendido_data)
        self._exigir_cpf_representante(atendido_data["cpf_repres_legal"])
        atendido_data["status"] = 1
        atendido_data["unidade_id"] = RequestContext.get_unidade_ativa()

        endereco_data = self.__extract_endereco_data(atendido_data)
        atendido_data["endereco_id"] = self.endereco_repository.create(endereco_data)

        atendido_id = self.repository.create(atendido_data)
        logger.info(f"Atendido created successfully with id: {atendido_id}")
        return self.find_by_id(atendido_id)

    def update(
        self,
        atendido_id: int,
        atendido_input: AtendidoUpdateInput,
    ) -> Atendido | None:
        logger.info(f"Updating atendido with id: {atendido_id}")
        existing = self.repository.find_by_id(
            atendido_id, unidade_id=RequestContext.get_unidade_ativa()
        )
        if not existing:
            logger.error(f"Update failed: atendido not found with id: {atendido_id}")
            raise NotFoundException(resource="Atendido", resource_id=atendido_id)

        self._validar_edicao_legado(existing, atendido_input)
        update_data = atendido_input.model_dump(exclude_none=True)
        self._exigir_cpf_alterado(existing, update_data)

        self._gravar_endereco(existing, update_data)

        if update_data:
            self.repository.update(atendido_id, update_data)
        logger.info(f"Atendido updated successfully with id: {atendido_id}")
        return self.find_by_id(atendido_id)

    @staticmethod
    def _validar_edicao_legado(existing: Atendido, atendido_input: AtendidoUpdateInput) -> None:
        # Conferir o estado persistido, nunca uma alegação de legado do cliente.
        supplied = atendido_input.model_dump(exclude_unset=True)
        for field in ("cpf", "procurou_outro_local", "pj_constituida"):
            if field not in supplied or supplied[field] == getattr(existing, field):
                continue
            value = supplied[field]
            if field == "cpf" and not value:
                # Sem CPF antes e depois (ex.: parte sem triagem): nada mudou.
                valid = not existing.cpf or PERMITE_APAGAR_CPF_NA_EDICAO
            elif field == "cpf":
                valid = isinstance(value, str) and cpf_valido(value)
            else:
                valid = value in ("sim", "nao")
            if not valid:
                raise ValidationException("Informe um valor válido para o campo alterado", field=field)

    def create_assistido(
        self, id_atendido: int, assistido_input: AssistidoCreateInput
    ) -> Assistido:
        logger.info(f"Creating assistido for atendido id: {id_atendido}")
        atendido = self.repository.find_by_id(
            id_atendido, unidade_id=RequestContext.get_unidade_ativa()
        )
        if not atendido:
            logger.error(
                f"Create assistido failed: atendido not found with id: {id_atendido}"
            )
            raise NotFoundException(resource="Atendido", resource_id=id_atendido)
        # Duas fichas para o mesmo atendido quebram toda leitura dele.
        if self.repository.find_assistido_by_atendido_id(id_atendido):
            raise ValidationException("Este atendido já é assistido")

        pj = assistido_input.assistido_pessoa_juridica
        if pj is not None and atendido.pj_constituida != "sim":
            raise ValidationException(
                "Dados jurídicos exigem pessoa jurídica constituída",
                field="assistido_pessoa_juridica",
            )
        assistido_data = assistido_input.model_dump(
            exclude={"assistido_pessoa_juridica"}
        )
        assistido_data["id_atendido"] = id_atendido

        try:
            assistido_id = self.repository.create_assistido(assistido_data)
            if atendido.sem_triagem:
                # A triagem feita depois mantém o atendido e encerra o "sem triagem".
                self.repository.update(id_atendido, {"sem_triagem": False})
            if pj is not None:
                self.repository.salvar_pessoa_juridica(assistido_id, pj.model_dump())
            logger.info(
                f"Assistido created successfully with id: {assistido_id} for atendido: {id_atendido}"
            )
            return self.repository.find_assistido_by_atendido_id(id_atendido)
        except Exception:
            self.repository.session.rollback()
            raise

    def update_assistido(
        self,
        id_atendido: int,
        atendido_input: AtendidoUpdateInput | None,
        assistido_input: AssistidoUpdateInput,
    ) -> Assistido:
        logger.info(f"Updating assistido for atendido id: {id_atendido}")
        atendido = self.repository.find_by_id(
            id_atendido, unidade_id=RequestContext.get_unidade_ativa()
        )
        if not atendido:
            logger.error(
                f"Update assistido failed: atendido not found with id: {id_atendido}"
            )
            raise NotFoundException(resource="Atendido", resource_id=id_atendido)

        pj = assistido_input.assistido_pessoa_juridica
        pj_constituida = (
            atendido_input.pj_constituida
            if atendido_input and atendido_input.pj_constituida is not None
            else atendido.pj_constituida
        )
        if pj is not None and pj_constituida != "sim":
            raise ValidationException(
                "Dados jurídicos exigem pessoa jurídica constituída",
                field="assistido_pessoa_juridica",
            )

        assistido = self.repository.find_assistido_by_atendido_id(id_atendido)
        if not assistido:
            logger.error(
                f"Update assistido failed: atendido {id_atendido} does not have an assistido record"
            )
            raise ValidationException(
                "Atendido não possui registro de assistido", field="assistido"
            )

        try:
            if atendido_input:
                self._validar_edicao_legado(atendido, atendido_input)
                update_data = atendido_input.model_dump(exclude_none=True)
                self._exigir_cpf_alterado(atendido, update_data)

                self._gravar_endereco(atendido, update_data)

                if update_data:
                    self.repository.update(id_atendido, update_data)
                logger.info(f"Updated atendido data for id: {id_atendido}")

            assistido_update_data = assistido_input.model_dump(
                exclude_none=True, exclude={"assistido_pessoa_juridica"}
            )
            if assistido_update_data:
                self.repository.update_assistido(id_atendido, assistido_update_data)
            if pj is not None:
                self.repository.salvar_pessoa_juridica(assistido.id, pj.model_dump())
            logger.info(
                f"Assistido updated successfully for atendido id: {id_atendido}"
            )
            return self.repository.find_assistido_by_atendido_id(id_atendido)
        except Exception:
            self.repository.session.rollback()
            raise

    # --- cadastro simplificado e variações do nome ------------------------------
    # docs/plano-processos-avulsos.md, §2: parte de processo sem caso.

    @staticmethod
    def _documento(valor: str | None, digitos: int, campo: str, rotulo: str) -> str | None:
        if valor is None:
            return None
        so_digitos = "".join(c for c in valor if c.isdigit())
        if len(so_digitos) != digitos or not so_digitos.isascii():
            raise ValidationException(f"{rotulo} inválido", field=campo)
        if digitos == 11:
            d = so_digitos
            return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}"
        d = so_digitos
        return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"

    def criar_simplificado(self, dados: AtendidoSimplificadoInput) -> Atendido:
        """Só nome, documento e observação; o resto fica nulo até a triagem."""
        cpf = self._documento(dados.cpf, 11, "cpf", "CPF")
        if cpf:
            self._exigir_cpf(cpf)
        registro = {
            "nome": dados.nome,
            "cpf": cpf,
            "cnpj": self._documento(dados.cnpj, 14, "cnpj", "CNPJ"),
            "obs": dados.obs,
            "status": 1,
            "sem_triagem": True,
            "unidade_id": RequestContext.get_unidade_ativa(),
        }
        atendido_id = self.repository.create(registro)
        logger.info(f"Atendido {atendido_id} cadastrado sem triagem")
        atendido = self.find_by_id(atendido_id)
        assert atendido is not None
        return atendido

    def _da_unidade(self, atendido_id: int) -> Atendido:
        atendido = self.repository.find_by_id(
            atendido_id, unidade_id=RequestContext.get_unidades_visiveis()
        )
        if not atendido:
            raise NotFoundException(resource="Atendido", resource_id=atendido_id)
        return atendido

    # Variações do nome: gravadas em `parte_nomes`, na parte do atendido
    # (docs/plano-partes-processo.md, §5). A rota e a tela não mudam.

    def nomes(self, atendido_id: int) -> list[dict[str, Any]]:
        from gestaolegal.services.parte_service import ParteService

        self._da_unidade(atendido_id)
        servico = ParteService()
        id_parte = servico.repo.por_atendido(atendido_id)
        return servico.com_monitor(servico.repo.nomes(id_parte)) if id_parte else []

    def adicionar_nome(self, atendido_id: int, nome: Any) -> list[dict[str, Any]]:
        from gestaolegal.services.parte_service import ParteService

        self._da_unidade(atendido_id)
        servico = ParteService()
        # Único caso em que o atendido vira parte sem estar num processo (§3.1).
        id_parte = servico.parte_do_atendido(atendido_id, "tela_atendido")
        return servico.adicionar_nome(id_parte, nome, "tela_atendido")

    def editar_nome(self, atendido_id: int, nome_id: int, nome: Any) -> list[dict[str, Any]]:
        from gestaolegal.services.parte_service import ParteService

        self._da_unidade(atendido_id)
        servico = ParteService()
        id_parte = servico.repo.por_atendido(atendido_id)
        if id_parte is None:
            raise NotFoundException(resource="Nome", resource_id=nome_id)
        return servico.editar_nome(id_parte, nome_id, nome, "tela_atendido")

    def remover_nome(self, atendido_id: int, nome_id: int) -> None:
        from gestaolegal.services.parte_service import ParteService

        self._da_unidade(atendido_id)
        servico = ParteService()
        id_parte = servico.repo.por_atendido(atendido_id)
        if id_parte is None:
            raise NotFoundException(resource="Nome", resource_id=nome_id)
        servico.remover_nome(id_parte, nome_id, "tela_atendido")

    def soft_delete(self, atendido_id: int):
        logger.info(f"Soft deleting atendido with id: {atendido_id}")
        existing = self.repository.find_by_id(
            atendido_id, unidade_id=RequestContext.get_unidade_ativa()
        )
        if not existing:
            logger.error(
                f"Soft delete failed: atendido not found with id: {atendido_id}"
            )
            raise NotFoundException(resource="Atendido", resource_id=atendido_id)
        self.repository.delete(atendido_id)
        logger.info(f"Atendido soft deleted successfully with id: {atendido_id}")

    def reactivate(self, atendido_id: int):
        existing = self.repository.find_by_id(
            atendido_id, unidade_id=RequestContext.get_unidade_ativa()
        )
        if not existing:
            raise NotFoundException(resource="Atendido", resource_id=atendido_id)
        self.repository.update(atendido_id, {"status": 1})

    def __extract_endereco_data(self, atendido_data: dict[str, Any]):
        return {
            "logradouro": atendido_data.pop("logradouro"),
            "numero": atendido_data.pop("numero"),
            "cidade": atendido_data.pop("cidade"),
            "estado": atendido_data.pop("estado"),
            "complemento": atendido_data.pop("complemento"),
            "bairro": atendido_data.pop("bairro"),
            "cep": atendido_data.pop("cep"),
        }

    def _gravar_endereco(self, atendido: Atendido, update_data: dict[str, Any]) -> None:
        """Tira o endereço de `update_data` e o grava. Ficha sem endereço (parte
        sem triagem) ganha um novo, ligado por `endereco_id`, em vez de perdê-lo."""
        endereco_data = self.__extract_endereco_data_for_update(update_data)
        if not endereco_data:
            return
        # Sem endereço na leitura: trava a ficha e relê, para dois salvamentos
        # simultâneos não criarem dois endereços (um ficaria órfão).
        endereco_id = atendido.endereco_id or self.repository.travar_endereco_id(atendido.id)
        if endereco_id:
            self.endereco_repository.update(endereco_id, endereco_data)
        else:
            # Colunas NOT NULL que a edição não trouxe ficam vazias, como no cadastro.
            vazio = dict.fromkeys(("logradouro", "numero", "bairro", "cep", "cidade", "estado"), "")
            update_data["endereco_id"] = self.endereco_repository.create({**vazio, **endereco_data})
        logger.info(f"Endereço gravado para o atendido {atendido.id}")

    def __extract_endereco_data_for_update(self, atendido_data: dict[str, Any]):
        endereco_fields = [
            "logradouro",
            "numero",
            "cidade",
            "estado",
            "complemento",
            "bairro",
            "cep",
        ]
        endereco_data = {}

        for field in endereco_fields:
            if field in atendido_data:
                endereco_data[field] = atendido_data.pop(field)

        return endereco_data if endereco_data else None
