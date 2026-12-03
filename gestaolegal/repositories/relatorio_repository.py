from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from gestaolegal.database.tables import (
    casos,
    dias_marcados_plantao,
    plantao,
    orientacao_juridica,
    registro_entrada,
    usuarios,
    usuarios_unidades,
)
from gestaolegal.models.caso import SITUACOES_EM_ANDAMENTO
from gestaolegal.repositories.repository import BaseRepository, filtro_unidade


class RelatorioRepository(BaseRepository):
    session: Session

    def __init__(self):
        super().__init__()

    def casos_cadastrados_por_area(
        self,
        inicio: datetime,
        fim: datetime,
        areas: list[str] | None,
        unidade_id: int | list[int] | None = None,
    ) -> list[dict]:
        stmt = (
            select(
                casos.c.area_direito.label("area_direito"),
                func.count().label("quantidade"),
            )
            .where(casos.c.status == True)  # noqa: E712
            .where(casos.c.data_criacao >= inicio)
            .where(casos.c.data_criacao < fim)
        )
        stmt = self.escopo(stmt, casos)
        if unidade_id is not None:
            stmt = stmt.where(filtro_unidade(casos.c.unidade_id, unidade_id))
        if areas:
            stmt = stmt.where(casos.c.area_direito.in_(areas))
        stmt = stmt.group_by(casos.c.area_direito).order_by(casos.c.area_direito.asc())

        results = self.session.execute(stmt).all()
        return [
            {"area_direito": row.area_direito, "quantidade": row.quantidade}
            for row in results
        ]

    def casos_por_status(
        self,
        inicio: datetime,
        fim: datetime,
        areas: list[str] | None,
        unidade_id: int | list[int] | None = None,
    ) -> list[dict]:
        stmt = (
            select(
                casos.c.situacao_deferimento.label("situacao_deferimento"),
                func.count().label("quantidade"),
            )
            .where(casos.c.status == True)  # noqa: E712
            .where(casos.c.data_criacao >= inicio)
            .where(casos.c.data_criacao < fim)
        )
        stmt = self.escopo(stmt, casos)
        if unidade_id is not None:
            stmt = stmt.where(filtro_unidade(casos.c.unidade_id, unidade_id))
        if areas:
            stmt = stmt.where(casos.c.area_direito.in_(areas))
        stmt = stmt.group_by(casos.c.situacao_deferimento).order_by(
            casos.c.situacao_deferimento.asc()
        )

        results = self.session.execute(stmt).all()
        return [
            {
                "situacao_deferimento": row.situacao_deferimento,
                "quantidade": row.quantidade,
            }
            for row in results
        ]

    def orientacoes_por_area(
        self,
        inicio: datetime,
        fim: datetime,
        areas: list[str] | None,
        unidade_id: int | list[int] | None = None,
    ) -> list[dict]:
        stmt = (
            select(
                orientacao_juridica.c.area_direito.label("area_direito"),
                func.count().label("quantidade"),
            )
            .where(orientacao_juridica.c.status == 1)
            .where(orientacao_juridica.c.data_criacao >= inicio)
            .where(orientacao_juridica.c.data_criacao < fim)
        )
        stmt = self.escopo(stmt, orientacao_juridica)
        if unidade_id is not None:
            stmt = stmt.where(filtro_unidade(orientacao_juridica.c.unidade_id, unidade_id))
        if areas:
            stmt = stmt.where(orientacao_juridica.c.area_direito.in_(areas))
        stmt = stmt.group_by(orientacao_juridica.c.area_direito).order_by(
            orientacao_juridica.c.area_direito.asc()
        )

        results = self.session.execute(stmt).all()
        return [
            {"area_direito": row.area_direito, "quantidade": row.quantidade}
            for row in results
        ]

    # --- dashboard --------------------------------------------------------------

    def casos_em_andamento(self, unidade_id: int | list[int]) -> list[dict]:
        colunas = (
            casos.c.id_estagiario,
            casos.c.id_orientador,
            casos.c.area_direito,
            casos.c.situacao_deferimento,
        )
        stmt = (
            select(*colunas, func.count().label("quantidade"))
            .where(casos.c.status.is_(True))
            .where(filtro_unidade(casos.c.unidade_id, unidade_id))
            .where(casos.c.situacao_deferimento.in_(SITUACOES_EM_ANDAMENTO))
            .group_by(*colunas)
        )
        stmt = self.escopo(stmt, casos)
        return [dict(row) for row in self.session.execute(stmt).mappings().all()]

    def usuarios_do_dashboard(
        self, unidade_id: int | list[int], ids: set[int]
    ) -> list[dict]:
        """Usuários vinculados à(s) unidade(s), mais os de `ids` (mesmo sem vínculo)."""
        # EXISTS, e não JOIN: no modo "todas", quem está nas duas unidades
        # apareceria duas vezes.
        vinculado = (
            select(usuarios_unidades.c.usuario_id)
            .where(
                usuarios_unidades.c.usuario_id == usuarios.c.id,
                filtro_unidade(usuarios_unidades.c.unidade_id, unidade_id),
                self.no_tenant(usuarios_unidades),
            )
            .exists()
        )
        stmt = (
            select(
                usuarios.c.id,
                usuarios.c.nome,
                usuarios.c.urole,
                usuarios.c.status,
                vinculado.label("vinculado"),
            )
            .where(or_(vinculado, usuarios.c.id.in_(ids)))
            .order_by(usuarios.c.nome.asc(), usuarios.c.id.asc())
        )
        stmt = self.escopo(stmt, usuarios)
        return [dict(row) for row in self.session.execute(stmt).mappings().all()]

    # --- horários de chegada e saída -----------------------------------------

    def presencas_no_periodo(
        self,
        inicio: datetime,
        fim: datetime,
        usuarios_ids: list[int] | None,
        unidade_id: int | list[int] | None = None,
    ) -> list[dict]:
        """Registros de ponto fechados cuja saída caiu no período."""
        stmt = (
            select(
                registro_entrada.c.id,
                registro_entrada.c.id_usuario,
                usuarios.c.nome,
                usuarios.c.urole,
                registro_entrada.c.data_entrada,
                registro_entrada.c.data_saida,
                registro_entrada.c.confirmacao,
            )
            .join(usuarios, usuarios.c.id == registro_entrada.c.id_usuario)
            .where(registro_entrada.c.status.is_(False))
            .where(registro_entrada.c.data_saida >= inicio)
            .where(registro_entrada.c.data_saida < fim)
        )
        stmt = self.escopo(stmt, registro_entrada, usuarios)
        if unidade_id is not None:
            stmt = stmt.where(filtro_unidade(registro_entrada.c.unidade_id, unidade_id))
        if usuarios_ids:
            stmt = stmt.where(registro_entrada.c.id_usuario.in_(usuarios_ids))
        stmt = stmt.order_by(registro_entrada.c.data_entrada.asc(), usuarios.c.nome.asc())
        return [dict(row) for row in self.session.execute(stmt).mappings().all()]

    def plantoes_no_periodo(
        self,
        inicio: datetime,
        fim: datetime,
        usuarios_ids: list[int] | None,
        unidade_id: int | list[int] | None = None,
    ) -> list[dict]:
        """Dias de plantão marcados (ativos) no período."""
        stmt = (
            select(
                dias_marcados_plantao.c.id,
                dias_marcados_plantao.c.id_usuario,
                usuarios.c.nome,
                usuarios.c.urole,
                dias_marcados_plantao.c.data_marcada,
                dias_marcados_plantao.c.confirmacao,
            )
            .join(usuarios, usuarios.c.id == dias_marcados_plantao.c.id_usuario)
            .where(dias_marcados_plantao.c.status.is_(True))
            .where(
                dias_marcados_plantao.c.plantao_id.in_(
                    self.escopo(
                        select(plantao.c.id).where(plantao.c.cancelado.is_(False)),
                        plantao,
                    )
                )
            )
            .where(dias_marcados_plantao.c.data_marcada >= inicio.date())
            .where(dias_marcados_plantao.c.data_marcada < fim.date())
        )
        stmt = self.escopo(stmt, dias_marcados_plantao, usuarios)
        if unidade_id is not None:
            stmt = stmt.where(filtro_unidade(dias_marcados_plantao.c.unidade_id, unidade_id))
        if usuarios_ids:
            stmt = stmt.where(dias_marcados_plantao.c.id_usuario.in_(usuarios_ids))
        stmt = stmt.order_by(
            dias_marcados_plantao.c.data_marcada.asc(), usuarios.c.nome.asc()
        )
        return [dict(row) for row in self.session.execute(stmt).mappings().all()]
