import hashlib
import logging
import secrets
from datetime import timedelta

from gestaolegal.config import Config
from gestaolegal.database.session import get_session, transaction
from gestaolegal.exceptions import ValidationException
from gestaolegal.models.user import UserInfo
from gestaolegal.repositories.password_reset_repository import PasswordResetRepository
from gestaolegal.repositories.user_repository import UserRepository
from gestaolegal.repositories.tenant_repository import TenantRepository
from gestaolegal.services.usuario_service import UsuarioService
from gestaolegal.utils.mail_service import enviar_link_recuperacao
from gestaolegal.utils.request_context import RequestContext, sem_tenant
from gestaolegal.utils.tempo import agora_utc

logger = logging.getLogger(__name__)

MSG_LINK_INVALIDO = "Link inválido ou expirado. Peça um novo link para redefinir a sua senha."

# Validade do link de primeiro acesso do admin de um NPJ novo. É maior que a do
# "esqueci a senha" porque o link é repassado à mão pela plataforma (D10).
PRIMEIRO_ACESSO_TTL = timedelta(days=3)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class PasswordResetService:
    """Recuperação de senha por e-mail ("esqueci minha senha" da v2).

    O usuário pede o link, recebe um token opaco por e-mail e escolhe a senha
    nova. O token vale por tempo limitado e só pode ser usado uma vez. Nenhuma
    operação revela se um e-mail está cadastrado.
    """

    def __init__(self):
        self.repository = PasswordResetRepository()
        self.user_repository = UserRepository()
        self.usuario_service = UsuarioService()

    def solicitar(self, email: str) -> None:
        """Emite e envia o link. Silencioso quando não há a quem enviar.

        Conta inexistente, conta desativada e excesso de pedidos seguem o
        mesmo caminho: registra em log e não faz nada. Quem chamou responde a
        mesma mensagem em todos os casos.
        """
        # Quem pede a recuperação ainda não tem NPJ: ele sai do e-mail.
        tenant_id = self.usuario_service.tenant_por_email(email)
        if tenant_id is None:
            logger.info(f"Recuperação de senha pedida para e-mail sem conta: {email}")
            return
        RequestContext.set_tenant(tenant_id)
        usuario = self.user_repository.find_by_email(email)
        if not usuario or not usuario.id:
            logger.info(f"Recuperação de senha pedida para e-mail sem conta: {email}")
            return
        if not usuario.status:
            logger.info(f"Recuperação de senha pedida para conta desativada: {email}")
            return

        janela = agora_utc() - timedelta(
            minutes=Config.PASSWORD_RESET_JANELA_MINUTES
        )
        token = secrets.token_urlsafe(32)
        with transaction():
            recentes = self.repository.contar_desde(usuario.id, janela)
            if recentes >= Config.PASSWORD_RESET_MAX_PEDIDOS:
                logger.warning(
                    f"Recuperação de senha barrada por excesso de pedidos: {email}"
                )
                return
            # Um pedido novo invalida os anteriores: só o último link funciona.
            self.repository.invalidate_for_user(usuario.id)
            self.repository.create(
                usuario.id,
                _hash(token),
                agora_utc()
                + timedelta(minutes=Config.PASSWORD_RESET_TOKEN_TTL_MINUTES),
            )

        npj = TenantRepository().identificacao(tenant_id)
        # Dentro de uma requisição o commit só viria no teardown: confirma
        # antes, para o link valer e o SMTP lento não segurar a conexão.
        get_session().commit()
        url = f"{Config.FRONTEND_URL}/redefinir-senha/{token}"
        enviar_link_recuperacao(
            usuario.email, usuario.nome, url, (npj["sigla"], npj["nome"]) if npj else None
        )

    def emitir_primeiro_acesso(self, usuario_id: int) -> str:
        """Link de definição de senha para uma conta recém-criada.

        Usa o tenant ativo e a mesma tabela do "esqueci a senha", então a tela
        `/redefinir-senha` serve aos dois casos. Não envia e-mail: quem chama
        mostra o link (plano §6.3).
        """
        token = secrets.token_urlsafe(32)
        self.repository.invalidate_for_user(usuario_id)
        self.repository.create(
            usuario_id, _hash(token), agora_utc() + PRIMEIRO_ACESSO_TTL
        )
        return f"{Config.FRONTEND_URL}/redefinir-senha/{token}"

    def _registro_valido(self, token: str):
        """Token válido, com o NPJ dele já ativo. None se o link não vale."""
        with sem_tenant("recuperação de senha: localizar o token"):
            registro = self.repository.find_valid_by_hash(_hash(token))
            if registro is not None and not TenantRepository().ativo(registro.tenant_id):
                return None
        if registro is None or registro.tenant_id is None:
            return None
        RequestContext.set_tenant(registro.tenant_id)
        return registro

    def validar(self, token: str) -> UserInfo:
        registro = self._registro_valido(token)
        if not registro:
            raise ValidationException(MSG_LINK_INVALIDO)
        usuario = self.usuario_service.find_by_id(registro.usuario_id)
        if not usuario or not usuario.status:
            raise ValidationException(MSG_LINK_INVALIDO)
        return usuario

    def redefinir(self, token: str, nova_senha: str) -> None:
        if len(nova_senha or "") < Config.PASSWORD_MIN_LENGTH:
            raise ValidationException(
                f"A senha deve ter pelo menos {Config.PASSWORD_MIN_LENGTH} caracteres",
                field="password",
            )

        registro = self._registro_valido(token)
        if not registro or not registro.id:
            raise ValidationException(MSG_LINK_INVALIDO)

        usuario = self.usuario_service.find_by_id(registro.usuario_id)
        if not usuario or not usuario.status:
            raise ValidationException(MSG_LINK_INVALIDO)

        with transaction():
            self.usuario_service.change_password(
                registro.usuario_id,
                current_password=None,
                new_password=nova_senha,
                is_admin_change=True,
            )
            self.repository.mark_used(registro.id)

        logger.info(f"Senha redefinida por link de recuperação: usuário {usuario.id}")
