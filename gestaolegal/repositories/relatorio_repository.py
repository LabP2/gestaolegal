from collections.abc import Iterator
from datetime import datetime

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from gestaolegal.database.tables import (
    assistidos,
    assistidos_pessoa_juridica,
    atendido_xOrientacaoJuridica,
    atendidos,
    casos,
    casos_atendidos,
    processos,
    dias_marcados_plantao,
    plantao,
    orientacao_juridica,
    registro_entrada,
    unidades,
    usuarios,
    usuarios_unidades,
)
from gestaolegal.models.caso import SITUACOES_EM_ANDAMENTO
from gestaolegal.repositories.repository import BaseRepository, filtro_unidade


# Caracteres do começo da descrição lidos com cada caso (onde fica a marca do caso importado).
CORTE_DESCRICAO = 400
# Descrições completas lidas por vez: o campo aceita até 16 MB.
LOTE_DESCRICOES = 20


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

    def casos_relacao(
        self,
        inicio: datetime,
        fim: datetime,
        areas: list[str] | None,
        unidade_id: int | list[int],
    ) -> tuple[list[dict], list[dict], list[dict]]:
        """Casos do período, com assistidos e processos em duas consultas a mais (sem N+1)."""

        def filtrados(*colunas):
            stmt = (
                select(*colunas)
                .where(casos.c.status.is_(True))
                .where(casos.c.data_criacao >= inicio)
                .where(casos.c.data_criacao < fim)
                .where(filtro_unidade(casos.c.unidade_id, unidade_id))
            )
            if areas:
                stmt = stmt.where(casos.c.area_direito.in_(areas))
            return self.escopo(stmt, casos)

        orientador = usuarios.alias("orientador")
        estagiario = usuarios.alias("estagiario")
        stmt = (
            filtrados(
                casos.c.id,
                func.substr(casos.c.descricao, 1, CORTE_DESCRICAO).label("inicio_descricao"),
                casos.c.situacao_deferimento,
                unidades.c.nome.label("unidade"),
                orientador.c.nome.label("orientador"),
                estagiario.c.nome.label("estagiario"),
            )
            .join(unidades, and_(unidades.c.id == casos.c.unidade_id, self.no_tenant(unidades)))
            .outerjoin(
                orientador,
                and_(orientador.c.id == casos.c.id_orientador, self.no_tenant(orientador)),
            )
            .outerjoin(
                estagiario,
                and_(estagiario.c.id == casos.c.id_estagiario, self.no_tenant(estagiario)),
            )
            .order_by(casos.c.id.asc())
        )
        ids = filtrados(casos.c.id)
        assistidos = self.escopo(
            select(casos_atendidos.c.id_caso, atendidos.c.nome)
            .join(atendidos, atendidos.c.id == casos_atendidos.c.id_atendido)
            .where(casos_atendidos.c.id_caso.in_(ids))
            .order_by(atendidos.c.nome.asc()),
            casos_atendidos,
            atendidos,
        )
        vinculados = self.escopo(
            select(processos.c.id_caso, processos.c.numero)
            .where(processos.c.id_caso.in_(ids))
            .where(processos.c.status.is_(True))
            .order_by(processos.c.numero.asc()),
            processos,
        )
        return tuple(
            [dict(row) for row in self.session.execute(q).mappings().all()]
            for q in (stmt, assistidos, vinculados)
        )

    def descricoes(self, ids: list[int]) -> Iterator[tuple[int, str]]:
        """Descrição completa dos casos `ids`, em lotes pequenos para limitar a memória."""
        for i in range(0, len(ids), LOTE_DESCRICOES):
            stmt = self.escopo(
                select(casos.c.id, casos.c.descricao).where(
                    casos.c.id.in_(ids[i : i + LOTE_DESCRICOES])
                ),
                casos,
            )
            yield from self.session.execute(stmt).tuples()

    # --- dashboard --------------------------------------------------------------

    def casos_em_andamento(self, unidade_id: int | list[int]) -> list[dict]:
        colunas = (
            casos.c.id_estagiario,
            casos.c.id_orientador,
            casos.c.id_colaborador,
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

    # --- indicadores ------------------------------------------------------------
    # Devolvem linhas cruas do período; a agregação é feita no service.
    # shortcut: agrega em Python (milhares de linhas por ano na DAJ); se o volume
    # crescer, trocar por GROUP BY no banco.

    def _registros_stmt(self, metrica: str, recorte):
        """`recorte`: `Recorte` do service (período, unidades, área, pessoa)."""
        if metrica == "casos":
            tabela = casos
            stmt = select(
                casos.c.id,
                casos.c.data_criacao,
                casos.c.area_direito,
                casos.c.sub_area,
                casos.c.situacao_deferimento,
                casos.c.unidade_id,
            ).where(casos.c.status.is_(True))
            for coluna, valor in recorte.pessoas.items():
                stmt = stmt.where(casos.c[coluna] == valor)
        else:
            tabela = orientacao_juridica
            stmt = select(
                orientacao_juridica.c.id,
                orientacao_juridica.c.data_criacao,
                orientacao_juridica.c.area_direito,
                orientacao_juridica.c.sub_area,
                orientacao_juridica.c.unidade_id,
                orientacao_juridica.c.id_usuario,
            ).where(orientacao_juridica.c.status == 1)
        stmt = stmt.where(
            tabela.c.data_criacao >= recorte.inicio,
            tabela.c.data_criacao < recorte.fim,
            filtro_unidade(tabela.c.unidade_id, recorte.unidade_id),
        )
        if recorte.areas:
            stmt = stmt.where(tabela.c.area_direito.in_(recorte.areas))
        if recorte.sub_areas:
            stmt = stmt.where(tabela.c.sub_area.in_(recorte.sub_areas))
        return self.escopo(stmt, tabela)

    def registros(self, metrica: str, recorte) -> list[dict]:
        """Casos ou orientações do período, já filtrados (sem o perfil)."""
        stmt = self._registros_stmt(metrica, recorte)
        return [dict(row) for row in self.session.execute(stmt).mappings().all()]

    def vinculos(self, metrica: str, recorte) -> list[tuple[int, int]]:
        """Pares (id do caso/orientação, id do atendido) dos registros filtrados."""
        ids = self._registros_stmt(metrica, recorte).with_only_columns(
            casos.c.id if metrica == "casos" else orientacao_juridica.c.id
        )
        if metrica == "casos":
            tabela, registro = casos_atendidos, casos_atendidos.c.id_caso
        else:
            tabela = atendido_xOrientacaoJuridica
            registro = atendido_xOrientacaoJuridica.c.id_orientacaoJuridica
        stmt = self.escopo(
            select(registro, tabela.c.id_atendido)
            .where(registro.in_(ids))
            .where(tabela.c.id_atendido.is_not(None))
            .distinct(),
            tabela,
        )
        return [(r[0], r[1]) for r in self.session.execute(stmt).all()]

    def perfis(self, ids_atendidos: set[int]) -> dict[int, dict]:
        """Ficha socioeconômica de cada atendido (a de maior id), mais `pj`.

        Atendido sem ficha volta com `ficha=None`.
        """
        if not ids_atendidos:
            return {}
        ids = list(ids_atendidos)
        pessoas = self.session.execute(
            self.escopo(
                select(atendidos.c.id, atendidos.c.cnpj).where(atendidos.c.id.in_(ids)),
                atendidos,
            )
        ).all()
        resultado = {
            p.id: {"ficha": None, "pj": bool((p.cnpj or "").strip())} for p in pessoas
        }
        fichas = self.session.execute(
            self.escopo(
                select(
                    assistidos.c.id,
                    assistidos.c.id_atendido,
                    assistidos.c.sexo,
                    assistidos.c.raca,
                    assistidos.c.renda_familiar,
                    assistidos.c.qtd_pessoas_moradia,
                )
                .where(assistidos.c.id_atendido.in_(ids))
                .order_by(assistidos.c.id.asc()),
                assistidos,
            )
        ).mappings().all()
        ficha_pj = set(
            self.session.execute(
                self.escopo(
                    select(assistidos_pessoa_juridica.c.id_assistido).where(
                        assistidos_pessoa_juridica.c.id_assistido.in_(
                            [f["id"] for f in fichas]
                        )
                    ),
                    assistidos_pessoa_juridica,
                )
            ).scalars()
        )
        for ficha in fichas:  # Ordenadas por id: a última (maior id) prevalece.
            pessoa = resultado.get(ficha["id_atendido"])
            if pessoa is None:
                continue
            pessoa["ficha"] = dict(ficha)
            pessoa["pj"] = pessoa["pj"] or ficha["id"] in ficha_pj
        return resultado

    def nomes_unidades(self) -> dict[int, str]:
        stmt = self.escopo(select(unidades.c.id, unidades.c.nome), unidades)
        return {r.id: r.nome for r in self.session.execute(stmt).all()}

    def nomes_usuarios(self, ids: set[int]) -> dict[int, str]:
        if not ids:
            return {}
        stmt = self.escopo(
            select(usuarios.c.id, usuarios.c.nome).where(usuarios.c.id.in_(ids)),
            usuarios,
        )
        return {r.id: r.nome for r in self.session.execute(stmt).all()}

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
