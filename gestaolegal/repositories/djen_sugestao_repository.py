"""Sugestão de relevância do DJEN: fila de treino, modelos e sugestões por unidade.

docs/plano-djen-sugestao-relevancia.md. Os rótulos não têm tabela própria:
vêm de `djen_classificacoes`, gravada pela operação; a unidade é a da
comunicação. Artefatos são JSON, nunca pickle.
"""

import hashlib
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import and_, case, delete, exists, func, insert, not_, select, update
from sqlalchemy.exc import IntegrityError

from gestaolegal.database.tables import (
    djen_classificacao_historico as h,
    djen_classificacoes as c,
    djen_comunicacoes as o,
    djen_monitoramentos as monitores,
    djen_publicacao_origens as origem,
    djen_publicacoes as p,
    djen_sugestao_modelos as m,
    djen_sugestao_treinos as t,
    djen_sugestoes as s,
    unidades,
)
from gestaolegal.exceptions import ConflictException, ValidationException
from gestaolegal.repositories.repository import BaseRepository
from gestaolegal.utils.tempo import agora_utc, agora_utc_iso

ORIGENS_HUMANAS = ("busca_parte", "vinculo_manual", "descarte")
ORIGENS_TREINO = ORIGENS_HUMANAS + ("vinculo_automatico",)
FINAIS = ("concluido", "insuficiente", "erro")
LIMIAR = 0.5
EXPIRACAO = timedelta(minutes=15)


def hash_texto(texto):
    return hashlib.sha256(" ".join((texto or "").split()).encode()).hexdigest()


def hash_do_texto(texto):
    """Hash gravado com a sugestão; sem texto, None (o score também é None)."""
    return hash_texto(texto) if texto else None


class DjenSugestaoRepository(BaseRepository):
    # --- leitura do retrato do treino ------------------------------------

    def materializar(self, unidade):
        """Rótulos, origens e monitores da unidade numa só transação de leitura.

        Quem chama faz commit depois: no MySQL (REPEATABLE READ) todas as
        leituras vêm do mesmo retrato.
        """
        corte = self.session.execute(self.escopo(select(func.max(h.c.id)), h)).scalar()
        rotulos = [
            dict(x)
            for x in self.session.execute(
                self.escopo(
                    select(
                        p.c.id, p.c.texto_plano, p.c.numero_processo,
                        p.c.data_disponibilizacao, p.c.destinatarios,
                        c.c.rotulo, c.c.origem, c.c.rotulado_em,
                    )
                    .select_from(
                        o.join(p, (p.c.id == o.c.id_publicacao) & (p.c.tenant_id == o.c.tenant_id))
                        .join(c, (c.c.id_publicacao == o.c.id_publicacao) & (c.c.tenant_id == o.c.tenant_id))
                    )
                    .where(o.c.unidade_id == unidade, c.c.rotulo.in_(["relevante", "irrelevante"]))
                    .order_by(p.c.id),
                    o, p, c,
                )
            ).mappings()
        ]
        origens = {}
        for x in self.session.execute(
            self.escopo(
                select(origem.c.id_publicacao, origem.c.tipo, origem.c.estimada).where(
                    origem.c.unidade_id == unidade
                ),
                origem,
            )
        ).mappings():
            origens.setdefault(x["id_publicacao"], []).append(dict(x))
        nomes = [
            dict(x)
            for x in self.session.execute(
                self.escopo(
                    select(monitores.c.id, monitores.c.valor).where(
                        monitores.c.unidade_id == unidade,
                        monitores.c.tipo == "parte",
                        monitores.c.removido.is_(False),
                    ),
                    monitores,
                )
            ).mappings()
        ]
        return dict(corte=corte or 0, rotulos=rotulos, origens=origens, monitores=nomes)

    def sugestoes_anteriores(self, unidade, modelo_id, pids):
        if not modelo_id or not pids:
            return {}
        return dict(
            self.session.execute(
                self.escopo(
                    select(s.c.id_publicacao, s.c.score).where(
                        s.c.unidade_id == unidade, s.c.modelo_id == modelo_id,
                        s.c.id_publicacao.in_(pids), s.c.score.is_not(None),
                    ),
                    s,
                )
            ).all()
        )

    # --- fila --------------------------------------------------------------

    def unidades_do_tenant(self):
        return list(self.session.execute(self.escopo(select(unidades.c.id).order_by(unidades.c.id), unidades)).scalars())

    def solicitar(self, unidade, motivo, usuario=None):
        """Enfileira um treino. A única (tenant, unidade, ativo) recusa o segundo."""
        agora = agora_utc()
        try:
            tid = self.session.execute(
                insert(t).values(
                    **self.valores(
                        dict(
                            unidade_id=unidade, token=str(uuid4()), ativo=True, motivo=motivo,
                            id_solicitado_por=usuario, status="na_fila", etapa="Na fila",
                            solicitado_em=agora,
                            logs=[dict(horario=agora_utc_iso(), etapa="Na fila", mensagem="Treino solicitado; aguardando o worker.")],
                        )
                    )
                )
            ).lastrowid
            self.session.commit()
        except IntegrityError:
            self.session.rollback()
            raise ConflictException("Já há um treino na fila ou em execução nesta unidade")
        return tid

    def treino(self, tid):
        return self.session.execute(self.escopo(select(t).where(t.c.id == tid), t)).mappings().first()

    def treino_ativo(self, unidade):
        return self.session.execute(
            self.escopo(select(t).where(t.c.unidade_id == unidade, t.c.ativo.is_(True)), t)
        ).mappings().first()

    def ultima_tentativa(self, unidade):
        return self.session.execute(
            self.escopo(
                select(t).where(t.c.unidade_id == unidade, t.c.status.in_(FINAIS)).order_by(t.c.id.desc()).limit(1), t
            )
        ).mappings().first()

    def ultimos_treinos(self, unidade, limite=10):
        return [
            dict(x)
            for x in self.session.execute(
                self.escopo(
                    select(t.c.id, t.c.motivo, t.c.status, t.c.etapa, t.c.etapas_concluidas, t.c.solicitado_em,
                           t.c.iniciado_em, t.c.finalizado_em, t.c.logs, t.c.metricas, t.c.erro)
                    .where(t.c.unidade_id == unidade).order_by(t.c.id.desc()).limit(limite),
                    t,
                )
            ).mappings()
        ]

    def assumir(self, tid, token):
        r = self.session.execute(
            self.escopo(update(t).where(t.c.id == tid, t.c.token == token, t.c.status == "na_fila"), t).values(
                status="executando", iniciado_em=agora_utc()
            )
        )
        self.session.commit()
        return r.rowcount == 1

    def _log(self, tid, etapa, concluidas, mensagem):
        logs = self.session.execute(self.escopo(select(t.c.logs).where(t.c.id == tid), t)).scalar() or []
        return dict(etapa=etapa, etapas_concluidas=concluidas, logs=list(logs) + [dict(horario=agora_utc_iso(), etapa=etapa, mensagem=mensagem)])

    def registrar_etapa(self, tid, token, etapa, concluidas, mensagem):
        # Fencing: execução expirada ou substituída não escreve mais nada.
        r = self.session.execute(
            self.escopo(update(t).where(t.c.id == tid, t.c.token == token, t.c.status == "executando"), t).values(
                **self._log(tid, etapa, concluidas, mensagem)
            )
        )
        self.session.commit()
        if r.rowcount != 1:
            raise ValidationException("A execução do treino expirou ou foi substituída")

    def finalizar(self, tid, token, status, mensagem, **extras):
        """Encerra sem modelo (insuficiente ou erro) e libera a unidade.

        Sem corte gravado, usa o histórico atual: o gatilho conta decisões a
        partir daqui e a falha não reenfileira no ciclo seguinte.
        """
        self.session.rollback()
        maximo = self.session.execute(self.escopo(select(func.max(h.c.id)), h)).scalar() or 0
        etapa = "Exemplos insuficientes" if status == "insuficiente" else "Falhou"
        r = self.session.execute(
            self.escopo(
                update(t).where(t.c.id == tid, t.c.token == token, t.c.status.in_(["na_fila", "executando"])), t
            ).values(
                status=status, ativo=None, finalizado_em=agora_utc(),
                corte_historico_id=func.coalesce(t.c.corte_historico_id, maximo),
                **self._log(tid, etapa, 0, mensagem), **extras,
            )
        )
        self.session.commit()
        return r.rowcount == 1

    def concluir(self, tid, token, unidade, artefato, metricas, manifesto, corte):
        """Modelo novo e treino concluído na mesma transação, com fencing."""
        vivo = self.session.execute(
            self.escopo(select(t.c.id).where(t.c.id == tid, t.c.token == token, t.c.status == "executando"), t).with_for_update()
        ).first()
        if not vivo:
            self.session.rollback()
            raise ValidationException("A execução do treino expirou ou foi substituída")
        mid = self.session.execute(
            insert(m).values(**self.valores(dict(unidade_id=unidade, treino_id=tid, criado_em=agora_utc(), artefato=artefato, metricas=metricas)))
        ).lastrowid
        self.session.execute(
            self.escopo(update(t).where(t.c.id == tid), t).values(
                status="concluido", ativo=None, finalizado_em=agora_utc(), metricas=metricas, manifesto=manifesto,
                corte_historico_id=corte, **self._log(tid, "Concluído", 6, f"Modelo #{mid} ativo. As sugestões serão atualizadas pelo worker."),
            )
        )
        self.session.commit()
        return mid

    def guardar_retrato(self, tid, corte):
        self.session.execute(self.escopo(update(t).where(t.c.id == tid), t).values(corte_historico_id=corte))
        self.session.commit()

    def expirar(self):
        """Execução presa há mais de 15 min vira erro e libera a unidade."""
        limite = agora_utc() - EXPIRACAO
        presos = self.session.execute(
            self.escopo(select(t.c.id, t.c.token).where(t.c.status == "executando", t.c.iniciado_em < limite), t)
        ).all()
        for tid, token in presos:
            self.finalizar(tid, token, "erro", "Execução interrompida ou acima de 15 minutos. Solicite o treino novamente.", erro="Execução interrompida")
        return len(presos)

    def proximo_na_fila(self):
        return self.session.execute(
            self.escopo(select(t.c.id, t.c.token, t.c.unidade_id).where(t.c.status == "na_fila").order_by(t.c.id).limit(1), t)
        ).mappings().first()

    # --- gatilhos ----------------------------------------------------------

    def decisoes_humanas_desde(self, unidade, corte):
        """Publicações distintas com decisão humana na unidade depois do corte."""
        return self.session.execute(
            self.escopo(
                select(func.count(func.distinct(h.c.id_publicacao)))
                .select_from(h.join(o, (o.c.id_publicacao == h.c.id_publicacao) & (o.c.tenant_id == h.c.tenant_id)))
                .where(o.c.unidade_id == unidade, h.c.origem.in_(ORIGENS_HUMANAS), h.c.id > (corte or 0)),
                h, o,
            )
        ).scalar_one()

    def limite_inferior(self, unidade):
        """Contagens em SQL só do ramo nome/OAB: o ramo do processo só acrescenta."""
        por_nome = exists(
            self.escopo(
                select(origem.c.id).where(
                    origem.c.id_publicacao == o.c.id_publicacao, origem.c.unidade_id == unidade,
                    origem.c.tipo.in_(["nome", "oab"]),
                ),
                origem,
            )
        )
        base = (
            select()
            .select_from(
                o.join(p, (p.c.id == o.c.id_publicacao) & (p.c.tenant_id == o.c.tenant_id))
                .join(c, (c.c.id_publicacao == o.c.id_publicacao) & (c.c.tenant_id == o.c.tenant_id))
            )
            .where(
                o.c.unidade_id == unidade, c.c.rotulo.in_(["relevante", "irrelevante"]),
                c.c.origem.in_(ORIGENS_TREINO), func.length(func.trim(func.coalesce(p.c.texto_plano, ""))) > 0, por_nome,
            )
        )
        linhas = self.session.execute(
            self.escopo(
                base.add_columns(
                    c.c.rotulo, c.c.origem.in_(ORIGENS_HUMANAS).label("humana"),
                    func.count().label("n"), func.count(func.distinct(p.c.numero_processo)).label("processos"),
                ).group_by(c.c.rotulo, c.c.origem.in_(ORIGENS_HUMANAS)),
                o, p, c,
            )
        ).mappings().all()
        processos = self.session.execute(
            self.escopo(base.add_columns(func.count(func.distinct(p.c.numero_processo))), o, p, c)
        ).scalar_one()
        por_classe = dict(
            self.session.execute(
                self.escopo(
                    base.add_columns(c.c.rotulo, func.count(func.distinct(p.c.numero_processo))).group_by(c.c.rotulo),
                    o, p, c,
                )
            ).all()
        )
        classes = {"relevante": 0, "irrelevante": 0}
        humanos = {"relevante": 0, "irrelevante": 0}
        for x in linhas:
            classes[x["rotulo"]] += x["n"]
            if x["humana"]:
                humanos[x["rotulo"]] += x["n"]
        return dict(
            exemplos=sum(classes.values()), classes=classes, humanos=humanos, processos=processos,
            processos_classe={k: por_classe.get(k, 0) for k in classes},
        )

    # --- modelos e inferência ---------------------------------------------

    def modelo_ativo(self, unidade, com_artefato=False):
        colunas = [m.c.id, m.c.criado_em, m.c.metricas, m.c.treino_id] + ([m.c.artefato] if com_artefato else [])
        row = self.session.execute(
            self.escopo(select(*colunas).where(m.c.unidade_id == unidade).order_by(m.c.id.desc()).limit(1), m)
        ).mappings().first()
        return dict(row) if row else None

    def nao_decidida(self, unidade):
        """Sem comunicação em nenhuma unidade, ou pendente na própria."""
        return ~exists(
            self.escopo(
                select(o.c.id).where(
                    o.c.id_publicacao == p.c.id,
                    not_(and_(o.c.unidade_id == unidade, o.c.situacao == "pendente")),
                ),
                o,
            ).correlate_except(o)  # p vem de fora, mesmo dentro da subconsulta do score
        )

    def _por_nome_ou_oab(self, unidade):
        return exists(
            self.escopo(
                select(origem.c.id).where(
                    origem.c.id_publicacao == p.c.id, origem.c.unidade_id == unidade, origem.c.tipo.in_(["nome", "oab"])
                ),
                origem,
            )
        )

    def _candidatas(self, unidade):
        return self.escopo(
            select(p.c.id).where(self._por_nome_ou_oab(unidade), self.nao_decidida(unidade)), p
        )

    def candidatas(self, unidade, modelo_id, limite=500):
        ja = exists(
            self.escopo(
                select(s.c.id).where(s.c.id_publicacao == p.c.id, s.c.unidade_id == unidade, s.c.modelo_id >= modelo_id), s
            )
        )
        stmt = self._candidatas(unidade).add_columns(p.c.texto_plano).where(~ja).order_by(p.c.id).limit(limite)
        return [dict(x) for x in self.session.execute(stmt).mappings()]

    def progresso(self, unidade, modelo_id):
        total = self.session.execute(select(func.count()).select_from(self._candidatas(unidade).subquery())).scalar_one()
        feitas = self.session.execute(
            select(func.count()).select_from(
                self._candidatas(unidade).where(
                    exists(self.escopo(select(s.c.id).where(s.c.id_publicacao == p.c.id, s.c.unidade_id == unidade, s.c.modelo_id == modelo_id), s))
                ).subquery()
            )
        ).scalar_one()
        return dict(total=total, feitas=feitas)

    def gravar_sugestoes(self, unidade, modelo_id, linhas):
        """Grava o lote só para publicação ainda não decidida e cujo texto
        atual tem o hash pontuado; nunca rebaixa sugestão de modelo mais novo.

        Leituras com bloqueio enxergam o que já foi confirmado (o retrato do
        REPEATABLE READ não serve) e seguram até o commit a recaptura (UPDATE da
        publicação, que apaga a sugestão) e a decisão (UPDATE da comunicação;
        INSERT dela, pela FK na publicação). Publicação antes de comunicação,
        a mesma ordem da captura e do descarte pelo acervo.
        """
        if not linhas:
            return 0
        ids = sorted({x["id_publicacao"] for x in linhas})
        textos = dict(
            self.session.execute(
                self.escopo(select(p.c.id, p.c.texto_plano).where(p.c.id.in_(ids)), p).with_for_update()
            ).all()
        )
        comunicacoes = self.session.execute(
            self.escopo(
                select(o.c.id_publicacao, o.c.unidade_id, o.c.situacao).where(o.c.id_publicacao.in_(ids)), o
            ).with_for_update(read=True)
        ).all()
        decididas = {pid for pid, uni, situacao in comunicacoes if not (uni == unidade and situacao == "pendente")}
        por_nome = set(
            self.session.execute(
                self.escopo(select(p.c.id).where(p.c.id.in_(ids), self._por_nome_ou_oab(unidade)), p)
            ).scalars()
        )
        valores = [
            self.valores(dict(x, unidade_id=unidade, modelo_id=modelo_id, calculada_em=agora_utc()))
            for x in linhas
            if x["id_publicacao"] in por_nome and x["id_publicacao"] not in decididas
            and x.get("texto_hash") == hash_do_texto(textos.get(x["id_publicacao"]))
        ]
        if not valores:
            self.session.commit()
            return 0
        if self.session.get_bind().dialect.name == "mysql":
            from sqlalchemy.dialects.mysql import insert as ins

            stmt = ins(s).values(valores)
            # Mesmo modelo com outro texto também troca. A ordem importa: no
            # MySQL cada atribuição já vê as anteriores, e `novo` lê o hash e o
            # modelo antigos, por isso os dois vão por último.
            novo = (stmt.inserted.modelo_id > s.c.modelo_id) | (
                (stmt.inserted.modelo_id == s.c.modelo_id) & ~stmt.inserted.texto_hash.is_not_distinct_from(s.c.texto_hash)
            )
            stmt = stmt.on_duplicate_key_update([
                ("score", func.if_(novo, stmt.inserted.score, s.c.score)),
                ("calculada_em", func.if_(novo, stmt.inserted.calculada_em, s.c.calculada_em)),
                ("texto_hash", func.if_(novo, stmt.inserted.texto_hash, s.c.texto_hash)),
                ("modelo_id", func.greatest(stmt.inserted.modelo_id, s.c.modelo_id)),
            ])
        else:
            from sqlalchemy.dialects.sqlite import insert as ins

            stmt = ins(s).values(valores)
            stmt = stmt.on_conflict_do_update(
                index_elements=["tenant_id", "unidade_id", "id_publicacao"],
                set_=dict(score=stmt.excluded.score, texto_hash=stmt.excluded.texto_hash,
                          calculada_em=stmt.excluded.calculada_em, modelo_id=stmt.excluded.modelo_id),
                where=(stmt.excluded.modelo_id > s.c.modelo_id) | (
                    (stmt.excluded.modelo_id == s.c.modelo_id) & ~stmt.excluded.texto_hash.is_not_distinct_from(s.c.texto_hash)
                ),
            )
        self.session.execute(stmt)
        self.session.commit()
        return len(valores)

    def apagar_sugestoes_de(self, pid):
        """Texto novo: apaga a sugestão das unidades onde a publicação ainda
        espera decisão. A de publicação decidida fica: é o registro do que se
        sugeriu antes da decisão."""
        decidida = exists(
            self.escopo(
                select(o.c.id).where(
                    o.c.id_publicacao == pid,
                    not_(and_(o.c.unidade_id == s.c.unidade_id, o.c.situacao == "pendente")),
                ),
                o,
            )
        )
        self.session.execute(self.escopo(delete(s).where(s.c.id_publicacao == pid, ~decidida), s))

    # --- leitura na lista de Publicações ----------------------------------

    def score_visivel(self, unidade, modelo_id):
        """Score do modelo ativo, só para publicação não decidida (subconsulta)."""
        return (
            self.escopo(
                select(s.c.score).where(
                    s.c.id_publicacao == p.c.id, s.c.unidade_id == unidade, s.c.modelo_id == modelo_id,
                    s.c.score.is_not(None),
                ),
                s,
            )
            .where(self.nao_decidida(unidade))
            .scalar_subquery()
        )

    def aplicar_filtro(self, stmt, unidade, modelo_id, valor):
        score = self.score_visivel(unidade, modelo_id)
        if valor == "interessa":
            return stmt.where(score >= LIMIAR)
        if valor == "nao_interessa":
            return stmt.where(score < LIMIAR)
        if valor == "sem":
            return stmt.where(score.is_(None))
        raise ValidationException("Filtro de sugestão inválido", field="sugestao")

    def ordem(self, unidade, modelo_id):
        score = self.score_visivel(unidade, modelo_id)
        return [case((score.is_(None), 1), else_=0), score.desc()]

    def sugestoes_da_pagina(self, unidade, modelo_id, pids):
        if not pids:
            return {}
        stmt = self.escopo(
            select(p.c.id, s.c.score)
            .select_from(p.join(s, (s.c.id_publicacao == p.c.id) & (s.c.tenant_id == p.c.tenant_id)))
            .where(p.c.id.in_(pids), s.c.unidade_id == unidade, s.c.modelo_id == modelo_id,
                   s.c.score.is_not(None), self.nao_decidida(unidade)),
            p, s,
        )
        return {pid: ("interessa" if score >= LIMIAR else "nao_interessa") for pid, score in self.session.execute(stmt).all()}

