"""Etiquetas de processo, montado em `/api/etiquetas`.

Ler: quem lê processos. Gerir (criar, renomear, cor, apagar, unir): só
`PAPEIS_ETIQUETA`, conferido no service.
"""

from typing import Any

from flask import Blueprint, request

from gestaolegal.controllers.processo_controller import PAPEIS_LEITURA
from gestaolegal.exceptions import ValidationException
from gestaolegal.services.etiqueta_service import PAPEIS_ETIQUETA, EtiquetaService
from gestaolegal.utils.api_decorators import authorized
from gestaolegal.utils.api_response import success_response
from gestaolegal.utils.request_context import RequestContext

etiqueta_controller = Blueprint("etiqueta_api", __name__)


def _corpo() -> dict[str, Any]:
    corpo = request.get_json(silent=True)
    if not isinstance(corpo, dict):
        raise ValidationException("Corpo da requisição inválido")
    return corpo


@etiqueta_controller.route("", methods=["GET"])
@authorized(*PAPEIS_LEITURA)
def listar():
    return success_response(data=EtiquetaService().listar())


@etiqueta_controller.route("", methods=["POST"])
@authorized(*PAPEIS_ETIQUETA)
def criar():
    dados = EtiquetaService().criar(_corpo(), RequestContext.get_current_user())
    return success_response(data=dados, message="Etiqueta criada", status_code=201)


@etiqueta_controller.route("/<int:id>", methods=["PUT"])
@authorized(*PAPEIS_ETIQUETA)
def atualizar(id: int):
    dados = EtiquetaService().atualizar(id, _corpo(), RequestContext.get_current_user())
    return success_response(data=dados, message="Etiqueta atualizada")


@etiqueta_controller.route("/<int:id>", methods=["DELETE"])
@authorized(*PAPEIS_ETIQUETA)
def excluir(id: int):
    EtiquetaService().excluir(id, RequestContext.get_current_user())
    return success_response(message="Etiqueta apagada")


@etiqueta_controller.route("/<int:id>/unir", methods=["POST"])
@authorized(*PAPEIS_ETIQUETA)
def unir(id: int):
    dados = EtiquetaService().unir(
        id, _corpo().get("origens"), RequestContext.get_current_user()
    )
    return success_response(data=dados, message="Etiquetas unidas")
