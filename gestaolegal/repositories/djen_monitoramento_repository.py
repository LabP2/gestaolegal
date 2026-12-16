"""Persistência tenant-scoped do monitoramento e dos logs DJEN."""

import re
from datetime import date, timedelta
from sqlalchemy import and_, or_, select, update, delete, func
from gestaolegal.config import Config
from gestaolegal.database.tables import (
    djen_monitoramentos as m,
    djen_consultas as q,
    djen_consulta_resultados as r,
    djen_sincronizacoes as s,
    processos as p,
    unidades as u,
    djen_oabs as oabs,
)
from gestaolegal.repositories.repository import BaseRepository
from gestaolegal.exceptions import ValidationException
from gestaolegal.utils.cpf import so_digitos
from gestaolegal.utils.texto import normalizar_chave
from gestaolegal.utils.tempo import agora_utc, intervalo_utc_do_dia


class DjenMonitoramentoRepository(BaseRepository):
    def _inserir(self, valores):
        from sqlalchemy.dialects.mysql import insert as mi
        from sqlalchemy.dialects.sqlite import insert as si

        valores = self.valores(valores)
        if self.session.get_bind().dialect.name == "mysql":
            stmt = mi(m).values(**valores).on_duplicate_key_update(id=m.c.id)
        else:
            stmt = si(m).values(**valores).on_conflict_do_nothing()
        self.session.execute(stmt)

    def _visibilidade(self, stmt, tabela, user):
        stmt = self.escopo(stmt, tabela)
        if user.urole != "admin":
            stmt = stmt.where(tabela.c.unidade_id.in_([un.id for un in user.unidades]))
        return stmt

    def limpar_logs(self):
        limite = agora_utc() - timedelta(days=max(1, Config.DJEN_LOG_RETENCAO_DIAS))
        velhas = self.escopo(
            select(q.c.id).where(
                q.c.inicio < limite, q.c.status.not_in(["executando", "aguardando"])
            ),
            q,
        )
        self.session.execute(
            self.escopo(delete(r).where(r.c.id_consulta.in_(velhas)), r)
        )
        self.session.execute(
            self.escopo(
                delete(q).where(
                    q.c.inicio < limite, q.c.status.not_in(["executando", "aguardando"])
                ),
                q,
            )
        )
        self.session.execute(
            self.escopo(delete(s).where(s.c.inicio < limite, s.c.fim.is_not(None)), s)
        )
        self.session.commit()

    @staticmethod
    def _dias_brasilia(stmt, coluna, filtros):
        """Filtra instantes UTC pelos dias de Brasília `de`/`ate` (inclusivos)."""
        if filtros.get("de"):
            stmt = stmt.where(coluna >= intervalo_utc_do_dia(date.fromisoformat(filtros["de"]))[0])
        if filtros.get("ate"):
            stmt = stmt.where(coluna < intervalo_utc_do_dia(date.fromisoformat(filtros["ate"]))[1])
        return stmt

    def execucoes(self, user, filtros):
        """Execuções da rotina automática do NPJ, mais recentes primeiro.

        A execução cobre todas as unidades do NPJ. Quem não é admin vê só as
        consultas das próprias unidades e não vê a mensagem consolidada, que
        pode citar itens monitorados de outras unidades.
        """
        stmt = self.escopo(select(s), s)
        if filtros.get("status"):
            stmt = stmt.where(s.c.status == filtros["status"])
        try:
            stmt = self._dias_brasilia(stmt, s.c.inicio, filtros)
            page = max(1, int(filtros.get("page", 1)))
        except (ValueError, TypeError):
            raise ValidationException("Filtro de data ou página inválido")
        total = self.session.execute(
            select(func.count()).select_from(stmt.subquery())
        ).scalar()
        rows = list(
            self.session.execute(
                stmt.order_by(s.c.inicio.desc(), s.c.id.desc())
                .limit(30)
                .offset((page - 1) * 30)
            ).mappings()
        )
        ids = [row["id"] for row in rows]
        por_execucao = {}
        if ids:
            consultas = self._visibilidade(
                select(q.c.execucao_id, q.c.status, func.count().label("total"))
                .where(q.c.execucao_id.in_(ids))
                .group_by(q.c.execucao_id, q.c.status),
                q,
                user,
            )
            for linha in self.session.execute(consultas).mappings():
                contagem = por_execucao.setdefault(linha["execucao_id"], {})
                contagem[linha["status"]] = linha["total"]
        items = []
        for row in rows:
            parametros = row["parametros"] or {}
            items.append(
                dict(
                    id=row["id"],
                    inicio=row["inicio"].isoformat(),
                    fim=row["fim"].isoformat() if row["fim"] else None,
                    duracao_segundos=(
                        max(0, int((row["fim"] - row["inicio"]).total_seconds()))
                        if row["fim"]
                        else None
                    ),
                    status=row["status"],
                    janela_dias=parametros.get("janela_dias"),
                    novas=row["novas"],
                    atualizadas=row["atualizadas"],
                    vinculadas=row["vinculadas"],
                    consultas=por_execucao.get(row["id"], {}),
                    mensagem=row["mensagem"] if user.urole == "admin" else None,
                )
            )
        return dict(
            items=items,
            total=total,
            page=page,
            per_page=30,
            retencao_dias=Config.DJEN_LOG_RETENCAO_DIAS,
        )

    def logs(self, user, filtros):
        stmt = self._visibilidade(select(q), q, user)
        for chave in ("origem", "status", "modo", "unidade_id", "execucao_id"):
            if filtros.get(chave):
                stmt = stmt.where(q.c[chave] == filtros[chave])
        try:
            stmt = self._dias_brasilia(stmt, q.c.inicio, filtros)
            page = max(1, int(filtros.get("page", 1)))
        except (ValueError, TypeError):
            raise ValidationException("Filtro de data ou página inválido")
        total = self.session.execute(
            select(func.count()).select_from(stmt.subquery())
        ).scalar()
        rows = self.session.execute(
            stmt.order_by(q.c.inicio.desc(), q.c.id.desc())
            .limit(30)
            .offset((page - 1) * 30)
        ).mappings()
        items = []
        for row in rows:
            item = dict(row)
            item["inicio"] = row["inicio"].isoformat()
            item["fim"] = row["fim"].isoformat() if row["fim"] else None
            item["duracao_segundos"] = (
                max(0, int((row["fim"] - row["inicio"]).total_seconds()))
                if row["fim"]
                else None
            )
            items.append(item)
        return dict(
            items=items,
            total=total,
            page=page,
            per_page=30,
            retencao_dias=Config.DJEN_LOG_RETENCAO_DIAS,
            agendamento=dict(
                habilitado=Config.DJEN_SYNC_ENABLED,
                janela_dias=Config.DJEN_JANELA_DIAS,
                janela_diurna_dias=Config.DJEN_JANELA_DIURNA_DIAS,
            ),
        )

    def oabs_legadas(self):
        return self.session.execute(self.escopo(select(oabs), oabs)).mappings().all()

    def processos_ativos(self):
        return self.session.execute(
            self.escopo(
                select(p.c.numero_cnj, p.c.unidade_id).where(
                    p.c.status.is_(True), p.c.numero_cnj.is_not(None)
                ),
                p,
            )
        ).all()

    def monitores_visiveis(
        self, unidades, tipo=None, ativo=None, page=1, per_page=20, valor=None,
        busca="", sem_parte=False, automatico=False,
    ):
        """Página de monitores das `unidades`, total filtrado e contagem por tipo/ativo.

        A contagem ignora os filtros (é a dos contadores das abas de tipo).
        `busca` procura no `valor`: sem caixa e, no número CNJ, sem pontuação.

        `unidades` vem de `RequestContext.get_unidades_visiveis()`: a ativa, ou
        todas as do usuário no modo "Todas as unidades".
        """
        def visiveis(stmt):
            return self.escopo(stmt, m).where(m.c.unidade_id.in_(unidades))

        # Não escolhe arbitrariamente entre CNJs duplicados com máscaras distintas.
        processo_id = (
            select(func.min(p.c.id))
            .where(
                self.no_tenant(p), p.c.tenant_id == m.c.tenant_id,
                p.c.numero_cnj == m.c.valor, p.c.unidade_id == m.c.unidade_id,
                m.c.tipo == "processo",
            )
            .having(func.count(p.c.id) == 1)
            .correlate(m).scalar_subquery()
        )
        # (tipo, ativo) -> quantidade; o service soma em totais e ativos por aba.
        contagem = self.session.execute(
            visiveis(
                select(m.c.tipo, m.c.ativo, func.count())
                .where(m.c.removido.is_(False))
                .group_by(m.c.tipo, m.c.ativo)
            )
        ).all()
        stmt = visiveis(
            select(m, processo_id.label("processo_id")).where(m.c.removido.is_(False))
        )
        if tipo:
            stmt = stmt.where(m.c.tipo == tipo)
        if ativo is not None:
            stmt = stmt.where(m.c.ativo.is_(ativo))
        if valor is not None:
            stmt = stmt.where(m.c.valor == valor)
        if busca:
            # Só dígitos e pontuação do CNJ/OAB ("0001234-56.2024", "987.123"): compara
            # os dígitos, como o CNJ é gravado. O resto (nome, OAB com UF) é texto.
            # Acento: a collation utf8mb4_0900_ai_ci de `valor` ignora o gravado; o do
            # termo sai aqui. No SQLite dos testes, "JOSÉ" gravado não casa com "jose".
            numero = re.fullmatch(r"[\d.\-\s]+", busca) and so_digitos(busca)
            termo = numero or normalizar_chave(busca)
            stmt = stmt.where(m.c.valor.contains(termo, autoescape=True))
        if sem_parte:
            stmt = stmt.where(m.c.tipo == "parte", m.c.id_parte.is_(None))
        if automatico:
            stmt = stmt.where(m.c.automatico.is_(True))
        total = self.session.execute(
            select(func.count()).select_from(stmt.subquery())
        ).scalar()
        rows = (
            self.session.execute(
                stmt.order_by(m.c.tipo, m.c.valor, m.c.id)
                .limit(per_page)
                .offset((page - 1) * per_page)
            )
            .mappings()
            .all()
        )
        return rows, total, contagem

    def unidade_existe(self, unidade):
        return self.session.execute(
            self.escopo(select(u.c.id).where(u.c.id == unidade), u)
        ).scalar()

    def reativar(self, tipo, valor, unidade, tribunais):
        self.session.execute(
            self.escopo(
                update(m).where(
                    m.c.tipo == tipo, m.c.valor == valor, m.c.unidade_id == unidade
                ),
                m,
            ).values(ativo=True, removido=False, tribunais=tribunais, automatico=False)
        )

    def vincular_se_vazio(self, tipo, valor, unidade, id_parte):
        self.session.execute(
            self.escopo(
                update(m).where(
                    m.c.tipo == tipo, m.c.valor == valor, m.c.unidade_id == unidade,
                    m.c.id_parte.is_(None),
                ),
                m,
            ).values(id_parte=id_parte)
        )

    def partes_dos_monitores(self, unidade, ids):
        """id do monitor por nome da unidade -> id_parte (None sem vínculo).
        Inclui o removido: o vínculo explícito continua valendo para o que ele trouxe."""
        if not ids:
            return {}
        stmt = self.escopo(
            select(m.c.id, m.c.id_parte).where(
                m.c.tipo == "parte", m.c.unidade_id == unidade, m.c.id.in_(ids)
            ),
            m,
        )
        return dict(self.session.execute(stmt).all())

    @staticmethod
    def _sem_outra_parte(id_parte):
        """Monitor da parte ou sem vínculo: o vinculado a outra parte é dela,
        mesmo que a grafia seja variação desta."""
        return True if id_parte is None else or_(m.c.id_parte.is_(None), m.c.id_parte == id_parte)

    def monitores_de_nomes(self, unidade, valores, id_parte=None):
        """Monitores por nome da unidade, não removidos, pela grafia (`valor`)."""
        if not valores:
            return {}
        stmt = self.escopo(
            select(m.c.id, m.c.valor, m.c.ativo, m.c.tribunais).where(
                m.c.tipo == "parte",
                m.c.unidade_id == unidade,
                m.c.removido.is_(False),
                m.c.valor.in_(valores),
                self._sem_outra_parte(id_parte),
            ),
            m,
        )
        return {r["valor"]: dict(r) for r in self.session.execute(stmt).mappings()}

    def nome_monitorado(self, valor, id_parte=None):
        """Há monitor por nome ativo com esta grafia em alguma unidade do tenant."""
        stmt = self.escopo(
            select(m.c.id).where(
                m.c.tipo == "parte",
                m.c.valor == valor,
                m.c.ativo.is_(True),
                m.c.removido.is_(False),
                self._sem_outra_parte(id_parte),
            ),
            m,
        )
        # FOR UPDATE: lê o estado atual, não o snapshot, depois de `travar_monitores`.
        return self.session.execute(stmt.limit(1).with_for_update()).first() is not None

    def travar_monitores(self):
        """Serializa as mudanças de monitor do tenant (criar, reativar, pausar,
        remover, renomear): trava as linhas das unidades do tenant em ordem de
        id. Cobre também a grafia que ainda não tem linha, o que um FOR UPDATE
        só nos monitores não cobriria. Nas leituras seguintes use FOR UPDATE:
        leitura simples no MySQL vê o snapshot do início da transação."""
        self.session.execute(
            self.escopo(select(u.c.id).order_by(u.c.id), u).with_for_update()
        ).all()

    def monitor_da_unidade(self, tipo, valor, unidade):
        """O monitor deste item na unidade, inclusive removido. Pede `travar_monitores` antes."""
        stmt = self.escopo(
            select(m.c.id, m.c.removido).where(
                m.c.tipo == tipo, m.c.valor == valor, m.c.unidade_id == unidade
            ),
            m,
        )
        return self.session.execute(stmt.with_for_update()).mappings().first()

    def monitores_do_nome(self, valor, id_parte=None):
        """Monitores por nome não removidos (ativos ou pausados) com esta
        grafia, em todas as unidades do tenant. Pede `travar_monitores` antes."""
        stmt = self.escopo(
            select(m.c.id, m.c.unidade_id, m.c.valor).where(
                m.c.tipo == "parte", m.c.valor == valor, m.c.removido.is_(False),
                self._sem_outra_parte(id_parte),
            ),
            m,
        ).order_by(m.c.id)
        return [dict(r) for r in self.session.execute(stmt.with_for_update()).mappings()]

    def grafia_nas_unidades(self, valor, unidades):
        """Monitores por nome com esta grafia nas unidades, inclusive removidos.
        Pede `travar_monitores` antes."""
        stmt = self.escopo(
            select(m).where(
                m.c.tipo == "parte", m.c.valor == valor, m.c.unidade_id.in_(unidades)
            ),
            m,
        ).order_by(m.c.id)
        return [dict(r) for r in self.session.execute(stmt.with_for_update()).mappings()]

    def apagar_removido(self, id):
        """Só apaga se ainda estiver removido; devolve se apagou."""
        r = self.session.execute(
            self.escopo(delete(m).where(m.c.id == id, m.c.removido.is_(True)), m)
        )
        return r.rowcount == 1

    def renomear_monitor(self, id, de, para):
        """Só renomeia se o monitor ainda tem a grafia lida e não foi removido;
        devolve se renomeou."""
        r = self.session.execute(
            self.escopo(
                update(m).where(m.c.id == id, m.c.valor == de, m.c.removido.is_(False)), m
            ).values(valor=para)
        )
        return r.rowcount == 1

    def monitor_visivel(self, id, user):
        return (
            self.session.execute(
                self._visibilidade(select(m).where(m.c.id == id), m, user)
            )
            .mappings()
            .first()
        )

    def mudar_monitor(self, id, **valores):
        self.session.execute(
            self.escopo(update(m).where(m.c.id == id), m).values(**valores)
        )

    def mudar_consultas(self, ids, **valores):
        self.session.execute(
            self.escopo(update(q).where(q.c.id.in_(ids)), q).values(**valores)
        )

    def interromper_anteriores(self):
        self.session.execute(
            self.escopo(
                update(q).where(
                    # Manual morta pelo timeout do gunicorn não tem quem a encerre.
                    or_(
                        q.c.modo == "automatico",
                        and_(
                            q.c.modo == "manual",
                            q.c.inicio < agora_utc() - timedelta(minutes=15),
                        ),
                    ),
                    q.c.status.in_(["executando", "aguardando"]),
                ),
                q,
            ).values(
                status="interrompida",
                fim=agora_utc(),
                mensagem="Execução anterior interrompida",
            )
        )
        self.session.execute(
            self.escopo(update(s).where(s.c.fim.is_(None)), s).values(
                status="erro", fim=agora_utc(), mensagem="Execução anterior interrompida"
            )
        )

    def monitores_ativos(self):
        return (
            self.session.execute(
                self.escopo(
                    select(m).where(m.c.ativo.is_(True), m.c.removido.is_(False)), m
                )
            )
            .mappings()
            .all()
        )

    def concluir_processo(self, item):
        self.session.execute(
            self.escopo(
                update(p).where(
                    p.c.numero_cnj == item["valor"],
                    p.c.unidade_id == item["unidade_id"],
                    p.c.status.is_(True),
                ),
                p,
            ).values(djen_pendente=False, djen_consultado_em=agora_utc())
        )

    def concluir_execucao(self, id, registro):
        self.session.execute(
            self.escopo(update(s).where(s.c.id == id), s).values(**registro)
        )
