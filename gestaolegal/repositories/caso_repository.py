from typing import Any

from sqlalchemy import delete as sql_delete
from sqlalchemy import func, insert, select
from sqlalchemy import update as sql_update
from sqlalchemy.orm import Session

from gestaolegal.common import PaginatedResult
from gestaolegal.database.tables import atendidos, casos, casos_atendidos, usuarios
from gestaolegal.models.caso import Caso
from gestaolegal.repositories.repository import (
    com_sombra,
    filtro_unidade,
    BaseRepository,
    CountParams,
    SearchParams,
)
from gestaolegal.utils.dataclass_utils import from_dict


class CasoRepository(BaseRepository):
    session: Session

    def __init__(self):
        super().__init__()

    def find_by_id(self, id: int, unidade_id: int | list[int] | None = None) -> Caso | None:
        stmt = self.escopo(select(casos).where(casos.c.id == id), casos)
        if unidade_id is not None:
            stmt = stmt.where(filtro_unidade(casos.c.unidade_id, unidade_id))
        result = self.session.execute(stmt).one_or_none()
        return from_dict(Caso, dict(result._mapping)) if result else None

    def search(self, params: SearchParams) -> PaginatedResult[Caso]:
        stmt = self.escopo(
            select(casos, func.count().over().label("total_count")), casos
        )

        stmt = self._apply_where_clause(stmt, params.get("where"), casos)
        stmt = stmt.order_by(casos.c.data_criacao.desc())
        stmt = self._apply_pagination(stmt, params.get("page_params"))

        results = self.session.execute(stmt).all()
        total = results[0].total_count if results else 0

        items = [from_dict(Caso, dict(row._mapping)) for row in results]
        page_params = params.get("page_params")
        return PaginatedResult(
            items=items,
            total=total,
            page=page_params["page"] if page_params else 1,
            per_page=page_params["per_page"] if page_params else total,
        )

    def find_one(self, params: SearchParams) -> Caso | None:
        stmt = self.escopo(select(casos), casos)
        stmt = self._apply_where_clause(stmt, params.get("where"), casos)
        result = self.session.execute(stmt).one_or_none()
        return from_dict(Caso, dict(result._mapping)) if result else None

    def count(self, params: CountParams) -> int:
        stmt = self.escopo(select(func.count()).select_from(casos), casos)
        stmt = self._apply_where_clause(stmt, params.get("where"), casos)

        result = self.session.execute(stmt).scalar()
        return result or 0

    def create(self, data: dict[str, Any]) -> int:
        stmt = insert(casos).values(**self.valores(com_sombra(data)))
        result = self.session.execute(stmt)
        self.session.flush()
        return result.lastrowid

    def update(self, id: int, data: dict[str, Any]) -> None:
        stmt = self.escopo(sql_update(casos).where(casos.c.id == id), casos).values(
            **com_sombra(data)
        )
        self.session.execute(stmt)

    def delete(self, id: int) -> bool:
        stmt = self.escopo(sql_update(casos).where(casos.c.id == id), casos).values(
            status=False
        )
        result = self.session.execute(stmt)
        return result.rowcount > 0

    def link_atendidos(self, caso_id: int, atendido_ids: list[int]) -> None:
        stmt = self.escopo(
            sql_delete(casos_atendidos).where(casos_atendidos.c.id_caso == caso_id),
            casos_atendidos,
        )
        self.session.execute(stmt)

        for atendido_id in atendido_ids:
            stmt = insert(casos_atendidos).values(
                **self.valores({"id_caso": caso_id, "id_atendido": atendido_id})
            )
            self.session.execute(stmt)

    def get_atendido_ids_by_caso_id(self, caso_id: int) -> list[int]:
        stmt = self.escopo(
            select(casos_atendidos.c.id_atendido).where(
                casos_atendidos.c.id_caso == caso_id
            ),
            casos_atendidos,
        )
        results = self.session.execute(stmt).all()
        return [row.id_atendido for row in results]

    def find_caso_ids_by_atendido_id(self, atendido_id: int) -> list[int]:
        """IDs dos casos vinculados a um atendido/assistido específico."""
        stmt = (
            select(casos_atendidos.c.id_caso)
            .where(casos_atendidos.c.id_atendido == atendido_id)
            .distinct()
        )
        stmt = self.escopo(stmt, casos_atendidos)
        return [
            row[0] for row in self.session.execute(stmt).all() if row[0] is not None
        ]

    def find_ids_by_atendido_nome(self, nome: str) -> list[int]:
        """IDs dos casos cujos clientes (atendidos) têm nome contendo o termo
        buscado. Usado para permitir busca por nome de pessoa envolvida."""
        stmt = (
            select(casos_atendidos.c.id_caso)
            .join(atendidos, atendidos.c.id == casos_atendidos.c.id_atendido)
            .where(atendidos.c.nome.ilike(f"%{nome}%"))
            .distinct()
        )
        stmt = self.escopo(stmt, casos_atendidos, atendidos)
        return [
            row[0] for row in self.session.execute(stmt).all() if row[0] is not None
        ]

    def find_ids_by_estagiario_nome(self, nome: str) -> list[int]:
        """IDs dos casos cujo estagiário responsável tem nome contendo o termo."""
        stmt = (
            select(casos.c.id)
            .join(usuarios, usuarios.c.id == casos.c.id_estagiario)
            .where(usuarios.c.nome.ilike(f"%{nome}%"))
        )
        stmt = self.escopo(stmt, casos, usuarios)
        return [row[0] for row in self.session.execute(stmt).all()]
