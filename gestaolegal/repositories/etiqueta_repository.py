from typing import Any

from sqlalchemy import delete as sql_delete
from sqlalchemy import func, insert, select
from sqlalchemy import update as sql_update
from sqlalchemy.exc import IntegrityError

from gestaolegal.database.tables import etiquetas, processo_etiquetas
from gestaolegal.exceptions import ValidationException
from gestaolegal.repositories.repository import BaseRepository

COLUNAS = (etiquetas.c.id, etiquetas.c.nome, etiquetas.c.cor)


class EtiquetaRepository(BaseRepository):
    """Catálogo de etiquetas do NPJ e vínculos com processos (tenant ativo)."""

    def listar(self) -> list[dict[str, Any]]:
        uso = self.escopo(
            select(
                processo_etiquetas.c.id_etiqueta, func.count().label("total")
            ).group_by(processo_etiquetas.c.id_etiqueta),
            processo_etiquetas,
        ).subquery()
        stmt = self.escopo(
            select(*COLUNAS, func.coalesce(uso.c.total, 0).label("total_processos"))
            .outerjoin(uso, uso.c.id_etiqueta == etiquetas.c.id)
            .order_by(etiquetas.c.nome_normalizado),
            etiquetas,
        )
        return [dict(r) for r in self.session.execute(stmt).mappings()]

    def find_by_id(self, id: int) -> dict[str, Any] | None:
        stmt = self.escopo(select(*COLUNAS).where(etiquetas.c.id == id), etiquetas)
        row = self.session.execute(stmt).mappings().one_or_none()
        return dict(row) if row else None

    def por_nome_normalizado(self, chave: str) -> dict[str, Any] | None:
        stmt = self.escopo(
            select(*COLUNAS).where(etiquetas.c.nome_normalizado == chave), etiquetas
        )
        row = self.session.execute(stmt).mappings().one_or_none()
        return dict(row) if row else None

    def _gravar(self, stmt) -> Any:
        # Corrida entre dois cadastros do mesmo nome: a unique do banco decide.
        # Sem savepoint (a guarda de tenant não aceita); criar e renomear não
        # gravam nada antes, então desfazer a transação não perde trabalho.
        try:
            result = self.session.execute(stmt)
            self.session.flush()
            return result
        except IntegrityError as erro:
            self.session.rollback()
            raise ValidationException(
                "Já existe uma etiqueta com esse nome.", field="nome"
            ) from erro

    def create(self, data: dict[str, Any]) -> int:
        return self._gravar(insert(etiquetas).values(**self.valores(data))).lastrowid

    def update(self, id: int, data: dict[str, Any]) -> None:
        self._gravar(
            self.escopo(
                sql_update(etiquetas).where(etiquetas.c.id == id), etiquetas
            ).values(**data)
        )

    def delete(self, ids: list[int]) -> None:
        self.session.execute(
            self.escopo(
                sql_delete(processo_etiquetas).where(
                    processo_etiquetas.c.id_etiqueta.in_(ids)
                ),
                processo_etiquetas,
            )
        )
        self.session.execute(
            self.escopo(sql_delete(etiquetas).where(etiquetas.c.id.in_(ids)), etiquetas)
        )

    def unir(self, destino: int, origens: list[int]) -> None:
        """Passa para `destino` os processos das origens e apaga as origens."""
        ja_tem = self.escopo(
            select(processo_etiquetas.c.id_processo).where(
                processo_etiquetas.c.id_etiqueta == destino
            ),
            processo_etiquetas,
        )
        ids_processos = (
            self.session.execute(
                self.escopo(
                    select(processo_etiquetas.c.id_processo)
                    .where(
                        processo_etiquetas.c.id_etiqueta.in_(origens),
                        processo_etiquetas.c.id_processo.not_in(ja_tem),
                    )
                    .distinct(),
                    processo_etiquetas,
                )
            )
            .scalars()
            .all()
        )
        for id_processo in ids_processos:
            self.session.execute(
                insert(processo_etiquetas).values(
                    **self.valores({"id_processo": id_processo, "id_etiqueta": destino})
                )
            )
        self.delete(origens)

    def dos_processos(self, ids_processos: list[int]) -> dict[int, list[dict[str, Any]]]:
        """{id do processo: [{id, nome, cor}]}, em ordem alfabética."""
        resultado: dict[int, list[dict[str, Any]]] = {pid: [] for pid in ids_processos}
        if not ids_processos:
            return resultado
        stmt = self.escopo(
            select(processo_etiquetas.c.id_processo, *COLUNAS)
            .join(
                etiquetas,
                (etiquetas.c.id == processo_etiquetas.c.id_etiqueta)
                & self.no_tenant(etiquetas),
            )
            .where(processo_etiquetas.c.id_processo.in_(ids_processos))
            .order_by(etiquetas.c.nome_normalizado),
            processo_etiquetas,
        )
        for row in self.session.execute(stmt).mappings():
            resultado[row["id_processo"]].append(
                {"id": row["id"], "nome": row["nome"], "cor": row["cor"]}
            )
        return resultado

    def definir_do_processo(self, id_processo: int, ids: set[int]) -> None:
        """Troca as etiquetas do processo pelas informadas."""
        self.session.execute(
            self.escopo(
                sql_delete(processo_etiquetas).where(
                    processo_etiquetas.c.id_processo == id_processo
                ),
                processo_etiquetas,
            )
        )
        for id_etiqueta in sorted(ids):
            self.session.execute(
                insert(processo_etiquetas).values(
                    **self.valores({"id_processo": id_processo, "id_etiqueta": id_etiqueta})
                )
            )
        self.session.flush()
