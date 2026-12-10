"""
Custom exceptions for the Gestão Legal application.

These exceptions provide a structured way to handle different types of errors
throughout the application, making error handling consistent and predictable.
"""

from typing import Any


class GestaoLegalException(Exception):
    """
    Base exception for all application errors.

    All custom exceptions should inherit from this class to allow
    for centralized exception handling.
    """

    def __init__(
        self,
        message: str,
        error_code: str | None = None,
        details: dict[str, Any] | None = None,
    ):
        self.message = message
        self.error_code = error_code or "GENERAL_ERROR"
        self.details = details or {}
        super().__init__(self.message)


class NotFoundException(GestaoLegalException):
    """
    Raised when a requested resource is not found.

    This should be used instead of returning None or False when a resource
    doesn't exist, allowing for proper 404 HTTP responses.

    Example:
        raise NotFoundException(resource="Caso", resource_id=123)
    """

    def __init__(self, resource: str, resource_id: int | str):
        super().__init__(
            message=f"{resource} não encontrado",
            error_code=f"{resource.upper()}_NOT_FOUND",
            details={"resource": resource, "id": resource_id},
        )


class ValidationException(GestaoLegalException):
    """
    Raised when input validation fails.

    This should be used for business logic validation errors,
    while Pydantic validation errors are handled separately.

    Example:
        raise ValidationException("Email já está em uso", field="email")
    """

    def __init__(self, message: str, field: str | None = None):
        details = {"field": field} if field else {}
        super().__init__(
            message=message, error_code="VALIDATION_ERROR", details=details
        )


class UnauthorizedException(GestaoLegalException):
    """
    Raised when a user is not authenticated.

    This should be used for authentication failures (invalid credentials, missing token, etc.)

    Example:
        raise UnauthorizedException("Token inválido ou expirado")
    """

    def __init__(self, message: str = "Não autenticado"):
        super().__init__(message=message, error_code="UNAUTHORIZED")


class ForbiddenException(GestaoLegalException):
    """
    Raised when a user is authenticated but not authorized to perform an action.

    This should be used for authorization failures (insufficient permissions, wrong role, etc.)

    Example:
        raise ForbiddenException("Apenas administradores podem executar esta ação")
    """

    def __init__(
        self,
        message: str = "Você não tem permissão para executar esta ação. Contate o administrador.",
    ):
        super().__init__(message=message, error_code="FORBIDDEN")


class ConflictException(GestaoLegalException):
    """O pedido colide com o estado atual e precisa de escolha do usuário (409).

    `details` leva o que o usuário precisa para escolher (ex.: candidatos)."""

    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(message=message, error_code="CONFLICT", details=details)


class BusinessLogicException(GestaoLegalException):
    """
    Raised when business logic rules are violated.

    This should be used for domain-specific errors that don't fit other categories.

    Example:
        raise BusinessLogicException(
            "Caso já foi deferido, não pode ser indeferido",
            error_code="CASO_ALREADY_DEFERRED"
        )
    """

    def __init__(self, message: str, error_code: str):
        super().__init__(message=message, error_code=error_code)


class FileOperationException(GestaoLegalException):
    """
    Raised when file operations fail.

    This should be used for file upload, download, or deletion errors.

    Example:
        raise FileOperationException("Arquivo não encontrado no servidor", operation="download")
    """

    def __init__(self, message: str, operation: str | None = None):
        details = {"operation": operation} if operation else {}
        super().__init__(
            message=message, error_code="FILE_OPERATION_ERROR", details=details
        )


class DatabaseException(GestaoLegalException):
    """
    Raised when database operations fail.

    This should be used for database-specific errors that need to be handled
    differently from general exceptions.

    Example:
        raise DatabaseException("Erro ao salvar no banco de dados")
    """

    def __init__(self, message: str = "Erro ao acessar o banco de dados"):
        super().__init__(message=message, error_code="DATABASE_ERROR")



class AntivirusException(GestaoLegalException):
    CODIGOS = {
        "detectado": "ARQUIVO_AMEACA_DETECTADA",
        "inconclusivo": "ARQUIVO_NAO_VERIFICAVEL",
        "indisponivel": "VERIFICACAO_INDISPONIVEL",
    }
    MENSAGENS = {
        "detectado": "O arquivo foi recusado porque a verificação de segurança detectou uma ameaça.",
        "inconclusivo": "Não foi possível verificar todo o conteúdo deste arquivo. Envie uma versão sem senha ou de menor complexidade, ou contate o suporte.",
        "indisponivel": "A verificação de segurança está temporariamente indisponível. O arquivo não foi enviado. Tente novamente mais tarde.",
    }

    def __init__(self, resultado, *, substituicao=False):
        resultado = resultado if resultado in self.CODIGOS else "indisponivel"
        self.status_code = 503 if resultado == "indisponivel" else 422
        message = self.MENSAGENS[resultado]
        if substituicao:
            message += " O arquivo original foi mantido."
        super().__init__(message, self.CODIGOS[resultado], {"field": "arquivo"})
