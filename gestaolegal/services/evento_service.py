import logging
import os
from typing import Final, cast

from flask import current_app
from werkzeug.datastructures import FileStorage

from gestaolegal.common import PageParams, PaginatedResult
from gestaolegal.exceptions import (
    DatabaseException,
    FileOperationException,
    ForbiddenException,
    GestaoLegalException,
    NotFoundException,
    ValidationException,
)
from gestaolegal.models.caso import Caso
from gestaolegal.models.evento import Evento, ListEvento, ArquivoEvento
from gestaolegal.models.evento_input import EventoCreateInput, EventoUpdateInput
from gestaolegal.models.user import UserInfo, UsuarioResumo
from gestaolegal.services import private_file_storage
from gestaolegal.services.anexo_service import AnexoService, EXTENSOES_ANEXO
from gestaolegal.services.anexo_politicas import POLITICAS_ANEXO
from gestaolegal.services.notificacao_service import NotificacaoService
from gestaolegal.repositories.caso_repository import CasoRepository
from gestaolegal.repositories.djen_repository import DjenComunicacaoRepository
from gestaolegal.repositories.evento_repository import EventoRepository
from gestaolegal.repositories.user_repository import UserRepository
from gestaolegal.utils.request_context import RequestContext
from gestaolegal.services.referencias import exigir_existente
from gestaolegal.utils.tempo import agora_utc

logger = logging.getLogger(__name__)

EVENTO_CATEGORIA = "eventos"

# A mesma lista e validação do serviço genérico.
EXTENSOES_ANEXO_EVENTO: Final[frozenset[str]] = EXTENSOES_ANEXO


# Campos que vêm da publicação do DJEN e não mudam no evento (plano, §6).
CAMPOS_TRAVADOS_DJEN: Final[tuple[str, ...]] = ("tipo", "data_evento", "descricao", "id_caso")


def _max_arquivo_bytes() -> int:
    return int(current_app.config["MAX_CONTENT_LENGTH"])


class EventoService:
    repository: EventoRepository
    user_repository: UserRepository
    caso_repository: CasoRepository

    def __init__(self):
        self.repository = EventoRepository()
        self.anexos = AnexoService(POLITICAS_ANEXO["evento"])
        self.user_repository = UserRepository()
        self.caso_repository = CasoRepository()

    def _caso_da_unidade_ativa(self, caso_id: int) -> Caso | None:
        """O evento pertence à unidade do caso, não à do header.

        O caso é procurado nas unidades visíveis (a ativa, ou todas no modo
        "todas"); a agenda e os eventos seguem a unidade em que o caso foi aberto.
        """
        return self.caso_repository.find_by_id(
            caso_id, unidade_id=RequestContext.get_unidades_visiveis()
        )

    def _marcar_djen(self, eventos: list) -> None:
        """Selo de "cancelada" lido da publicação de origem (plano, §4)."""
        ids = {e.id_djen_comunicacao for e in eventos if e.id_djen_comunicacao}
        ativos = DjenComunicacaoRepository().ativos_por_ids(ids)
        for e in eventos:
            if e.id_djen_comunicacao:
                e.djen_ativa = ativos.get(e.id_djen_comunicacao, True)

    def find_by_id(self, id: int) -> Evento | None:
        logger.info(f"Finding evento by id: {id}")
        evento = self.repository.find_by_id(
            id, unidade_id=RequestContext.get_unidades_visiveis()
        )
        if evento:
            self._marcar_djen([evento])
            self._carregar_arquivos(evento)
            user_map = self.__get_user_map([evento])
            evento.usuario_responsavel = (
                user_map.get(evento.id_usuario_responsavel)
                if evento.id_usuario_responsavel
                else None
            )
            evento.criado_por = (
                user_map.get(evento.id_criado_por) if evento.id_criado_por else None
            )
            logger.info(f"Evento found with id: {id}")
        else:
            logger.warning(f"Evento not found with id: {id}")
        return evento

    def find_by_caso_id(
        self,
        caso_id: int,
        page_params: PageParams,
        tipo: str | None = None,
        origem: str | None = None,
    ) -> PaginatedResult[ListEvento]:
        logger.info(f"Finding eventos for caso id: {caso_id}, tipo: {tipo}")
        if not self._caso_da_unidade_ativa(caso_id):
            logger.warning(f"Caso {caso_id} is not in the active unidade")
            raise NotFoundException(resource="Caso", resource_id=caso_id)

        result = self.repository.find_by_caso_id_paginated(
            caso_id,
            page_params,
            tipo,
            unidade_id=RequestContext.get_unidades_visiveis(),
            origem=origem,
        )

        self._marcar_djen(result.items)
        user_map = self.__get_user_map(result.items)

        list_eventos: list[ListEvento] = []
        for evento in result.items:
            usuario_responsavel = (
                user_map.get(evento.id_usuario_responsavel)
                if evento.id_usuario_responsavel
                else None
            )
            criado_por = (
                user_map.get(evento.id_criado_por) if evento.id_criado_por else None
            )

            list_eventos.append(
                ListEvento(
                    id=cast(int, evento.id),
                    num_evento=evento.num_evento,
                    tipo=evento.tipo,
                    data_evento=evento.data_evento,
                    data_criacao=evento.data_criacao,
                    status=evento.status,
                    usuario_responsavel=usuario_responsavel.nome
                    if usuario_responsavel
                    else None,
                    criado_por=criado_por.nome if criado_por else None,
                    id_criado_por=evento.id_criado_por,
                    descricao=evento.descricao,
                    origem=evento.origem,
                    id_djen_comunicacao=evento.id_djen_comunicacao,
                    djen_ativa=evento.djen_ativa,
                )
            )

        return PaginatedResult(
            items=list_eventos,
            total=result.total,
            page=result.page,
            per_page=result.per_page,
        )

    def validate_evento_for_caso(self, evento_id: int, caso_id: int) -> Evento | None:
        logger.info(f"Validating evento {evento_id} for caso {caso_id}")
        if not self._caso_da_unidade_ativa(caso_id):
            logger.warning(f"Caso {caso_id} is not in the active unidade")
            return None

        evento = self.repository.find_by_id(
            evento_id, unidade_id=RequestContext.get_unidades_visiveis()
        )

        if not evento:
            logger.warning(f"Evento not found with id: {evento_id}")
            return None

        if evento.id_caso != caso_id:
            logger.warning(f"Evento {evento_id} does not belong to caso {caso_id}")
            return None

        self._marcar_djen([evento])
        self._carregar_arquivos(evento)
        user_map = self.__get_user_map([evento])
        if evento.id_usuario_responsavel:
            evento.usuario_responsavel = user_map.get(evento.id_usuario_responsavel)
        evento.criado_por = (
            user_map.get(evento.id_criado_por) if evento.id_criado_por else None
        )

        logger.info(f"Evento validated successfully with id: {evento_id}")
        return evento

    def _carregar_arquivos(self, evento: Evento) -> None:
        evento.arquivos = self.anexos.listar(evento.id) if evento.status else []

    def _salvar_arquivos(self, evento_id: int, caso_id: int,
                         arquivos: list[FileStorage], refs: list[str]) -> None:
        for arquivo in arquivos:
            anexo = self.anexos.upload_arquivo(evento_id, arquivo)
            refs.append(anexo.link_arquivo)

    def create(
        self, caso_id: int, evento_input: EventoCreateInput, criado_por_id: int,
        arquivo: FileStorage | None = None, arquivos: list[FileStorage] | None = None,
    ) -> Evento:
        caso = self._caso_da_unidade_ativa(caso_id)
        if not caso:
            raise NotFoundException(resource="Caso", resource_id=caso_id)
        exigir_existente("usuarios", evento_input.id_usuario_responsavel, "id_usuario_responsavel")
        uploads = list(arquivos or []) + ([arquivo] if arquivo else [])
        for file in uploads:
            self._validar_anexo(file)
        data = evento_input.model_dump()
        data.update(id_caso=caso_id, unidade_id=caso.unidade_id,
                    data_criacao=agora_utc(), id_criado_por=criado_por_id,
                    num_evento=self.repository.count_by_caso_id(caso_id) + 1)
        refs: list[str] = []
        try:
            evento_id = self.repository.create(data)
            self._salvar_arquivos(evento_id, caso_id, uploads, refs)
            created = self.find_by_id(evento_id)
            if not created:
                raise DatabaseException("Falha ao criar evento")
            NotificacaoService().evento_criado(created, criado_por_id)
            # Evento, anexos e notificação são confirmados juntos. Só depois
            # a resposta pode afirmar que os arquivos foram anexados.
            self.repository.session.commit()
            return created
        except Exception as error:
            self.repository.session.rollback()
            for ref in refs:
                self._remover_do_volume(ref, contexto="upload de evento revertido")
            if isinstance(error, GestaoLegalException):
                raise
            raise FileOperationException("Falha ao salvar evento e anexos", operation="upload") from error

    def update(
        self, evento_id: int, evento_input: EventoUpdateInput,
        arquivo: FileStorage | None = None, arquivos: list[FileStorage] | None = None,
    ) -> Evento | None:
        existing = self.repository.find_by_id(
            evento_id, unidade_id=RequestContext.get_unidade_ativa())
        if not existing or not existing.status:
            raise NotFoundException(resource="Evento", resource_id=evento_id)
        exigir_existente("usuarios", evento_input.id_usuario_responsavel, "id_usuario_responsavel")
        exigir_existente("casos", evento_input.id_caso, "id_caso")
        uploads = list(arquivos or []) + ([arquivo] if arquivo else [])
        for file in uploads:
            self._validar_anexo(file)
        data = evento_input.model_dump(exclude_none=True)
        if existing.origem == "djen":
            self._exigir_campos_djen_intactos(existing, data)
        refs: list[str] = []
        try:
            if data:
                self.repository.update(evento_id, data)
            # Adicionar arquivos nunca substitui os anexos já existentes.
            self._salvar_arquivos(evento_id, existing.id_caso, uploads, refs)
            updated = self.find_by_id(evento_id)
            self.repository.session.commit()
            return updated
        except Exception as error:
            self.repository.session.rollback()
            for ref in refs:
                self._remover_do_volume(ref, contexto="upload de evento revertido")
            if isinstance(error, GestaoLegalException):
                raise
            raise FileOperationException("Falha ao salvar evento e anexos", operation="upload") from error

    @staticmethod
    def _exigir_campos_djen_intactos(existing: Evento, data: dict) -> None:
        """Tipo, data, descrição e caso do evento do DJEN vêm da publicação.

        Mandar o mesmo valor (o formulário reenvia tudo) é aceito; mudar, não.
        Responsável e anexos continuam editáveis.
        """
        for campo in CAMPOS_TRAVADOS_DJEN:
            if campo in data and data[campo] != getattr(existing, campo):
                raise ValidationException(
                    "Este campo vem da publicação do DJEN e não pode ser alterado",
                    field=campo,
                )
            data.pop(campo, None)

    def _autorizar_exclusao(self, evento_id: int, caso_id: int, user: UserInfo) -> Evento:
        evento = self.validate_evento_for_caso(evento_id, caso_id)
        if not evento or not evento.status:
            raise NotFoundException(resource="Evento", resource_id=evento_id)
        if user.urole != "admin" and evento.id_criado_por != user.id:
            raise ForbiddenException("Apenas o administrador ou quem criou o evento pode excluí-lo ou remover anexos")
        return evento

    def delete(self, evento_id: int, caso_id: int, user: UserInfo) -> None:
        self._autorizar_exclusao(evento_id, caso_id, user)
        arquivos = self.anexos.arquivo_repository.do_dono("id_evento", evento_id)
        try:
            for arquivo in arquivos:
                self.anexos.arquivo_repository.delete(arquivo.id)
            self.repository.update(evento_id, {"status": False})
            self.repository.session.commit()
        except Exception:
            self.repository.session.rollback()
            raise
        for arquivo in arquivos:
            self._remover_do_volume(arquivo.link_arquivo, contexto="evento excluído")

    @staticmethod
    def _validar_anexo(file: FileStorage | None) -> None:
        if file is not None:
            AnexoService._validar_anexo(file)

    @staticmethod
    def _remover_do_volume(ref: str | None, contexto: str) -> None:
        """Limpeza **pós-commit**: falha aqui vira log de reconciliação.

        O banco já confirmou. Levantar exceção agora simularia um rollback que
        não existe — o que sobra é um órfão no volume, e órfão é problema de
        faxina, não de requisição.
        """
        if not ref:
            return
        try:
            private_file_storage.remove(EVENTO_CATEGORIA, ref)
        except Exception as e:
            logger.error(
                f"Reconciliação pendente: {contexto}, mas {EVENTO_CATEGORIA}/{ref} "
                f"continua no volume ({e})"
            )

    def __get_user_map(self, eventos: list[Evento]) -> dict[int, UsuarioResumo]:
        user_ids: set[int] = set()
        for evento in eventos:
            if evento.id_criado_por is not None:
                user_ids.add(evento.id_criado_por)
            if evento.id_usuario_responsavel:
                user_ids.add(evento.id_usuario_responsavel)

        users = self.user_repository.get_by_ids(list(user_ids))
        user_map: dict[int, UsuarioResumo] = {}
        for user in users:
            if user.id is None:
                continue
            user_map[user.id] = user.to_resumo()

        return user_map
