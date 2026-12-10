from typing import Any

from sqlalchemy import delete as sql_delete
from sqlalchemy import func, insert, select
from sqlalchemy import update as sql_update
from sqlalchemy.orm import Session

from gestaolegal.database.tables import arquivos_caso, arquivos_evento, eventos, pastas_caso, metadata, DONOS_ANEXOS
from gestaolegal.models.arquivo_caso import ArquivoCaso, PastaCaso
from gestaolegal.repositories.repository import BaseRepository
from gestaolegal.utils.dataclass_utils import from_dict


class AnexoRepository(BaseRepository):
    session: Session

    def __init__(self):
        super().__init__()

    def find_by_id(self, id: int) -> ArquivoCaso | None:
        stmt = self.escopo(select(arquivos_caso).where(arquivos_caso.c.id == id), arquivos_caso)
        result = self.session.execute(stmt).one_or_none()

        if not result:
            return None

        return from_dict(ArquivoCaso, dict(result._mapping))

    def do_dono(self, coluna: str, dono_id: int) -> list[ArquivoCaso]:
        stmt = self.escopo(
            select(arquivos_caso).where(arquivos_caso.c[coluna] == dono_id), arquivos_caso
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
                arquivos_evento.c.nome,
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

    # --- Pastas (um nível só) ---------------------------------------------

    def pastas_do_dono(self, coluna: str, dono_id: int) -> list[PastaCaso]:
        stmt = self.escopo(
            select(pastas_caso).where(pastas_caso.c[coluna] == dono_id), pastas_caso
        ).order_by(pastas_caso.c.id)
        return [from_dict(PastaCaso, dict(r._mapping)) for r in self.session.execute(stmt)]

    def travar_pastas(self, coluna: str, dono_id: int) -> list[PastaCaso]:
        # A trava no dono serializa também a criação da primeira pasta.
        dono = metadata.tables[DONOS_ANEXOS[coluna.removeprefix("id_")]]
        self.session.execute(self.escopo(select(dono.c.id).where(
            dono.c.id == dono_id), dono).with_for_update()).all()
        stmt = self.escopo(select(pastas_caso).where(
            pastas_caso.c[coluna] == dono_id), pastas_caso).order_by(pastas_caso.c.id).with_for_update()
        return [from_dict(PastaCaso, dict(r._mapping)) for r in self.session.execute(stmt)]

    def mover_pasta(self, id: int, pai: int | None) -> None:
        self.session.execute(self.escopo(sql_update(pastas_caso).where(
            pastas_caso.c.id == id), pastas_caso).values(id_pasta_pai=pai))

    def pasta(self, id: int) -> PastaCaso | None:
        stmt = self.escopo(select(pastas_caso).where(pastas_caso.c.id == id), pastas_caso)
        row = self.session.execute(stmt).one_or_none()
        return from_dict(PastaCaso, dict(row._mapping)) if row else None

    def criar_pasta(self, data: dict[str, Any]) -> int:
        result = self.session.execute(insert(pastas_caso).values(**self.valores(data)))
        self.session.flush()
        return result.lastrowid

    def renomear_pasta(self, id: int, nome: str) -> None:
        stmt = self.escopo(
            sql_update(pastas_caso).where(pastas_caso.c.id == id), pastas_caso
        ).values(nome=nome)
        self.session.execute(stmt)

    def excluir_pasta(self, id: int) -> None:
        stmt = self.escopo(sql_delete(pastas_caso).where(pastas_caso.c.id == id), pastas_caso)
        self.session.execute(stmt)

    def arquivos_na_pasta(self, id: int) -> int:
        stmt = self.escopo(
            select(func.count()).select_from(arquivos_caso).where(arquivos_caso.c.id_pasta == id),
            arquivos_caso,
        )
        return int(self.session.execute(stmt).scalar() or 0)

    def find_by_caso_id(self, caso_id: int) -> list[ArquivoCaso]:
        return self.do_dono("id_caso", caso_id)

    def pastas_do_caso(self, caso_id: int) -> list[PastaCaso]:
        return self.pastas_do_dono("id_caso", caso_id)
