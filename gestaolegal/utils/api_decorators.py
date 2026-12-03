import logging
from functools import wraps
from typing import Callable, Literal, ParamSpec, overload

from flask import make_response, request
from flask.typing import ResponseReturnValue

from gestaolegal.models.user import UserInfo
from gestaolegal.exceptions import ForbiddenException, ValidationException
from gestaolegal.utils.jwt_auth import JWTAuth
from gestaolegal.utils.request_context import RequestContext

logger = logging.getLogger(__name__)

UserRole = Literal[
    "admin", "colab_proj", "orient", "estag_direito", "colab_ext", "prof"
]
P = ParamSpec("P")

UNIDADE_HEADER = "X-Unidade-Id"
# Valor do header que pede leitura em todas as unidades (ativas) do usuário.
TODAS_UNIDADES = "todas"


def _resolver_unidade_ativa(user: UserInfo) -> None:
    """Lê o X-Unidade-Id da requisição e o guarda no RequestContext.

    Levanta ValidationException (400) quando o header falta ou não é número, e
    ForbiddenException (403) quando o usuário não está vinculado à unidade. O
    valor "todas" vale para quem tem mais de uma unidade ativa.
    """
    header = request.headers.get(UNIDADE_HEADER)

    if not header:
        raise ValidationException("Unidade ativa não informada", field=UNIDADE_HEADER)

    if header == TODAS_UNIDADES:
        ativas = [unidade.id for unidade in user.unidades if unidade.ativa]
        if len(ativas) < 2:
            raise ForbiddenException("Você não tem acesso a mais de uma unidade")
        # Modo só de leitura: numa gravação nenhuma unidade fica visível, e o
        # service que tocar dado de unidade responde 400 pedindo uma unidade.
        leitura = request.method in ("GET", "HEAD")
        RequestContext.set_todas_unidades(ativas if leitura else [])
        return

    try:
        unidade_id = int(header)
    except ValueError:
        raise ValidationException("Unidade ativa não informada", field=UNIDADE_HEADER)

    if unidade_id not in {unidade.id for unidade in user.unidades}:
        raise ForbiddenException("Você não tem acesso à unidade informada")

    RequestContext.set_unidade_ativa(unidade_id)


@overload
def authenticated(
    func: Callable[P, ResponseReturnValue],
) -> Callable[P, ResponseReturnValue]: ...


@overload
def authenticated(
    *, unidade: bool
) -> Callable[[Callable[P, ResponseReturnValue]], Callable[P, ResponseReturnValue]]: ...


def authenticated(
    func: Callable[P, ResponseReturnValue] | None = None, *, unidade: bool = True
):
    """Exige token válido e, por padrão, o header X-Unidade-Id.

    Aceita os dois usos: `@authenticated` (exige unidade) e
    `@authenticated(unidade=False)`, para as rotas que existem antes de haver
    unidade ativa — `GET /user/me`, `/user/opcoes` e a listagem de unidades do
    seletor.
    """

    def decorator(
        func: Callable[P, ResponseReturnValue],
    ) -> Callable[P, ResponseReturnValue]:
        @wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> ResponseReturnValue:
            auth_header = request.headers.get("Authorization")

            if not auth_header:
                return make_response("Authorization token is missing", 401)

            try:
                token = auth_header.split(" ", maxsplit=1)[1]
            except IndexError:
                return make_response("Invalid authorization header format", 401)

            user: UserInfo | None = JWTAuth.get_user_from_token(token)

            if not user:
                return make_response("Invalid or expired token", 401)

            RequestContext.set_current_user(user)

            if unidade:
                _resolver_unidade_ativa(user)

            return func(*args, **kwargs)

        return wrapper

    if func is None:
        return decorator

    return decorator(func)


def authorized(
    *roles: UserRole,
) -> Callable[[Callable[P, ResponseReturnValue]], Callable[P, ResponseReturnValue]]:
    def decorator(
        func: Callable[P, ResponseReturnValue],
    ) -> Callable[P, ResponseReturnValue]:
        @authenticated
        @wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> ResponseReturnValue:
            user = RequestContext.get_current_user()

            if user.urole not in roles:
                raise ForbiddenException()

            return func(*args, **kwargs)

        return wrapper

    return decorator


def plataforma_admin(
    func: Callable[P, ResponseReturnValue],
) -> Callable[P, ResponseReturnValue]:
    """Exige token de administrador da plataforma (aud="plataforma").

    Token de NPJ é recusado com 401, como o `@authenticated` recusa o da
    plataforma. A conta precisa existir e estar ativa a cada requisição, para
    que desativar um administrador valha na hora.
    """

    @wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> ResponseReturnValue:
        from gestaolegal.services.plataforma_service import PlataformaService

        auth_header = request.headers.get("Authorization") or ""
        partes = auth_header.split(" ", maxsplit=1)
        if len(partes) != 2 or not partes[1]:
            return make_response("Authorization token is missing", 401)

        admin_id = JWTAuth.plataforma_admin_id(partes[1])
        if admin_id is None or not PlataformaService().admin_ativo(admin_id):
            return make_response("Invalid or expired token", 401)

        RequestContext.set_plataforma_admin(admin_id)
        return func(*args, **kwargs)

    return wrapper
