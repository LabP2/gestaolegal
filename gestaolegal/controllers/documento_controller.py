"""Documentos gerados: catálogo em /api/documentos e, por dono, as rotas
/api/<dono>/<id>/documentos/campos e /gerar (caso, processo, atendido)."""

from flask import Blueprint, request

from gestaolegal.services.documento_service import PAPEIS_GERAM, DocumentoService
from gestaolegal.utils.api_decorators import authenticated, authorized
from gestaolegal.utils.api_response import success_response

documento_controller = Blueprint("documento_api", __name__)


@documento_controller.route("", methods=["GET"])
@authenticated
def listar_documentos():
    return success_response(data={"documentos": DocumentoService().disponiveis()})


def registrar_rotas_documentos(blueprint: Blueprint, dono_tipo: str) -> None:
    @blueprint.route("/<int:dono_id>/documentos/campos", methods=["GET"])
    @authorized(*PAPEIS_GERAM)
    def campos_documento(dono_id: int):
        a = request.args
        return success_response(
            data=DocumentoService().campos(a.get("tipo"), dono_tipo, dono_id, a.get("atendido"), a.get("processo"))
        )

    @blueprint.route("/<int:dono_id>/documentos/gerar", methods=["POST"])
    @authorized(*PAPEIS_GERAM)
    def gerar_documento(dono_id: int):
        corpo = request.get_json(silent=True) or {}
        return success_response(
            data=DocumentoService().gerar(corpo.get("tipo"), dono_tipo, dono_id, corpo.get("valores")),
            message="Documento gerado e salvo em Arquivos",
            status_code=201,
        )
