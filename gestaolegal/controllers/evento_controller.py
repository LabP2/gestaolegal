from flask import Blueprint
from gestaolegal.controllers.anexo_controller import registrar_rotas_anexos
from gestaolegal.services.anexo_politicas import POLITICAS_ANEXO
from gestaolegal.services.anexo_service import AnexoService

evento_controller = Blueprint("evento_api", __name__)
registrar_rotas_anexos(evento_controller, POLITICAS_ANEXO["evento"],
                      lambda: AnexoService(POLITICAS_ANEXO["evento"]))
