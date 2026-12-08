import logging
from datetime import date
from dataclasses import asdict
from typing import Any, cast

from flask import Blueprint, request

from gestaolegal.common import PageParams
from gestaolegal.exceptions import NotFoundException, ValidationException
from gestaolegal.models.user_input import UserCreateInput, UserUpdateInput
from gestaolegal.services.usuario_service import UsuarioService
from gestaolegal.utils import StringBool
from gestaolegal.utils.api_decorators import authenticated, authorized
from gestaolegal.utils.api_response import success_response
from gestaolegal.utils.request_context import RequestContext

logger = logging.getLogger(__name__)

user_controller = Blueprint("user", __name__)


@user_controller.route("/me", methods=["GET"])
@authenticated(unidade=False)
def get_me():
    current_user = RequestContext.get_current_user()
    # O NPJ vem do token; o usuário não o escolhe, só o vê no cabeçalho.
    return success_response(
        data={**asdict(current_user), "tenant": UsuarioService().tenant_atual()}
    )


@user_controller.route("/opcoes", methods=["GET"])
@authenticated(unidade=False)
def opcoes():
    """Usuários ativos (id, nome, urole) para seletores.

    Existe porque a listagem geral é restrita ao admin, mas qualquer usuário
    autenticado pode cadastrar caso ou lembrete e precisa escolher pessoas.
    """
    return success_response(data={"items": UsuarioService().opcoes()})


@user_controller.route("/responsaveis", methods=["GET"])
@authenticated(unidade=False)
def responsaveis():
    """Versão paginada de /opcoes para o seletor de responsável do evento."""
    page = max(request.args.get("page", default=1, type=int), 1)
    per_page = min(max(request.args.get("per_page", default=50, type=int), 1), 100)
    search = request.args.get("search", default="", type=str).strip()
    result = UsuarioService().responsaveis(
        search, PageParams(page=page, per_page=per_page)
    )
    return success_response(data=result.to_dict())


@user_controller.route("/", methods=["GET"])
@authorized("admin")
def get():
    page = max(request.args.get("page", default=1, type=int), 1)
    per_page = min(max(request.args.get("per_page", default=10, type=int), 1), 100)
    search = request.args.get("search", default="", type=str)
    funcao = request.args.get("funcao", default="all", type=str)
    show_inactive = request.args.get(
        "show_inactive", default=StringBool("false"), type=StringBool
    )
    # Filtro por unidade é opcional e o padrão é todos: um admin de BH precisa
    # achar quem ainda não tem vínculo para poder vinculá-lo.
    unidade = request.args.get("unidade", default=None, type=str)

    user_service = UsuarioService()
    result = user_service.search(
        page_params=PageParams(page=page, per_page=per_page),
        search=search,
        show_inactive=show_inactive.value,
        role=funcao,
        unidade=unidade,
    )

    return success_response(data=result.to_dict())


@user_controller.route("/<int:id>", methods=["GET"])
@authorized("admin")
def find_by_id(id: int):
    user_service = UsuarioService()
    user = user_service.find_by_id(id)
    if not user:
        raise NotFoundException(resource="User", resource_id=id)
    return success_response(data=asdict(user))


@user_controller.route("/", methods=["POST"])
@authorized("admin")
def create():
    current_user = RequestContext.get_current_user()
    user_service = UsuarioService()

    json_data = cast(dict[str, Any], request.get_json(force=True))
    user_input = UserCreateInput.model_validate(json_data)
    user = user_service.create(user_input, criado_por=cast(int, current_user.id))

    return success_response(
        data=asdict(user), message="Usuário criado com sucesso", status_code=201
    )


@user_controller.route("/<int:id>", methods=["PUT"])
@authorized("admin")
def update(id: int):
    current_user = RequestContext.get_current_user()
    user_service = UsuarioService()
    json_data = cast(dict[str, Any], request.get_json(force=True))
    user_input = UserUpdateInput.model_validate(json_data)

    user = user_service.update(id, user_input, current_user.id)

    return success_response(data=asdict(user), message="Usuário atualizado com sucesso")


_CAMPOS_SO_ADMIN = (
    "urole",
    "status",
    "email",
    "unidade_ids",
    "data_saida",
    "bolsista",
    "tipo_bolsa",
    "inicio_bolsa",
    "fim_bolsa",
    "matricula",
    "cert_atuacao_DAJ",
)


@user_controller.route("/me", methods=["PUT"])
@authenticated
def update_me():
    current_user = RequestContext.get_current_user()
    user_service = UsuarioService()
    json_data = cast(dict[str, Any], request.get_json(force=True))
    # Papel, unidades, e-mail de login e dados do vínculo são decisão do admin.
    for campo in _CAMPOS_SO_ADMIN:
        json_data.pop(campo, None)
    user_input = UserUpdateInput.model_validate(json_data)

    user = user_service.update(
        cast(int, current_user.id),
        user_input,
        current_user.id,
    )

    return success_response(data=asdict(user), message="Perfil atualizado com sucesso")


@user_controller.route("/<int:id>", methods=["DELETE"])
@authorized("admin")
def delete(id: int):
    user_service = UsuarioService()
    # Sem linha afetada, o usuário não existe neste NPJ: 404, e não um
    # "desativado com sucesso" que não desativou nada.
    # A data de desligamento é opcional: vem do modal de desativação.
    data_saida = None
    bruto = request.args.get("data_saida")
    if bruto:
        try:
            data_saida = date.fromisoformat(bruto)
        except ValueError:
            raise ValidationException("Data de desligamento inválida", field="data_saida")
    if not user_service.soft_delete(id, data_saida=data_saida):
        raise NotFoundException(resource="User", resource_id=id)

    return success_response(message="Usuário desativado com sucesso")


@user_controller.route("/<int:id>/reativar", methods=["POST"])
@authorized("admin")
def reactivate(id: int):
    UsuarioService().reactivate(id)
    return success_response(message="Usuário reativado com sucesso")


@user_controller.route("/<int:id>/password", methods=["PUT"])
@authenticated
def change_password(id: int):
    current_user = RequestContext.get_current_user()
    data = cast(dict[str, Any], request.get_json(force=True))
    current_password = data.get("currentPassword")
    new_password = data.get("newPassword")
    from_admin = data.get("fromAdmin", False)

    if not new_password:
        raise ValidationException("Nova senha é obrigatória", field="newPassword")

    is_admin = current_user.urole == "admin"
    is_own_profile = current_user.id == id

    if not is_admin and not is_own_profile:
        from gestaolegal.exceptions import ForbiddenException

        raise ForbiddenException("Sem permissão para alterar esta senha")

    # Nem o admin troca a própria senha sem a atual.
    is_admin_change = bool(is_admin and from_admin and not is_own_profile)
    if not is_admin_change and not current_password:
        raise ValidationException("Senha atual é obrigatória", field="currentPassword")

    user_service = UsuarioService()
    user_service.change_password(
        user_id=id,
        current_password=current_password,
        new_password=new_password,
        is_admin_change=is_admin_change,
    )

    return success_response(message="Senha alterada com sucesso")
