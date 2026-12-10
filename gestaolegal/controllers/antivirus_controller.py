from flask import Blueprint, make_response
from gestaolegal.services.antivirus_service import status
from gestaolegal.utils.api_decorators import authenticated
from gestaolegal.utils.api_response import success_response

antivirus_controller = Blueprint("antivirus", __name__)


@antivirus_controller.route("/status", methods=["GET"])
@authenticated
def obter_status():
    response = make_response(success_response(data=status()))
    response.headers["Cache-Control"] = "no-store"
    return response
