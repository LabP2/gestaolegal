import logging
import secrets
import string
from datetime import date
from typing import Any

import bcrypt
from dateutil import parser as date_parser

from gestaolegal.common import PageParams, PaginatedResult
from gestaolegal.config import Config
from gestaolegal.utils.cpf import cpf_valido, so_digitos
from gestaolegal.exceptions import (
    DatabaseException,
    NotFoundException,
    UnauthorizedException,
    ValidationException,
)
from gestaolegal.models.user import User, UserInfo
from gestaolegal.models.user_input import UserCreateInput, UserUpdateInput
from gestaolegal.repositories.endereco_repository import EnderecoRepository
from gestaolegal.repositories.repository import (
    ComplexWhereClause,
    SearchParams,
    WhereClause,
)
from gestaolegal.repositories.tenant_repository import TenantRepository
from gestaolegal.repositories.unidade_repository import UnidadeRepository
from gestaolegal.repositories.user_repository import UserRepository
from gestaolegal.utils.request_context import RequestContext, sem_tenant
from gestaolegal.utils.tempo import agora_utc, hoje_brasilia

logger = logging.getLogger(__name__)


class UsuarioService:
    repository: UserRepository
    endereco_repository: EnderecoRepository
    unidade_repository: UnidadeRepository

    def __init__(self):
        self.repository = UserRepository()
        self.endereco_repository = EnderecoRepository()
        self.unidade_repository = UnidadeRepository()

    def find_by_id(self, id: int) -> UserInfo | None:
        logger.info(f"Finding user by id: {id}")
        user = self.repository.find_by_id(id)
        if user:
            self.__load_endereco(user)
            self.__load_unidades(user)
            logger.info(f"User found with id: {id}")
        else:
            logger.warning(f"User not found with id: {id}")
        return User.to_info_optional(user)

    def find_by_email(self, email: str) -> UserInfo | None:
        logger.info(f"Finding user by email: {email}")
        user = self.repository.find_by_email(email)
        if user:
            self.__load_endereco(user)
            self.__load_unidades(user)
            logger.info(f"User found with email: {email}")
        else:
            logger.warning(f"User not found with email: {email}")
        return User.to_info_optional(user)

    def opcoes(self) -> list[dict[str, Any]]:
        """Lista enxuta de usuários ativos para seletores (caso, lembrete, relatório)."""
        return self.repository.opcoes_ativos()

    def responsaveis(
        self, search: str, page_params: PageParams
    ) -> PaginatedResult[dict[str, Any]]:
        """Quem pode ser responsável por evento: usuário ativo do tenant."""
        return self.repository.opcoes_ativos_paginado(search, page_params)

    def search(
        self,
        page_params: PageParams,
        search: str = "",
        role: str = "all",
        show_inactive: bool = False,
        unidade: str | None = None,
    ) -> PaginatedResult[UserInfo]:
        logger.info(
            f"Handling search request with params: page_params={page_params}, search='{search}', role='{role}', show_inactive={show_inactive}, unidade={unidade}"
        )
        clauses: list[WhereClause | ComplexWhereClause] = []

        if unidade == "ativa":
            # Filtro OPCIONAL: sem o parâmetro o admin segue vendo todo mundo.
            # A cláusula entra na consulta (e não em pós-processamento da
            # página) para o total da paginação acompanhar o filtro.
            usuario_ids = self.unidade_repository.usuarios_da_unidade(
                RequestContext.get_unidades_visiveis()
            )
            clauses.append(WhereClause(column="id", operator="in", value=usuario_ids))

        if not show_inactive:
            clauses.append(WhereClause(column="status", operator="==", value=True))

        if search:
            clauses.append(
                ComplexWhereClause(
                    operator="or",
                    clauses=[
                        WhereClause(column="nome", operator="ilike", value=f"%{search}%"),
                        WhereClause(column="email", operator="ilike", value=f"%{search}%"),
                    ],
                )
            )

        if role != "all":
            clauses.append(
                WhereClause(column="urole", operator="ilike", value=f"%{role}%")
            )

        where = None
        if len(clauses) > 1:
            where = ComplexWhereClause(clauses=clauses, operator="and")
        elif len(clauses) == 1:
            where = clauses[0]

        params = SearchParams(
            page_params=page_params,
            where=where,
        )

        logger.info(f"Performing search with processed params: {params}")
        result = self.repository.search(params=params)

        endereco_ids = [u.endereco_id for u in result.items if u.endereco_id]
        if endereco_ids:
            enderecos = self.endereco_repository.get_by_ids(endereco_ids)
            endereco_map = {e.id: e for e in enderecos}
            for user in result.items:
                if user.endereco_id:
                    user.endereco = endereco_map.get(user.endereco_id)

        logger.info(
            f"Returning result with {result.per_page} of total {result.total} found items"
        )

        user_infos: list[UserInfo] = [user.to_info() for user in result.items]

        return PaginatedResult(
            items=user_infos,
            total=result.total,
            page=result.page,
            per_page=result.per_page,
        )

    def tenant_por_email(self, email: str) -> int | None:
        """NPJ da conta com este e-mail, se existir e o NPJ estiver ativo.

        O e-mail é único na plataforma, então ele basta para achar o NPJ. É a
        única leitura de `usuarios` sem tenant no login.
        """
        with sem_tenant("login: localizar o NPJ pelo e-mail"):
            tenant_id = self.repository.tenant_por_email(email)
            if tenant_id is None or not TenantRepository().ativo(tenant_id):
                return None
        return tenant_id

    def entrar_no_tenant(self, tenant_id: int) -> bool:
        """Ativa o NPJ do token. False se o NPJ não existe ou está inativo."""
        with sem_tenant("autenticação: conferir se o NPJ do token está ativo"):
            if not TenantRepository().ativo(tenant_id):
                return False
        RequestContext.set_tenant(tenant_id)
        return True

    def tenant_atual(self) -> dict[str, str] | None:
        """Nome e sigla do NPJ da requisição, mostrados no cabeçalho do front."""
        return TenantRepository().identificacao(RequestContext.get_tenant())

    def email_em_uso(self, email: str, ignorar_id: int | None = None) -> bool:
        with sem_tenant("cadastro: e-mail é único na plataforma"):
            return self.repository.email_em_uso(email, ignorar_id)

    def _exigir_email_livre(self, email: str, ignorar_id: int | None = None) -> None:
        # Mensagem genérica: não revela se a conta existe neste ou em outro NPJ.
        if self.email_em_uso(email, ignorar_id):
            raise ValidationException("E-mail já está em uso", field="email")

    def _exigir_cpf(self, cpf: str, ignorar_id: int | None = None) -> None:
        """CPF com dígitos válidos e sem outro usuário do NPJ com ele."""
        if not cpf_valido(cpf):
            raise ValidationException("CPF inválido", field="cpf")
        existente = self.repository.id_por_cpf(so_digitos(cpf), ignorar_id)
        if existente:
            erro = ValidationException("Já existe um usuário com este CPF", field="cpf")
            erro.details["existente_id"] = existente
            raise erro

    def authenticate(self, email: str, senha: str) -> UserInfo | None:
        """Confere e-mail e senha e deixa ativo o NPJ da conta."""
        logger.info(f"Authenticating user with email: {email}")
        tenant_id = self.tenant_por_email(email)
        if tenant_id is None:
            logger.warning(f"Authentication failed: no active account for email: {email}")
            return None
        RequestContext.set_tenant(tenant_id)
        user = self.repository.find_by_email(email)
        if not user:
            logger.warning(f"Authentication failed: user not found for email: {email}")
            return None
        self.__load_endereco(user)
        self.__load_unidades(user)
        if self.check_password(user, senha):
            logger.info(f"Authentication successful for email: {email}")
            return user.to_info()
        logger.warning(f"Authentication failed: incorrect password for email: {email}")
        return None

    def check_password(self, user: User, senha: str) -> bool:
        return bcrypt.checkpw(senha.encode("utf-8"), user.senha.encode("utf-8"))

    def create(self, user_input: UserCreateInput, criado_por: int) -> UserInfo:
        logger.info(
            f"Creating user with email: {user_input.email}, role: {user_input.urole}, created by: {criado_por}"
        )
        user_data = user_input.model_dump()
        self._exigir_email_livre(user_data["email"])
        self._exigir_cpf(user_data["cpf"])

        unidade_ids = user_data.pop("unidade_ids")
        self.__validar_unidades(unidade_ids)

        endereco_data = self.__extract_endereco_data(user_data)
        endereco_id = self.endereco_repository.create(endereco_data)

        self.__parse_date_fields(user_data)

        user_data["endereco_id"] = endereco_id
        user_data["criadopor"] = criado_por
        user_data["modificadopor"] = criado_por
        user_data["modificado"] = agora_utc()
        user_data["criado"] = agora_utc()
        user_data["status"] = True

        password_length = 12
        alphabet = string.ascii_letters + string.digits
        random_password = "".join(
            secrets.choice(alphabet) for _ in range(password_length)
        )
        user_data["senha"] = bcrypt.hashpw(
            random_password.encode("utf-8"), bcrypt.gensalt()
        ).decode("utf-8")

        user_id = self.repository.create(user_data)
        self.unidade_repository.vincular(user_id, unidade_ids)
        user = self.find_by_id(user_id)
        if not user:
            logger.error(f"Failed to create user with email: {user_input.email}")
            raise DatabaseException("Falha ao criar usuário")
        logger.info(
            f"User created successfully with id: {user_id}, email: {user_input.email}"
        )
        return user

    def update(
        self,
        user_id: int,
        user_input: UserUpdateInput,
        modificado_por: int | None,
    ) -> UserInfo | None:
        logger.info(f"Updating user with id: {user_id}, modified by: {modificado_por}")
        existing = self.repository.find_by_id(user_id)
        if not existing:
            logger.error(f"Update failed: user not found with id: {user_id}")
            raise NotFoundException(resource="User", resource_id=user_id)

        user_data = user_input.model_dump(exclude_none=True)
        if "email" in user_data:
            self._exigir_email_livre(user_data["email"], ignorar_id=user_id)
        # Só o CPF que muda é conferido: cadastro antigo segue editável.
        if "cpf" in user_data and user_data["cpf"] != existing.cpf:
            self._exigir_cpf(user_data["cpf"], ignorar_id=user_id)

        unidade_ids: list[int] | None = user_data.pop("unidade_ids", None)
        if unidade_ids is not None:
            self.__validar_vinculo(user_id, unidade_ids, modificado_por)

        endereco_fields = [
            "logradouro",
            "numero",
            "complemento",
            "bairro",
            "cep",
            "cidade",
            "estado",
        ]
        endereco_data = {k: user_data.pop(k) for k in endereco_fields if k in user_data}

        if endereco_data and existing.endereco_id:
            self.endereco_repository.update(existing.endereco_id, endereco_data)

        self.__parse_date_fields(user_data)

        user_data["modificadopor"] = modificado_por
        user_data["modificado"] = agora_utc()

        self.repository.update(user_id, user_data)
        if unidade_ids is not None:
            self.unidade_repository.vincular(user_id, unidade_ids)
        logger.info(f"User updated successfully with id: {user_id}")
        return self.find_by_id(user_id)

    def soft_delete(self, user_id: int, data_saida: date | None = None) -> bool:
        logger.info(f"Soft deleting user with id: {user_id}")
        result = self.repository.delete(user_id, data_saida=data_saida)
        if result:
            logger.info(f"User soft deleted successfully with id: {user_id}")
        else:
            logger.warning(f"Soft delete failed for user with id: {user_id}")
        return result

    def reactivate(self, user_id: int) -> None:
        logger.info(f"Reactivating user with id: {user_id}")
        if not self.repository.reactivate(user_id):
            raise NotFoundException(resource="User", resource_id=user_id)

    def change_password(
        self,
        user_id: int,
        current_password: str | None,
        new_password: str,
        is_admin_change: bool = False,
    ) -> UserInfo | None:
        logger.info(
            f"Changing password for user id: {user_id}, is_admin_change: {is_admin_change}"
        )
        user = self.repository.find_by_id(user_id)
        if not user:
            logger.error(f"Password change failed: user not found with id: {user_id}")
            raise NotFoundException(resource="User", resource_id=user_id)

        if len(new_password or "") < Config.PASSWORD_MIN_LENGTH:
            raise ValidationException(
                f"A senha deve ter pelo menos {Config.PASSWORD_MIN_LENGTH} caracteres",
                field="newPassword",
            )

        if not is_admin_change:
            if not current_password or not self.check_password(user, current_password):
                logger.warning(
                    f"Password change failed: incorrect current password for user id: {user_id}"
                )
                raise UnauthorizedException("Senha atual incorreta")

        hashed_password = bcrypt.hashpw(
            new_password.encode("utf-8"), bcrypt.gensalt()
        ).decode("utf-8")

        password_data = {
            "senha": hashed_password,
            "modificado": agora_utc(),
        }

        self.repository.update(user_id, password_data)
        logger.info(f"Password changed successfully for user id: {user_id}")
        return self.find_by_id(user_id)

    def __validar_unidades(self, unidade_ids: list[int]) -> None:
        """Recusa unidade inexistente antes do insert.

        Sem a checagem a FK de `usuarios_unidades` estouraria como
        IntegrityError (500) em vez de 400.
        """
        for unidade_id in unidade_ids:
            if not self.unidade_repository.find_by_id(unidade_id):
                raise ValidationException(
                    f"Unidade {unidade_id} não encontrada", field="unidade_ids"
                )

    def __validar_vinculo(
        self, user_id: int, unidade_ids: list[int], modificado_por: int | None
    ) -> None:
        if not unidade_ids:
            if modificado_por == user_id:
                raise ValidationException(
                    "Você não pode remover sua última unidade", field="unidade_ids"
                )
            raise ValidationException(
                "Usuário precisa estar vinculado a pelo menos uma unidade",
                field="unidade_ids",
            )
        self.__validar_unidades(unidade_ids)

    def __extract_endereco_data(self, user_data: dict[str, Any]):
        return {
            "logradouro": user_data.pop("logradouro"),
            "numero": user_data.pop("numero"),
            "cidade": user_data.pop("cidade"),
            "estado": user_data.pop("estado"),
            "complemento": user_data.pop("complemento"),
            "bairro": user_data.pop("bairro"),
            "cep": user_data.pop("cep"),
        }

    def __parse_date_fields(self, user_data: dict[str, Any]) -> None:
        date_fields = ["nascimento", "data_entrada", "data_saida"]
        for field in date_fields:
            if field in user_data and isinstance(user_data[field], str):
                try:
                    parsed = date_parser.parse(user_data[field])
                    user_data[field] = parsed.date()
                except (ValueError, AttributeError, TypeError) as e:
                    logger.warning(
                        f"Could not parse date field {field}: {user_data[field]}, error: {e}"
                    )

        datetime_fields = ["inicio_bolsa", "fim_bolsa"]
        for field in datetime_fields:
            if field in user_data and isinstance(user_data[field], str):
                try:
                    user_data[field] = date_parser.parse(user_data[field])
                except (ValueError, AttributeError, TypeError) as e:
                    logger.warning(
                        f"Could not parse datetime field {field}: {user_data[field]}, error: {e}"
                    )

    def __load_endereco(self, user: User) -> None:
        if user.endereco_id:
            user.endereco = self.endereco_repository.find_by_id(user.endereco_id)

    def __load_unidades(self, user: User) -> None:
        """Carrega as unidades do usuário em uma única consulta.

        `JWTAuth.get_user_from_token` recarrega o usuário a cada requisição;
        `unidades_do_usuario` resolve o vínculo com JOIN para não virar N+1.
        """
        if user.id:
            user.unidades = self.unidade_repository.unidades_do_usuario(user.id)

    def create_admin(self, email: str, nome: str, unidade_id: int) -> UserInfo:
        """Primeiro admin de um NPJ recém-criado pela plataforma (plano §6.3).

        Roda dentro do tenant novo, que ainda não tem usuários: a conta é
        vinculada à unidade inicial e registra a si mesma como autora. A senha
        é aleatória e ninguém a conhece; o admin define a dele pelo link de
        primeiro acesso que a plataforma gera.
        """
        logger.info(f"Criando o primeiro admin do NPJ: {email}")
        self._exigir_email_livre(email)

        endereco_id = self.endereco_repository.create(
            {
                "logradouro": "N/A",
                "numero": "S/N",
                "complemento": None,
                "bairro": "N/A",
                "cep": "00000-000",
                "cidade": "N/A",
                "estado": "N/A",
            }
        )

        senha_aleatoria = secrets.token_urlsafe(32)
        hashed_password = bcrypt.hashpw(
            senha_aleatoria.encode("utf-8"), bcrypt.gensalt()
        ).decode("utf-8")

        agora = agora_utc()
        user_data = {
            "email": email,
            "senha": hashed_password,
            "urole": "admin",
            "nome": nome,
            "sexo": "N/A",
            "rg": "N/A",
            "cpf": "000.000.000-00",
            "profissao": "Administrador",
            "estado_civil": "N/A",
            "nascimento": hoje_brasilia(),
            "telefone": None,
            "celular": "N/A",
            "oab": None,
            "obs": "Primeiro admin, criado pela plataforma",
            "data_entrada": hoje_brasilia(),
            "data_saida": None,
            "matricula": "ADMIN",
            "bolsista": False,
            "tipo_bolsa": None,
            "horario_atendimento": None,
            "suplente": None,
            "ferias": None,
            "cert_atuacao_DAJ": "N/A",
            "inicio_bolsa": None,
            "fim_bolsa": None,
            "endereco_id": endereco_id,
            "status": True,
            "criado": agora,
            # Ainda não há usuário no NPJ para ser o autor: a conta se registra
            # como autora logo abaixo, como o seed faz com o primeiro admin.
            "criadopor": 0,
            "modificadopor": 0,
            "modificado": agora,
        }

        user_id = self.repository.create(user_data)
        self.repository.update(user_id, {"criadopor": user_id, "modificadopor": user_id})
        self.unidade_repository.vincular(user_id, [unidade_id])
        user = self.find_by_id(user_id)
        if not user:
            logger.error(f"Failed to create admin user with email: {email}")
            raise DatabaseException("Falha ao criar usuário admin")

        logger.info(f"Admin user created successfully with id: {user_id}")
        return user
