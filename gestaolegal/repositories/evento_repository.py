from typing import Any

from sqlalchemy import delete, func, insert, select
from sqlalchemy import update as sql_update
from sqlalchemy.orm import Session

from gestaolegal.common import PageParams, PaginatedResult
from gestaolegal.database.tables import eventos, arquivos_evento
from gestaolegal.models.evento import Evento
from gestaolegal.repositories.repository import (
    filtro_unidade,
    BaseRepository,
    CountParams,
    SearchParams,
)
from gestaolegal.utils.dataclass_utils import from_dict


class EventoRepository(BaseRepository):
    session: Session

    def __init__(self):
        super().__init__()

    def find_by_id(self, id: int, unidade_id: int | list[int] | None = None) -> Evento | None:
        stmt = self.escopo(select(eventos).where(eventos.c.id == id), eventos)
        if unidade_id is not None:
            stmt = stmt.where(filtro_unidade(eventos.c.unidade_id, unidade_id))
        result = self.session.execute(stmt).one_or_none()
        return from_dict(Evento, dict(result._mapping)) if result else None

    def listar_arquivos(self, evento_id: int) -> list[dict]:
        return [dict(row) for row in self.session.execute(
            self.escopo(
                select(arquivos_evento).where(arquivos_evento.c.id_evento == evento_id),
                arquivos_evento,
            ).order_by(arquivos_evento.c.id)
        ).mappings()]

    def adicionar_arquivo(self, evento_id: int, caso_id: int, ref: str) -> int:
        result = self.session.execute(insert(arquivos_evento).values(**self.valores(
            {"id_evento": evento_id, "id_caso": caso_id, "link_arquivo": ref})))
        return result.lastrowid

    def remover_arquivo(self, arquivo_id: int, evento_id: int) -> None:
        self.session.execute(self.escopo(delete(arquivos_evento).where(
            arquivos_evento.c.id == arquivo_id, arquivos_evento.c.id_evento == evento_id),
            arquivos_evento))

    def referencia_em_uso(self, ref: str) -> bool:
        return bool(self.session.execute(self.escopo(select(arquivos_evento.c.id).where(
            arquivos_evento.c.link_arquivo == ref), arquivos_evento).limit(1)).first() or
            self.session.execute(self.escopo(select(eventos.c.id).where(
                eventos.c.arquivo == ref), eventos).limit(1)).first())

    def find_by_caso_id(self, caso_id: int) -> list[Evento]:
        stmt = self.escopo(select(eventos).where(eventos.c.id_caso == caso_id), eventos)
        results = self.session.execute(stmt).all()
        return [from_dict(Evento, dict(row._mapping)) for row in results]

    def find_by_caso_id_paginated(
        self,
        caso_id: int,
        page_params: PageParams,
        tipo: str | None = None,
        unidade_id: int | list[int] | None = None,
        origem: str | None = None,
    ) -> PaginatedResult[Evento]:
        """Eventos ativos do caso, opcionalmente filtrados por tipo.

        Eventos excluídos (status=False) ficam fora da listagem, mas continuam
        acessíveis por id para preservar o histórico.
        """
        stmt = select(eventos, func.count().over().label("total_count"))
        stmt = stmt.where(eventos.c.id_caso == caso_id, eventos.c.status.is_(True))
        stmt = self.escopo(stmt, eventos)
        if unidade_id is not None:
            stmt = stmt.where(filtro_unidade(eventos.c.unidade_id, unidade_id))
        if tipo:
            stmt = stmt.where(eventos.c.tipo == tipo)
        if origem:
            stmt = stmt.where(eventos.c.origem == origem)
        stmt = stmt.order_by(eventos.c.data_evento.desc())
        stmt = self._apply_pagination(stmt, page_params)

        results = self.session.execute(stmt).all()
        total = results[0].total_count if results else 0

        items = [from_dict(Evento, dict(row._mapping)) for row in results]

        return PaginatedResult(
            items=items,
            total=total,
            page=page_params["page"],
            per_page=page_params["per_page"],
        )

    def search(self, params: SearchParams) -> PaginatedResult[Evento]:
        stmt = self.escopo(
            select(eventos, func.count().over().label("total_count")), eventos
        )

        stmt = self._apply_where_clause(stmt, params.get("where"), eventos)
        stmt = stmt.order_by(eventos.c.data_evento.desc())
        stmt = self._apply_pagination(stmt, params.get("page_params"))

        results = self.session.execute(stmt).all()
        total = results[0].total_count if results else 0

        items = [from_dict(Evento, dict(row._mapping)) for row in results]

        page_params = params.get("page_params")
        return PaginatedResult(
            items=items,
            total=total,
            page=page_params["page"] if page_params else 1,
            per_page=page_params["per_page"] if page_params else total,
        )

    def find_one(self, params: SearchParams) -> Evento | None:
        stmt = self.escopo(select(eventos), eventos)
        stmt = self._apply_where_clause(stmt, params.get("where"), eventos)
        result = self.session.execute(stmt).one_or_none()
        return from_dict(Evento, dict(result._mapping)) if result else None

    def count(self, params: CountParams) -> int:
        stmt = self.escopo(select(func.count()).select_from(eventos), eventos)
        stmt = self._apply_where_clause(stmt, params.get("where"), eventos)

        result = self.session.execute(stmt).scalar()
        return result or 0

    def create(self, data: dict[str, Any]) -> int:
        stmt = insert(eventos).values(**self.valores(data))
        result = self.session.execute(stmt)
        self.session.flush()
        return result.lastrowid

    def update(self, id: int, data: dict[str, Any]) -> None:
        stmt = self.escopo(
            sql_update(eventos).where(eventos.c.id == id), eventos
        ).values(**data)
        self.session.execute(stmt)

    def delete(self, id: int) -> bool:
        stmt = self.escopo(
            sql_update(eventos).where(eventos.c.id == id), eventos
        ).values(status=False)
        result = self.session.execute(stmt)
        return result.rowcount > 0

    def find_by_djen_comunicacao(self, comunicacao_id: int) -> Evento | None:
        stmt = self.escopo(
            select(eventos).where(eventos.c.id_djen_comunicacao == comunicacao_id), eventos
        )
        result = self.session.execute(stmt).one_or_none()
        return from_dict(Evento, dict(result._mapping)) if result else None

    def count_by_caso_id(self, caso_id: int) -> int:
        stmt = (
            select(func.count())
            .select_from(eventos)
            .where(eventos.c.id_caso == caso_id)
        )
        stmt = self.escopo(stmt, eventos)
        result = self.session.execute(stmt).scalar()
        return result or 0
