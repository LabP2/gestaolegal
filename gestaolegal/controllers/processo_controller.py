"""Lista geral de processos e processo sem caso (docs/plano-processos-avulsos.md).

Montado em `/api/processos`. Leitura e edição por id valem para os dois tipos
(com e sem caso) e filtram pela unidade do processo (`processos.unidade_id`).
Dentro do caso ficam só a lista, a criação e a inativação
(`/api/caso/<id>/processos`).
"""

from datetime import date
from typing import Any

from flask import Blueprint, request

from gestaolegal.common import PageParams
from gestaolegal.exceptions import ValidationException
from gestaolegal.models.processo_input import (
    ParteInput,
    ProcessoSemCasoInput,
    ProcessoUpdateInput,
)
from gestaolegal.services.processo_service import (
    PAPEIS_PARTICIPANTE,
    PAPEIS_SEM_CASO,
    ProcessoService,
)
from gestaolegal.utils.api_decorators import authorized
from gestaolegal.utils.api_response import success_response
from gestaolegal.utils.request_context import RequestContext

processo_controller = Blueprint("processo_api", __name__)

PAPEIS_LEITURA = PAPEIS_SEM_CASO + PAPEIS_PARTICIPANTE


def _data(nome: str) -> date | None:
    valor = (request.args.get(nome) or "").strip()
    if not valor:
        return None
    try:
        return date.fromisoformat(valor)
    except ValueError as erro:
        raise ValidationException("Data inválida (use AAAA-MM-DD)", field=nome) from erro


def _texto(nome: str, limite: int = 100) -> str | None:
    valor = (request.args.get(nome) or "").strip()
    return valor[:limite] or None


def _ids(nome: str) -> list[int] | None:
    valor = (request.args.get(nome) or "").strip()
    if not valor:
        return None
    try:
        return [int(i) for i in valor.split(",") if i.strip()][:50]
    except ValueError as erro:
        raise ValidationException("Lista de ids inválida", field=nome) from erro


def _corpo() -> dict[str, Any]:
    corpo = request.get_json(silent=True)
    if not isinstance(corpo, dict):
        raise ValidationException("Corpo da requisição inválido")
    return corpo


@processo_controller.route("", methods=["GET"])
@authorized(*PAPEIS_LEITURA)
def listar():
    page = max(request.args.get("page", default=1, type=int), 1)
    per_page = min(max(request.args.get("per_page", default=20, type=int), 1), 100)
    resultado = ProcessoService().listar(
        RequestContext.get_current_user(),
        RequestContext.get_unidades_visiveis(),
        PageParams(page=max(page, 1), per_page=max(per_page, 1)),
        parte=_texto("parte"),
        numero=_texto("numero", 30),
        distribuicao_de=_data("distribuicao_de"),
        distribuicao_ate=_data("distribuicao_ate"),
        status=_texto("status", 10),
        com_caso=_texto("com_caso", 10),
        etiquetas=_ids("etiquetas"),
    )
    return success_response(data=resultado.to_dict())


@processo_controller.route("", methods=["POST"])
@authorized(*PAPEIS_SEM_CASO)
def criar():
    dados = ProcessoSemCasoInput.model_validate(_corpo())
    processo = ProcessoService().criar_sem_caso(
        dados, RequestContext.get_current_user(), RequestContext.get_unidade_ativa()
    )
    return success_response(
        data=processo, message="Processo criado com sucesso", status_code=201
    )


@processo_controller.route("/<int:id>", methods=["GET"])
@authorized(*PAPEIS_LEITURA)
def detalhe(id: int):
    dados = ProcessoService().detalhe(
        id, RequestContext.get_current_user(), RequestContext.get_unidades_visiveis()
    )
    return success_response(data=dados)


@processo_controller.route("/<int:id>", methods=["PUT"])
@authorized(*PAPEIS_LEITURA)
def atualizar(id: int):
    corpo = _corpo()
    partes_brutas = corpo.pop("partes", None)
    partes = None
    if partes_brutas is not None:
        if not isinstance(partes_brutas, list):
            raise ValidationException("Partes inválidas", field="partes")
        partes = [ParteInput.model_validate(p) for p in partes_brutas]
    dados = ProcessoService().atualizar(
        id,
        ProcessoUpdateInput.model_validate(corpo),
        partes,
        RequestContext.get_current_user(),
        RequestContext.get_unidade_ativa(),
    )
    return success_response(data=dados, message="Processo atualizado com sucesso")


@processo_controller.route("/<int:id>", methods=["DELETE"])
@authorized(*PAPEIS_LEITURA)
def excluir(id: int):
    ProcessoService().excluir(
        id, RequestContext.get_current_user(), RequestContext.get_unidade_ativa()
    )
    return success_response(message="Processo inativado com sucesso")


@processo_controller.route("/<int:id>/etiquetas", methods=["PUT"])
@authorized(*PAPEIS_LEITURA)
def definir_etiquetas(id: int):
    dados = ProcessoService().definir_etiquetas(
        id, _corpo().get("etiquetas"), RequestContext.get_current_user(),
        RequestContext.get_unidade_ativa(),
    )
    return success_response(data=dados, message="Etiquetas atualizadas")


@processo_controller.route("/<int:id>/vincular-caso", methods=["POST"])
@authorized(*PAPEIS_SEM_CASO)
def vincular_caso(id: int):
    dados = ProcessoService().vincular_caso(
        id, _corpo().get("caso_id"), RequestContext.get_current_user(),
        RequestContext.get_unidade_ativa(),
    )
    return success_response(data=dados, message="Processo vinculado ao caso")


# Antecipado para a árvore do caso: o mesmo contrato será usado na aba do processo.
from gestaolegal.controllers.anexo_controller import registrar_rotas_anexos
from gestaolegal.services.anexo_politicas import POLITICAS_ANEXO
from gestaolegal.services.anexo_service import AnexoService
registrar_rotas_anexos(processo_controller, POLITICAS_ANEXO["processo"],
                       lambda: AnexoService(POLITICAS_ANEXO["processo"]))

from gestaolegal.controllers.documento_controller import registrar_rotas_documentos
registrar_rotas_documentos(processo_controller, "processo")
