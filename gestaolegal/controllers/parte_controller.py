"""Catálogo de partes (docs/plano-partes-processo.md, §7.1). Montado em `/api/partes`.

Leitura para quem vê processos; a edição é decidida no `ParteService`
(`pode_editar`), não só aqui.
"""

from typing import Any

from flask import Blueprint, request

from gestaolegal.common import PageParams
from gestaolegal.exceptions import ValidationException
from gestaolegal.models.parte_input import ParteCreateInput, ParteUpdateInput
from gestaolegal.services.parte_service import (
    PAPEIS_PARTICIPANTE,
    PAPEIS_SEM_CASO,
    ParteService,
)
from gestaolegal.utils.api_decorators import authorized
from gestaolegal.utils.api_response import success_response
from gestaolegal.utils.request_context import RequestContext

parte_controller = Blueprint("parte_api", __name__)

PAPEIS_LEITURA = PAPEIS_SEM_CASO + PAPEIS_PARTICIPANTE


def _corpo() -> dict[str, Any]:
    corpo = request.get_json(silent=True)
    if not isinstance(corpo, dict):
        raise ValidationException("Corpo da requisição inválido")
    return corpo


@parte_controller.route("", methods=["GET"])
@authorized(*PAPEIS_LEITURA)
def buscar():
    return success_response(
        data=ParteService().buscar(request.args.get("q"), request.args.get("documento"))
    )


@parte_controller.route("/lista", methods=["GET"])
@authorized(*PAPEIS_LEITURA)
def lista():
    """Catálogo paginado da tela Partes (docs/plano-tela-partes.md, §3)."""
    a = request.args
    page = max(a.get("page", default=1, type=int), 1)
    per_page = min(max(a.get("per_page", default=20, type=int), 1), 100)
    return success_response(
        data=ParteService().listar(
            RequestContext.get_current_user(),
            RequestContext.get_unidades_visiveis(),
            PageParams(page=page, per_page=per_page),
            q=a.get("q"),
            tipo=a.get("tipo") or None,
            lado=a.get("lado") or None,
            vinculo=a.get("vinculo") or None,
            sem_processo=a.get("sem_processo") in ("1", "true"),
            ordem=a.get("ordem") or None,
        )
    )


@parte_controller.route("/<int:id>/processos", methods=["GET"])
@authorized(*PAPEIS_LEITURA)
def processos(id: int):
    return success_response(
        data=ParteService().processos(
            id, RequestContext.get_current_user(), RequestContext.get_unidades_visiveis()
        )
    )


@parte_controller.route("/conferir", methods=["POST"])
@authorized(*PAPEIS_LEITURA)
def conferir():
    """Só consulta: a parte sem atendido é gravada com o processo (`partes[].nova`)."""
    return success_response(
        data=ParteService().conferir(
            ParteCreateInput.model_validate(_corpo()), RequestContext.get_current_user()
        )
    )


@parte_controller.route("/<int:id>", methods=["GET"])
@authorized(*PAPEIS_LEITURA)
def detalhe(id: int):
    return success_response(data=ParteService().detalhe(id, RequestContext.get_current_user()))


@parte_controller.route("/<int:id>", methods=["PUT"])
@authorized(*PAPEIS_LEITURA)
def editar(id: int):
    resultado = ParteService().editar(
        id, ParteUpdateInput.model_validate(_corpo()), RequestContext.get_current_user()
    )
    return success_response(data=resultado, message="Parte atualizada")


@parte_controller.route("/<int:id>/ligar", methods=["POST"])
@authorized(*PAPEIS_LEITURA)
def ligar(id: int):
    parte = ParteService().ligar(
        id, _corpo().get("id_atendido"), RequestContext.get_current_user()
    )
    return success_response(data=parte, message="Parte ligada ao atendido")


@parte_controller.route("/<int:id>/desvincular", methods=["POST"])
@authorized("admin")
def desvincular(id: int):
    parte = ParteService().desvincular(id, RequestContext.get_current_user())
    return success_response(data=parte, message="Parte desvinculada do atendido")


@parte_controller.route("/<int:id>/auditoria", methods=["GET"])
@authorized("admin")
def auditoria(id: int):
    return success_response(
        data=ParteService().auditoria(id, RequestContext.get_current_user())
    )


@parte_controller.route("/<int:id>/nomes", methods=["GET"])
@authorized(*PAPEIS_LEITURA)
def listar_nomes(id: int):
    return success_response(data=ParteService().nomes(id, RequestContext.get_current_user()))


@parte_controller.route("/<int:id>/nomes", methods=["POST"])
@authorized(*PAPEIS_LEITURA)
def adicionar_nome(id: int):
    nomes = ParteService().adicionar_nome(
        id, _corpo().get("nome"), "tela_partes", RequestContext.get_current_user()
    )
    return success_response(data=nomes, message="Nome adicionado", status_code=201)


@parte_controller.route("/<int:id>/nomes/<int:nome_id>", methods=["PUT"])
@authorized(*PAPEIS_LEITURA)
def editar_nome(id: int, nome_id: int):
    nomes = ParteService().editar_nome(
        id, nome_id, _corpo().get("nome"), "tela_partes", RequestContext.get_current_user()
    )
    return success_response(data=nomes, message="Nome alterado")


@parte_controller.route("/<int:id>/nomes/<int:nome_id>", methods=["DELETE"])
@authorized(*PAPEIS_LEITURA)
def remover_nome(id: int, nome_id: int):
    ParteService().remover_nome(id, nome_id, "tela_partes", RequestContext.get_current_user())
    return success_response(message="Nome removido")
