"""Nós virtuais paginados, com contadores agrupados e filtro antes da contagem."""
from sqlalchemy import select, func
from gestaolegal.database.tables import (anexos, eventos, processos, casos, atendidos,
    orientacao_juridica, casos_atendidos, atendido_xOrientacaoJuridica, processo_partes, partes)
from gestaolegal.repositories.repository import BaseRepository, filtro_unidade
from gestaolegal.repositories.processo_repository import ProcessoRepository


TABELAS = {"evento": eventos, "processo": processos, "caso": casos, "orientacao": orientacao_juridica, "atendido": atendidos}


class AnexoArvoreRepository(BaseRepository):
    def donos_do_caso(self, caso_id, tipo, unidades, participante=None):
        tabela = TABELAS[tipo]
        stmt = self.escopo(select(tabela).where(tabela.c.id_caso == caso_id), tabela)
        if tipo == 'evento':
            return stmt.where(eventos.c.status.is_(True))
        stmt = stmt.where(filtro_unidade(processos.c.unidade_id, unidades))
        if participante is not None:
            stmt = stmt.where(processos.c.id_caso.in_(ProcessoRepository()._casos_do_participante(participante)))
        return stmt

    def donos_do_atendido(self, atendido_id, tipo, unidades, participante=None):
        tabela = TABELAS[tipo]
        stmt = self.escopo(select(tabela), tabela).where(filtro_unidade(tabela.c.unidade_id, unidades))
        if tipo == 'atendido':
            return stmt.where(tabela.c.id == atendido_id)
        if tipo == 'caso':
            vinculos = self.escopo(select(casos_atendidos.c.id_caso).where(
                casos_atendidos.c.id_atendido == atendido_id), casos_atendidos)
            return stmt.where(casos.c.id.in_(vinculos))
        if tipo == 'orientacao':
            vinculos = self.escopo(select(atendido_xOrientacaoJuridica.c.id_orientacaoJuridica).where(
                atendido_xOrientacaoJuridica.c.id_atendido == atendido_id), atendido_xOrientacaoJuridica)
            return stmt.where(tabela.c.id.in_(vinculos), tabela.c.status.is_(True))
        # Lado nulo não bloqueia o processo. Só vínculo representado identifica o atendido.
        vinculos = self.escopo(select(processo_partes.c.id_processo).join(partes,
            (partes.c.id == processo_partes.c.id_parte) & self.no_tenant(partes)).where(
                partes.c.id_atendido == atendido_id, processo_partes.c.lado == 'representado'),
            processo_partes, partes)
        stmt = stmt.where(processos.c.id_caso.is_(None), processos.c.id.in_(vinculos))
        if participante is not None:
            stmt = stmt.where(processos.c.id_caso.in_(ProcessoRepository()._casos_do_participante(participante)))
        return stmt

    def caso_vinculado(self, atendido_id, caso_id, unidades):
        stmt = self.donos_do_atendido(atendido_id, 'caso', unidades).where(casos.c.id == caso_id)
        return self.session.execute(stmt.limit(1)).first() is not None

    def tem_donos(self, donos):
        return self.session.execute(select(donos.exists())).scalar_one()

    def total_arquivos(self, tipo, donos):
        ids = donos.with_only_columns(TABELAS[tipo].c.id)
        stmt = self.escopo(select(func.count()).select_from(anexos).where(
            anexos.c[f'id_{tipo}'].in_(ids)), anexos)
        return self.session.execute(stmt).scalar_one()

    def listar(self, tipo, donos, page):
        tabela = TABELAS[tipo]
        total = self.session.execute(select(func.count()).select_from(donos.subquery())).scalar_one()
        rows = self.session.execute(donos.order_by(tabela.c.id.desc()).limit(page['per_page'])
                                    .offset((page['page'] - 1) * page['per_page'])).mappings().all()
        ids = [row['id'] for row in rows]
        contagens = {}
        if ids:
            coluna = anexos.c[f'id_{tipo}']
            stmt = self.escopo(select(coluna, func.count()).where(coluna.in_(ids))
                              .group_by(coluna), anexos)
            contagens = dict(self.session.execute(stmt).all())
        return rows, contagens, total
