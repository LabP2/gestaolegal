"""Nós virtuais paginados, com contadores agrupados e filtro antes da contagem."""
from sqlalchemy import select, func
from gestaolegal.database.tables import anexos, eventos, processos
from gestaolegal.repositories.repository import BaseRepository, filtro_unidade
from gestaolegal.repositories.processo_repository import ProcessoRepository


class AnexoArvoreRepository(BaseRepository):
    def donos_do_caso(self, caso_id, tipo, unidades, participante=None):
        tabela = eventos if tipo == 'evento' else processos
        stmt = self.escopo(select(tabela).where(tabela.c.id_caso == caso_id), tabela)
        if tipo == 'evento':
            return stmt.where(eventos.c.status.is_(True))
        stmt = stmt.where(filtro_unidade(processos.c.unidade_id, unidades))
        if participante is not None:
            stmt = stmt.where(processos.c.id_caso.in_(ProcessoRepository()._casos_do_participante(participante)))
        return stmt

    def total_arquivos(self, tipo, donos):
        ids = donos.with_only_columns((eventos if tipo == 'evento' else processos).c.id)
        stmt = self.escopo(select(func.count()).select_from(anexos).where(
            anexos.c[f'id_{tipo}'].in_(ids)), anexos)
        return self.session.execute(stmt).scalar_one()

    def listar(self, tipo, donos, page):
        tabela = eventos if tipo == 'evento' else processos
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
