from dataclasses import asdict
from typing import Any, cast

from flask import Blueprint, request

from gestaolegal.common import PageParams
from gestaolegal.exceptions import NotFoundException
from gestaolegal.models.assistido_input import (
    AssistidoCreateInput,
    AssistidoUpdateInput,
)
from gestaolegal.models.atendido_input import (
    AtendidoCreateInput,
    AtendidoSimplificadoInput,
    AtendidoUpdateInput,
)
from gestaolegal.services.atendido_service import AtendidoService
from gestaolegal.services.caso_service import CasoService
from gestaolegal.services.orientacao_juridica_service import OrientacaoJuridicaService
from gestaolegal.services.processo_service import PAPEIS_SEM_CASO
from gestaolegal.utils import StringBool
from gestaolegal.utils.api_decorators import authenticated, authorized
from gestaolegal.utils.api_response import success_response

atendido_controller = Blueprint("atendido_api", __name__)


def _exigir_atendido(id: int) -> None:
    """Sublistas de um atendido fora do escopo (outro NPJ ou outra unidade)
    respondem 404, como a ficha, em vez de lista vazia."""
    if not AtendidoService().find_by_id(id):
        raise NotFoundException(resource="Atendido", resource_id=id)


@atendido_controller.route("/", methods=["GET"])
@authenticated
def get():
    page = max(request.args.get("page", default=1, type=int), 1)
    per_page = min(max(request.args.get("per_page", default=10, type=int), 1), 100)
    search = request.args.get("search", default="", type=str)
    tipo_busca = request.args.get("tipo_busca", default="todos", type=str)
    show_inactive = request.args.get(
        "show_inactive", default=StringBool("false"), type=StringBool
    )

    atendido_service = AtendidoService()
    result = atendido_service.search(
        page_params=PageParams(page=page, per_page=per_page),
        search=search,
        tipo_busca=tipo_busca,
        show_inactive=show_inactive.value,
    )
    return success_response(data=result.to_dict())


@atendido_controller.route("/<int:id>", methods=["GET"])
@authenticated
def find_by_id(id: int):
    atendido_service = AtendidoService()
    atendido = atendido_service.find_by_id(id)
    if not atendido:
        raise NotFoundException(resource="Atendido", resource_id=id)

    return success_response(data=asdict(atendido))


@atendido_controller.route("/<int:id>/casos", methods=["GET"])
@authenticated
def get_casos(id: int):
    """Casos vinculados a um atendido/assistido (partes envolvidas)."""
    _exigir_atendido(id)
    caso_service = CasoService()
    result = caso_service.search(
        page_params=PageParams(page=1, per_page=100),
        show_inactive=True,
        atendido_id=id,
    )
    return success_response(data=result.to_dict())


@atendido_controller.route("/<int:id>/orientacoes", methods=["GET"])
@authenticated
def get_orientacoes(id: int):
    """Orientações jurídicas vinculadas a um atendido/assistido."""
    _exigir_atendido(id)
    orientacao_service = OrientacaoJuridicaService()
    result = orientacao_service.search(
        page_params=PageParams(page=1, per_page=100),
        show_inactive=True,
        atendido_id=id,
    )
    return success_response(data=result.to_dict())


@atendido_controller.route("/", methods=["POST"])
@authenticated
def create():
    atendido_service = AtendidoService()

    json_data = cast(dict[str, Any], request.get_json(force=True))
    atendido_input = AtendidoCreateInput.model_validate(json_data)
    atendido = atendido_service.create(atendido_input)

    return success_response(
        data=asdict(atendido),
        message="Atendido criado com sucesso",
        status_code=201,
    )


@atendido_controller.route("/<int:id>", methods=["PUT"])
@authenticated
def update(id: int):
    atendido_service = AtendidoService()

    json_data = cast(dict[str, Any], request.get_json(force=True))
    atendido_input = AtendidoUpdateInput.model_validate(json_data)
    atendido = atendido_service.update(id, atendido_input)

    return success_response(
        data=asdict(atendido), message="Atendido atualizado com sucesso"
    )


@atendido_controller.route("/<int:id>", methods=["DELETE"])
@authorized("admin")
def delete(id: int):
    atendido_service = AtendidoService()
    atendido_service.soft_delete(id)

    return success_response(message="Atendido desativado com sucesso")


@atendido_controller.route("/<int:id>/reativar", methods=["POST"])
@authorized("admin")
def reactivate(id: int):
    AtendidoService().reactivate(id)
    return success_response(message="Atendido reativado com sucesso")


@atendido_controller.route("/<int:id>/tornar-assistido", methods=["POST"])
@authenticated
def tornar_assistido(id: int):
    atendido_service = AtendidoService()

    json_data = cast(dict[str, Any], request.get_json(force=True))
    assistido_input = AssistidoCreateInput.model_validate(json_data)
    atendido_service.create_assistido(id, assistido_input)

    atendido = atendido_service.find_by_id(id)
    if not atendido:
        raise NotFoundException(resource="Atendido", resource_id=id)

    return success_response(
        data=asdict(atendido), message="Assistido criado com sucesso"
    )


@atendido_controller.route("/<int:id>/assistido", methods=["PUT"])
@authenticated
def update_assistido(id: int):
    atendido_service = AtendidoService()

    json_data = cast(dict[str, Any], request.get_json(force=True))

    assistido_fields = [
        "assistido_pessoa_juridica",
        "sexo",
        "profissao",
        "raca",
        "rg",
        "grau_instrucao",
        "salario",
        "beneficio",
        "qual_beneficio",
        "contribui_inss",
        "qtd_pessoas_moradia",
        "renda_familiar",
        "participacao_renda",
        "tipo_moradia",
        "possui_outros_imoveis",
        "quantos_imoveis",
        "possui_veiculos",
        "possui_veiculos_obs",
        "quantos_veiculos",
        "ano_veiculo",
        "doenca_grave_familia",
        "pessoa_doente",
        "pessoa_doente_obs",
        "gastos_medicacao",
        "obs",
    ]

    atendido_data = {k: v for k, v in json_data.items() if k not in assistido_fields}
    assistido_data = {k: v for k, v in json_data.items() if k in assistido_fields}

    atendido_input = (
        AtendidoUpdateInput.model_validate(atendido_data) if atendido_data else None
    )
    assistido_input = AssistidoUpdateInput.model_validate(assistido_data)

    atendido_service.update_assistido(id, atendido_input, assistido_input)

    atendido = atendido_service.find_by_id(id)
    if not atendido:
        raise NotFoundException(resource="Atendido", resource_id=id)

    return success_response(
        data=asdict(atendido), message="Assistido atualizado com sucesso"
    )


# --- parte sem triagem e variações do nome (docs/plano-processos-avulsos.md) ---


@atendido_controller.route("/simplificado", methods=["POST"])
@authorized(*PAPEIS_SEM_CASO)
def criar_simplificado():
    json_data = request.get_json(silent=True)
    dados = AtendidoSimplificadoInput.model_validate(
        json_data if isinstance(json_data, dict) else {}
    )
    atendido = AtendidoService().criar_simplificado(dados)
    return success_response(
        data=asdict(atendido),
        message="Parte cadastrada sem triagem",
        status_code=201,
    )


@atendido_controller.route("/<int:id>/nomes", methods=["GET"])
@authenticated
def listar_nomes(id: int):
    return success_response(data=AtendidoService().nomes(id))


@atendido_controller.route("/<int:id>/nomes", methods=["POST"])
@authorized(*PAPEIS_SEM_CASO)
def adicionar_nome(id: int):
    json_data = request.get_json(silent=True)
    nome = json_data.get("nome") if isinstance(json_data, dict) else None
    nomes = AtendidoService().adicionar_nome(id, nome)
    return success_response(data=nomes, message="Nome adicionado", status_code=201)


@atendido_controller.route("/<int:id>/nomes/<int:nome_id>", methods=["PUT"])
@authorized(*PAPEIS_SEM_CASO)
def editar_nome(id: int, nome_id: int):
    json_data = request.get_json(silent=True)
    nome = json_data.get("nome") if isinstance(json_data, dict) else None
    return success_response(
        data=AtendidoService().editar_nome(id, nome_id, nome), message="Nome alterado"
    )


@atendido_controller.route("/<int:id>/nomes/<int:nome_id>", methods=["DELETE"])
@authorized(*PAPEIS_SEM_CASO)
def remover_nome(id: int, nome_id: int):
    AtendidoService().remover_nome(id, nome_id)
    return success_response(message="Nome removido")


from gestaolegal.controllers.anexo_controller import registrar_rotas_anexos
from gestaolegal.services.anexo_politicas import POLITICAS_ANEXO
from gestaolegal.services.anexo_service import AnexoService
registrar_rotas_anexos(atendido_controller, POLITICAS_ANEXO["atendido"],
                       lambda: AnexoService(POLITICAS_ANEXO["atendido"]))


@atendido_controller.route("/<int:id>/arvore", methods=["GET"])
@authenticated
def arvore_arquivos(id: int):
    from gestaolegal.services.anexo_arvore_service import AnexoArvoreService
    _exigir_atendido(id)
    page = max(request.args.get("page", default=1, type=int), 1)
    per_page = min(max(request.args.get("per_page", default=50, type=int), 1), 100)
    return success_response(data=AnexoArvoreService().atendido(
        id, request.args.get("no", ""), PageParams(page=page, per_page=per_page)))

from gestaolegal.controllers.documento_controller import registrar_rotas_documentos
registrar_rotas_documentos(atendido_controller, "atendido")
