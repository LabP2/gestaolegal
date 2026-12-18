from io import BytesIO

from flask import Blueprint, request, send_file

from gestaolegal.exceptions import ForbiddenException, ValidationException
from gestaolegal.services.relatorio_service import (
    DIMENSOES_PERFIL,
    FILTROS_PESSOA,
    FORMATOS,
    RelatorioService,
)
from gestaolegal.utils.api_decorators import authorized
from gestaolegal.utils.api_response import success_response
from gestaolegal.utils.request_context import RequestContext

relatorio_controller = Blueprint("relatorio_api", __name__)

ALLOWED_ROLES = ("admin", "orient", "colab_ext")
DASHBOARD_ROLES = ("admin", "orient", "prof")
# Perfil socioeconômico dos atendidos (sexo, raça, renda): constante própria para
# poder ser restringido sem mexer no resto do dashboard.
PERFIL_ROLES = ("admin", "orient", "prof")


def _recorte(metrica: str):
    """Recorte dos indicadores; filtro ou dimensão de perfil exige PERFIL_ROLES."""
    usa_perfil = request.args.get("dimensao") in DIMENSOES_PERFIL or any(
        request.args.get(d) for d in DIMENSOES_PERFIL
    )
    if usa_perfil and RequestContext.get_current_user().urole not in PERFIL_ROLES:
        raise ForbiddenException()
    return RelatorioService().recorte(request.args.to_dict(), metrica)


def _params() -> tuple[str, str, str | None]:
    data_inicio = request.args.get("data_inicio", type=str)
    data_final = request.args.get("data_final", type=str)
    areas = request.args.get("areas", default=None, type=str)
    if not data_inicio or not data_final:
        raise ValidationException(
            "Informe data_inicio e data_final.", field="data_inicio"
        )
    return data_inicio, data_final, areas


@relatorio_controller.route("/casos-cadastrados", methods=["GET"])
@authorized(*ALLOWED_ROLES)
def casos_cadastrados():
    data_inicio, data_final, areas = _params()
    result = RelatorioService().casos_cadastrados(data_inicio, data_final, areas)
    return success_response(data=result)


@relatorio_controller.route("/casos-por-status", methods=["GET"])
@authorized(*ALLOWED_ROLES)
def casos_por_status():
    data_inicio, data_final, areas = _params()
    result = RelatorioService().casos_por_status(data_inicio, data_final, areas)
    return success_response(data=result)


@relatorio_controller.route("/casos-por-orientacao", methods=["GET"])
@authorized(*ALLOWED_ROLES)
def casos_por_orientacao():
    data_inicio, data_final, areas = _params()
    result = RelatorioService().casos_por_orientacao(data_inicio, data_final, areas)
    return success_response(data=result)


@relatorio_controller.route("/casos-relacao", methods=["GET"])
@authorized(*ALLOWED_ROLES)
def casos_relacao():
    """Uma linha por caso; `formato=xlsx|pdf` devolve o arquivo em vez do JSON."""
    data_inicio, data_final, areas = _params()
    formato = request.args.get("formato")
    if not formato:
        result = RelatorioService().casos_relacao(data_inicio, data_final, areas)
        return success_response(data=result)
    conteudo = RelatorioService().exportar_casos_relacao(
        formato, data_inicio, data_final, areas
    )
    return send_file(
        BytesIO(conteudo),
        mimetype=FORMATOS[formato],
        as_attachment=True,
        download_name=f"relacao-casos_{data_inicio}_{data_final}.{formato}",
    )


@relatorio_controller.route("/dashboard", methods=["GET"])
@authorized(*DASHBOARD_ROLES)
def dashboard():
    data_inicio, data_final, areas = _params()
    result = RelatorioService().dashboard(
        data_inicio,
        data_final,
        areas,
        orientador=request.args.get("orientador"),
        estagiario=request.args.get("estagiario"),
    )
    return success_response(data=result)


@relatorio_controller.route("/indicadores/serie", methods=["GET"])
@authorized(*DASHBOARD_ROLES)
def indicadores_serie():
    metrica = request.args.get("metrica", "")
    result = RelatorioService().serie(
        metrica, request.args.get("granularidade", "mes"), _recorte(metrica)
    )
    return success_response(data=result)


@relatorio_controller.route("/indicadores/distribuicao", methods=["GET"])
@authorized(*DASHBOARD_ROLES)
def indicadores_distribuicao():
    metrica = request.args.get("metrica", "")
    result = RelatorioService().distribuicao(
        metrica, request.args.get("dimensao", ""), _recorte(metrica)
    )
    return success_response(data=result)


@relatorio_controller.route("/indicadores/carga", methods=["GET"])
@authorized(*DASHBOARD_ROLES)
def indicadores_carga():
    result = RelatorioService().carga(
        request.args.get("papel", ""),
        request.args.get("areas"),
        {p: request.args.get(p) for p in FILTROS_PESSOA},
    )
    return success_response(data=result)


@relatorio_controller.route("/horarios", methods=["GET"])
@authorized(*ALLOWED_ROLES)
def horarios():
    data_inicio = request.args.get("data_inicio", type=str)
    data_final = request.args.get("data_final", type=str)
    usuarios = request.args.get("usuarios", default=None, type=str)
    if not data_inicio or not data_final:
        raise ValidationException(
            "Informe data_inicio e data_final.", field="data_inicio"
        )
    result = RelatorioService().horarios(data_inicio, data_final, usuarios)
    return success_response(data=result)
