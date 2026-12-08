from typing import Any

from sqlalchemy import delete as sql_delete
from sqlalchemy import insert, select
from sqlalchemy import update as sql_update
from sqlalchemy.orm import Session

from gestaolegal.database.tables import arquivos_caso, arquivos_evento, eventos
from gestaolegal.models.arquivo_caso import ArquivoCaso
from gestaolegal.repositories.repository import BaseRepository
from gestaolegal.utils.dataclass_utils import from_dict


class ArquivoCasoRepository(BaseRepository):
    session: Session

    def __init__(self):
        super().__init__()

    def find_by_id(self, id: int) -> ArquivoCaso | None:
        stmt = self.escopo(select(arquivos_caso).where(arquivos_caso.c.id == id), arquivos_caso)
        result = self.session.execute(stmt).one_or_none()

        if not result:
            return None

        return from_dict(ArquivoCaso, dict(result._mapping))

    def find_by_caso_id(self, caso_id: int) -> list[ArquivoCaso]:
        stmt = self.escopo(
            select(arquivos_caso).where(arquivos_caso.c.id_caso == caso_id), arquivos_caso
        )
        results = self.session.execute(stmt.order_by(arquivos_caso.c.id)).all()

        return [from_dict(ArquivoCaso, dict(row._mapping)) for row in results]

    def anexos_de_eventos(self, caso_id: int) -> list[dict[str, Any]]:
        """Anexos dos eventos ativos do caso, do evento mais recente ao mais antigo."""
        stmt = self.escopo(
            select(
                arquivos_evento.c.id,
                arquivos_evento.c.id_evento,
                arquivos_evento.c.link_arquivo,
                arquivos_evento.c.indisponivel_origem,
                eventos.c.tipo.label("evento_tipo"),
                eventos.c.descricao.label("evento_descricao"),
                eventos.c.data_evento,
            )
            .join(
                eventos,
                (eventos.c.id == arquivos_evento.c.id_evento)
                & (eventos.c.tenant_id == arquivos_evento.c.tenant_id),
            )
            .where(eventos.c.id_caso == caso_id, eventos.c.status.is_(True)),
            arquivos_evento,
            eventos,
        ).order_by(eventos.c.data_evento.desc(), arquivos_evento.c.id)
        return [dict(row) for row in self.session.execute(stmt).mappings()]

    def create(self, data: dict[str, Any]) -> int:
        stmt = insert(arquivos_caso).values(**self.valores(data))
        result = self.session.execute(stmt)
        self.session.flush()
        return result.lastrowid

    def update(self, id: int, data: dict[str, Any]) -> None:
        stmt = self.escopo(
            sql_update(arquivos_caso).where(arquivos_caso.c.id == id), arquivos_caso
        ).values(**data)
        self.session.execute(stmt)

    def delete(self, id: int) -> bool:
        stmt = self.escopo(
            sql_delete(arquivos_caso).where(arquivos_caso.c.id == id), arquivos_caso
        )
        result = self.session.execute(stmt)
        return result.rowcount > 0
