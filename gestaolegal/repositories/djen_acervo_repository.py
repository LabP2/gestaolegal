"""Acervo persistente DJEN, classificação auditada e consultas, por NPJ."""


from sqlalchemy import insert, select, update, func, exists, or_

from gestaolegal.database.tables import (
    djen_publicacoes as p,
    djen_publicacao_unidades as acesso,
    djen_publicacao_origens as origem,
    djen_monitoramentos as monitores,
    djen_classificacoes as c,
    djen_classificacao_historico as h,
    djen_consultas as q,
    djen_consulta_resultados as r,
    djen_comunicacoes as o,
    processos,
)
from gestaolegal.repositories.repository import BaseRepository
from gestaolegal.repositories.djen_filtros import filtrar_identificacao
from gestaolegal.utils.cnj import normalizar_cnj
from gestaolegal.utils.tempo import agora_utc
from gestaolegal.utils.texto import normalizar_chave


class DjenAcervoRepository(BaseRepository):
    def guardar(self, dados):
        """Upsert concorrente sem sobrescrever decisões. Chamador controla commit."""
        valores = {
            k: v for k, v in dados.items() if k in p.c and k not in ("id", "tenant_id")
        }
        agora = agora_utc()
        from sqlalchemy.dialects.mysql import insert as mysql_insert
        from sqlalchemy.dialects.sqlite import insert as sqlite_insert

        dialect = self.session.get_bind().dialect.name
        dados_novos = self.valores({**valores, "capturada_em": agora})
        if dialect == "mysql":
            stmt = (
                mysql_insert(p).values(**dados_novos).on_duplicate_key_update(id=p.c.id)
            )
        else:
            stmt = (
                sqlite_insert(p)
                .values(**dados_novos)
                .on_conflict_do_nothing(index_elements=["tenant_id", "id_djen"])
            )
        self.session.execute(stmt)
        row = (
            self.session.execute(
                self.escopo(
                    select(p).where(p.c.id_djen == dados["id_djen"]), p
                ).with_for_update()
            )
            .mappings()
            .one()
        )
        inicial = self.valores(
            dict(id_publicacao=row["id"], rotulo="nao_classificado", origem="captura")
        )
        if dialect == "mysql":
            stmt = mysql_insert(c).values(**inicial).on_duplicate_key_update(id=c.c.id)
        else:
            stmt = (
                sqlite_insert(c)
                .values(**inicial)
                .on_conflict_do_nothing(index_elements=["tenant_id", "id_publicacao"])
            )
        self.session.execute(stmt)
        pid = row["id"]
        valores.pop("capturada_em", None)
        self.session.execute(
            self.escopo(update(p).where(p.c.id == pid), p).values(
                **valores, atualizada_em=agora
            )
        )
        return pid

    def classificar(self, pid, rotulo, origem, usuario, automatico=False):
        return bool(self.classificar_lote([pid], rotulo, origem, usuario, automatico))

    def classificar_lote(self, ids, rotulo, origem, usuario, automatico=False):
        """Lê e bloqueia as classificações juntas; mantém um histórico por alteração."""
        ids = sorted(set(ids))
        if not ids:
            return 0
        atuais = list(
            self.session.execute(
                self.escopo(
                    select(c)
                    .where(c.c.id_publicacao.in_(ids))
                    .order_by(c.c.id_publicacao)
                    .with_for_update(),
                    c,
                )
            ).mappings()
        )
        if len(atuais) != len(ids):
            from gestaolegal.exceptions import ValidationException

            raise ValidationException("Publicação não encontrada", field="ids")
        return sum(
            self._classificar_registro(atual, rotulo, origem, usuario, automatico)
            for atual in atuais
        )

    def _classificar_registro(self, atual, rotulo, origem, usuario, automatico):
        pid = atual["id_publicacao"]
        # Legado permanece para auditoria/compatibilidade, nunca treina novos modelos.
        if origem != "classificacao":
            from gestaolegal.services.djen_contexto_service import DjenContextoService

            DjenContextoService().propagar(
                pid, rotulo, origem, usuario, getattr(self, "contextos_operacao", None)
            )
        # Uma consulta nunca constitui nova avaliação, nem remove decisão humana.
        if automatico and atual["origem"] != "captura":
            return False
        if (
            atual["rotulo"] == rotulo
            and atual["origem"] == origem
            and atual["id_rotulado_por"] == usuario
        ):
            return False
        valores = dict(
            rotulo=rotulo,
            origem=origem,
            id_rotulado_por=usuario,
            rotulado_em=agora_utc(),
        )
        self.session.execute(
            insert(h).values(
                **self.valores(
                    dict(id_publicacao=pid, rotulo_anterior=atual["rotulo"], **valores)
                )
            )
        )
        self.session.execute(
            self.escopo(update(c).where(c.c.id_publicacao == pid), c).values(**valores)
        )
        return True

    def _select(self):
        return self.escopo(
            select(
                p, c.c.rotulo, c.c.origem, c.c.id_rotulado_por, c.c.rotulado_em
            ).select_from(
                p.join(
                    c, (c.c.id_publicacao == p.c.id) & (c.c.tenant_id == p.c.tenant_id)
                )
            ),
            p,
            c,
        )

    def por_ids_djen(self, ids):
        return (
            {
                row["id_djen"]: dict(row)
                for row in self.session.execute(
                    self._select().where(p.c.id_djen.in_(ids))
                ).mappings()
            }
            if ids
            else {}
        )

    def acessivel(self, unidade):
        consultas = self.escopo(
            select(acesso.c.id).where(
                acesso.c.id_publicacao == p.c.id, acesso.c.unidade_id == unidade
            ),
            acesso,
        )
        operacional = self.escopo(
            select(o.c.id).where(
                o.c.id_publicacao == p.c.id, o.c.unidade_id == unidade
            ),
            o,
        )
        return exists(consultas) | exists(operacional)

    def selecionadas(self, ids, unidade):
        stmt = (
            self._select()
            .where(p.c.id_djen.in_(ids), self.acessivel(unidade))
            .order_by(p.c.id)
            .with_for_update()
        )
        return [dict(row) for row in self.session.execute(stmt).mappings()]

    def consulta_filtrada(self, unidade, filtros):
        from gestaolegal.services.djen_contexto_service import DjenContextoService
        from gestaolegal.database.tables import djen_publicacao_contextos as pc

        contextos = DjenContextoService()
        contexto = filtros.get("contexto_id")
        if contexto:
            contextos.obter(contexto, unidade)
        stmt = self._select().where(self.acessivel(unidade))
        if contexto:
            stmt = stmt.where(
                exists(
                    self.escopo(
                        select(pc.c.id).where(
                            pc.c.ativo.is_(True), pc.c.id_publicacao == p.c.id, pc.c.contexto_id == contexto
                        ),
                        pc,
                    )
                )
            )
            if filtros.get("rotulo"):
                stmt = stmt.where(
                    exists(
                        self.escopo(
                            select(pc.c.id).where(
                                pc.c.id_publicacao == p.c.id,
                                pc.c.contexto_id == contexto,
                                pc.c.rotulo == filtros["rotulo"], pc.c.ativo.is_(True),
                            ),
                            pc,
                        )
                    )
                )
        nomes = list(dict.fromkeys([n for n in [filtros.get("nome_parte"), *(filtros.get("nomes") or [])] if n]))
        dialect = self.session.get_bind().dialect.name
        stmt = filtrar_identificacao(
            stmt, p, dialect,
            numero_processo=filtros.get("numero_processo"),
            oab=filtros.get("oab"),
            polo=filtros.get("polo") if not nomes else None,
        )
        if nomes:
            # Cada variação deve corresponder a uma parte no polo escolhido.
            stmt = stmt.where(or_(*[
                filtrar_identificacao(select(p.c.id), p, dialect, nome_parte=nome, polo=filtros.get("polo")).whereclause
                for nome in nomes
            ]))
        tribunais = filtros.get("tribunal")
        if tribunais:
            stmt = stmt.where(p.c.sigla_tribunal.in_(
                [tribunais] if isinstance(tribunais, str) else tribunais
            ))
        for chave, col in [
            ("rotulo", c.c.rotulo),
            ("origem", c.c.origem),
        ]:
            if filtros.get(chave) and not (contexto and chave == "rotulo"):
                stmt = stmt.where(col == filtros[chave])
        if filtros.get("inicio"):
            stmt = stmt.where(p.c.data_disponibilizacao >= filtros["inicio"])
        if filtros.get("fim"):
            stmt = stmt.where(p.c.data_disponibilizacao <= filtros["fim"])
        situacao = filtros.get("situacao_operacional") or filtros.get("situacao")
        if situacao:
            op = self.escopo(select(o.c.id).where(o.c.id_publicacao == p.c.id, o.c.unidade_id == unidade), o)
            if situacao == "nao_importada":
                predicado = ~exists(op)
                if not filtros.get("situacao_operacional"):
                    predicado = predicado | exists(op.where(o.c.situacao == "pendente"))
            else:
                predicado = exists(op.where(o.c.situacao == situacao))
            stmt = stmt.where(predicado)

        if filtros.get("fonte"):
            fonte = self.escopo(
                select(acesso.c.id).where(
                    acesso.c.id_publicacao == p.c.id,
                    acesso.c.unidade_id == unidade,
                    acesso.c.origem == filtros["fonte"],
                ),
                acesso,
            )
            stmt = stmt.where(exists(fonte))
        if filtros.get("origem_item"):
            tipo, _, valor = filtros["origem_item"].partition(":")
            stmt = stmt.where(
                exists(
                    self.escopo(
                        select(origem.c.id).where(
                            origem.c.id_publicacao == p.c.id,
                            origem.c.unidade_id == unidade,
                            origem.c.tipo == tipo,
                            origem.c.valor == valor,
                        ),
                        origem,
                    )
                )
            )
        if filtros.get("sugestao"):
            from gestaolegal.database.tables import djen_contextos as ctx

            previsoes = self.escopo(
                select(pc.c.id)
                .select_from(
                    pc.join(
                        ctx,
                        (pc.c.contexto_id == ctx.c.id)
                        & (pc.c.tenant_id == ctx.c.tenant_id),
                    )
                )
                .where(pc.c.ativo.is_(True), pc.c.id_publicacao == p.c.id, ctx.c.unidade_id == unidade),
                pc,
                ctx,
            )
            if contexto:
                previsoes = previsoes.where(pc.c.contexto_id == contexto)
            if filtros["sugestao"] == "sem_sugestao":
                stmt = stmt.where(~exists(previsoes.where(pc.c.sugestao.is_not(None))))
            else:
                stmt = stmt.where(
                    exists(previsoes.where(pc.c.sugestao == filtros["sugestao"]))
                )
        return stmt

    def listar(self, unidade, filtros, page, per_page):
        from gestaolegal.services.djen_contexto_service import DjenContextoService
        contextos = DjenContextoService()
        contexto = filtros.get("contexto_id")
        stmt = self.consulta_filtrada(unidade, filtros)
        total = self.session.execute(
            select(func.count()).select_from(stmt.subquery())
        ).scalar_one()
        # O treino solicita o texto integral apenas para a página exibida.
        stmt = stmt.with_only_columns(
            p.c.id,
            p.c.id_djen,
            p.c.numero_processo,
            p.c.data_disponibilizacao,
            p.c.sigla_tribunal,
            p.c.nome_orgao,
            p.c.destinatarios,
            c.c.rotulo,
            c.c.origem,
            func.substr(p.c.texto_plano, 1, 240).label("resumo"),
        )
        if filtros.get("texto_integral"):
            stmt = stmt.add_columns(p.c.texto_plano)
        itens = [
            dict(x)
            for x in self.session.execute(
                stmt.order_by(p.c.data_disponibilizacao.desc(), p.c.id.desc())
                .offset((page - 1) * per_page)
                .limit(per_page)
            ).mappings()
        ]
        ops = self.escopo(
            select(o).where(
                o.c.id_publicacao.in_([x["id"] for x in itens]),
                o.c.unidade_id == unidade,
            ),
            o,
        )
        operacoes = {
            x["id_publicacao"]: dict(x) for x in self.session.execute(ops).mappings()
        }
        relacoes = contextos.relacoes([x["id"] for x in itens], unidade, contexto)
        origens = self.origens([x["id"] for x in itens], unidade, com_monitor=True)
        from gestaolegal.repositories.atendido_repository import AtendidoRepository

        nomes = [d.get("nome", "") for item in itens for d in (item["destinatarios"] or [])]
        sugestoes = AtendidoRepository().sugerir_por_nomes(nomes, unidade)
        from gestaolegal.repositories.parte_repository import PartesRepository

        # Parte do nome monitorado que trouxe a publicação. Pelo monitor gravado na
        # origem (id_monitor), não pela grafia: editar o nome não muda o vínculo.
        # Origem sem monitor (busca manual, monitor apagado) ou monitor sem
        # vínculo: as partes que têm a grafia como variação.
        from gestaolegal.repositories.djen_monitoramento_repository import (
            DjenMonitoramentoRepository,
        )

        de_nome = [x for lista in origens.values() for x in lista if x["tipo"] == "nome"]
        vinculos = DjenMonitoramentoRepository().partes_dos_monitores(
            unidade, {x["id_monitor"] for x in de_nome if x["id_monitor"]}
        )
        vinculadas = PartesRepository().sugeriveis_por_id(
            {v for v in vinculos.values() if v}, unidade
        )
        por_grafia = PartesRepository().por_variacao(
            [x["valor"] for x in de_nome if not vinculos.get(x["id_monitor"])], unidade
        )

        def partes_da_origem(x):
            id_parte = vinculos.get(x.pop("id_monitor"))
            if id_parte:
                return [vinculadas[id_parte]] if id_parte in vinculadas else []
            return por_grafia.get(normalizar_chave(x["valor"]), [])

        # Mesma regra do importar: um único processo ativo da unidade com o número.
        # Publicação capturada antes do cadastro do processo entra sem parte.
        cadastrados = set(
            self.session.execute(
                self.escopo(
                    select(processos.c.numero_cnj)
                    .where(
                        processos.c.numero_cnj.in_({x["numero_processo"] for x in itens}),
                        processos.c.status.is_(True),
                        processos.c.unidade_id == unidade,
                    )
                    .group_by(processos.c.numero_cnj)
                    .having(func.count() == 1),
                    processos,
                )
            ).scalars()
        )
        for item in itens:
            item["processo_cadastrado"] = item["numero_processo"] in cadastrados
            item["partes_com_polo"] = [
                {"nome": d.get("nome"), "polo": d.get("polo")}
                for d in (item["destinatarios"] or []) if d.get("nome")
            ]
            item["partes"] = list(dict.fromkeys(d.get("nome") for d in (item.pop("destinatarios") or []) if d.get("nome")))
            candidatos = {a["id"]: a for nome in item["partes"] for a in sugestoes.get(nome, [])}
            item["atendidos_sugeridos"] = list(candidatos.values())
            item["contextos"] = [
                r for r in relacoes if r["id_publicacao"] == item["id"]
            ]
            item["origens"] = origens[item["id"]]
            pela_origem = {}
            for x in item["origens"]:
                if x.get("tipo") != "nome":
                    x.pop("id_monitor", None)
                    continue
                for parte in partes_da_origem(x):
                    # Uma origem registrada vence a estimada para a mesma parte.
                    if parte["id_parte"] not in pela_origem or not x["estimada"]:
                        pela_origem[parte["id_parte"]] = {**parte, "estimada": x["estimada"]}
            item["partes_sugeridas"] = list(pela_origem.values())
            if contexto and item["contextos"]:
                item["rotulo"] = item["contextos"][0]["rotulo"]
            operacional = operacoes.get(item["id"], {})
            item.update(
                situacao=operacional.get("situacao", "nao_importada"),
                comunicacao_id=operacional.get("id"),
                id_processo=operacional.get("id_processo"),
                id_caso=operacional.get("id_caso"),
            )
        return dict(
            items=itens,
            total=total,
            page=page,
            per_page=per_page,
            contextos=contextos.listar(unidade),
            origens=self.origens_disponiveis(unidade),
        )

    def detalhe(self, pid, unidade):
        row = (
            self.session.execute(
                self._select().where(p.c.id == pid, self.acessivel(unidade))
            )
            .mappings()
            .first()
        )
        if not row:
            return None
        dados = dict(row)
        dados.pop("texto_html", None)
        operacao = (
            self.session.execute(
                self.escopo(
                    select(o).where(
                        o.c.id_publicacao == pid, o.c.unidade_id == unidade
                    ),
                    o,
                )
            )
            .mappings()
            .first()
        )
        dados.update(
            situacao=operacao["situacao"] if operacao else "nao_importada",
            comunicacao_id=operacao["id"] if operacao else None,
            id_processo=operacao["id_processo"] if operacao else None,
            id_caso=operacao["id_caso"] if operacao else None,
        )
        dados["origens"] = self.origens([pid], unidade)[pid]
        from gestaolegal.database.tables import (
            djen_contexto_historico as ch,
            djen_publicacao_contextos as pc,
            djen_contextos as ctx,
        )

        dados["historico"] = [
            dict(x)
            for x in self.session.execute(
                self.escopo(
                    select(ch, ctx.c.nome.label("contexto_nome"))
                    .select_from(
                        ch.join(
                            pc,
                            (ch.c.relacao_id == pc.c.id)
                            & (ch.c.tenant_id == pc.c.tenant_id),
                        ).join(
                            ctx,
                            (pc.c.contexto_id == ctx.c.id)
                            & (pc.c.tenant_id == ctx.c.tenant_id),
                        )
                    )
                    .where(pc.c.id_publicacao == pid, ctx.c.unidade_id == unidade)
                    .order_by(ch.c.id.desc()),
                    ch,
                    pc,
                    ctx,
                )
            ).mappings()
        ]
        # Auditoria anterior aos contextos é identificada como legado, sem alimentar modelos.
        dados["historico"] += [
            dict(x, contexto_nome="Legado (sem contexto)")
            for x in self.session.execute(
                self.escopo(
                    select(h).where(h.c.id_publicacao == pid).order_by(h.c.id.desc()), h
                )
            ).mappings()
        ]
        return dados

    def iniciar_consulta(self, origem, parametros, unidade, executor):
        return self.session.execute(
            insert(q).values(
                **self.valores(
                    dict(
                        origem=origem,
                        parametros=parametros,
                        unidade_id=unidade,
                        id_executor=executor,
                        inicio=agora_utc(),
                        status="executando",
                    )
                )
            )
        ).lastrowid

    def dar_acesso(self, pid, unidade, origem):
        from sqlalchemy.dialects.mysql import insert as mi
        from sqlalchemy.dialects.sqlite import insert as si

        valores = self.valores(
            dict(id_publicacao=pid, unidade_id=unidade, origem=origem)
        )
        if self.session.get_bind().dialect.name == "mysql":
            stmt = mi(acesso).values(**valores).on_duplicate_key_update(id=acesso.c.id)
        else:
            stmt = si(acesso).values(**valores).on_conflict_do_nothing()
        self.session.execute(stmt)
        from gestaolegal.services.djen_contexto_service import DjenContextoService

        DjenContextoService().sincronizar_publicacao(pid)

    def resultado(self, consulta, pid):
        query = (
            self.session.execute(self.escopo(select(q).where(q.c.id == consulta), q))
            .mappings()
            .one()
        )
        self.dar_acesso(pid, query["unidade_id"], query["origem"])
        self.registrar_origem(pid, query)
        stmt = self.escopo(
            select(r.c.id).where(r.c.id_consulta == consulta, r.c.id_publicacao == pid),
            r,
        )
        if self.session.execute(stmt).first() is None:
            self.session.execute(
                insert(r).values(
                    **self.valores(dict(id_consulta=consulta, id_publicacao=pid))
                )
            )

    def registrar_origem(self, pid, consulta):
        """Grava por qual nome, OAB ou processo a consulta trouxe a publicação."""
        tipo = {"parte": "nome", "oab": "oab", "processo": "processo"}.get(consulta["origem"])
        parametros = consulta["parametros"] or {}
        valor = next((parametros[k] for k in ("valor", "nome", "oab", "numero") if parametros.get(k)), None)
        if not tipo or not valor:
            return
        valor = " ".join(valor.split()).upper()
        if tipo == "processo":
            valor = normalizar_cnj(valor) or valor
        monitor = self.session.execute(
            self.escopo(
                select(monitores.c.id, monitores.c.tribunais).where(
                    monitores.c.unidade_id == consulta["unidade_id"],
                    monitores.c.tipo == ("parte" if tipo == "nome" else tipo),
                    monitores.c.valor == valor,
                ),
                monitores,
            )
        ).first()
        # Só é do monitor a publicação de um tribunal que ele consulta: a busca
        # manual sem tribunal pelo mesmo nome traz também os outros tribunais.
        if monitor and monitor.tribunais:
            tribunal = self.session.execute(
                self.escopo(select(p.c.sigla_tribunal).where(p.c.id == pid), p)
            ).scalar()
            if tribunal not in monitor.tribunais:
                monitor = None
        dados = dict(
            id_monitor=monitor and monitor.id,
            automatica=consulta["modo"] == "automatico" or consulta["id_executor"] is None,
            estimada=False,
            registrada_em=agora_utc(),
        )
        from sqlalchemy.dialects.mysql import insert as mi
        from sqlalchemy.dialects.sqlite import insert as si

        chave = dict(id_publicacao=pid, unidade_id=consulta["unidade_id"], tipo=tipo, valor=valor)
        valores = self.valores({**chave, **dados})
        if self.session.get_bind().dialect.name == "mysql":
            stmt = mi(origem).values(**valores).on_duplicate_key_update(id=origem.c.id)
        else:
            stmt = si(origem).values(**valores).on_conflict_do_nothing()
        self.session.execute(stmt)
        # A captura real substitui a origem deduzida.
        self.session.execute(
            self.escopo(
                update(origem).where(
                    origem.c.estimada.is_(True),
                    *(origem.c[k] == v for k, v in chave.items()),
                ),
                origem,
            ).values(**dados)
        )

    def origens(self, ids, unidade, com_monitor=False):
        """Origens das publicações na unidade, por id da publicação."""
        resultado = {pid: [] for pid in ids}
        if not ids:
            return resultado
        colunas = [origem.c.id_publicacao, origem.c.tipo, origem.c.valor, origem.c.automatica, origem.c.estimada]
        if com_monitor:
            colunas.append(origem.c.id_monitor)
        stmt = self.escopo(
            select(*colunas)
            .where(origem.c.id_publicacao.in_(ids), origem.c.unidade_id == unidade)
            .order_by(origem.c.tipo, origem.c.valor),
            origem,
        )
        for row in self.session.execute(stmt).mappings():
            dados = dict(row)
            resultado[dados.pop("id_publicacao")].append(dados)
        return resultado

    def origens_disponiveis(self, unidade):
        """Nomes e OABs que já trouxeram publicações, para o filtro."""
        # Processos ficam de fora: são centenas e já têm o filtro por número.
        stmt = self.escopo(
            select(origem.c.tipo, origem.c.valor)
            .where(origem.c.unidade_id == unidade, origem.c.tipo.in_(["nome", "oab"]))
            .distinct()
            .order_by(origem.c.tipo, origem.c.valor),
            origem,
        )
        return [dict(row) for row in self.session.execute(stmt).mappings()]

    def atualizar_consulta(self, consulta, **valores):
        self.session.execute(
            self.escopo(update(q).where(q.c.id == consulta), q).values(**valores)
        )

    def finalizar_consulta(self, consulta, status):
        self.session.execute(
            self.escopo(update(q).where(q.c.id == consulta), q).values(
                status=status,
                fim=agora_utc(),
            )
        )

    def contagens(self):
        stmt = self.escopo(
            select(
                c.c.rotulo,
                c.c.origem,
                func.count().label("total"),
                func.count(p.c.texto_plano).label("com_texto"),
            )
            .select_from(
                p.join(
                    c, (c.c.id_publicacao == p.c.id) & (c.c.tenant_id == p.c.tenant_id)
                )
            )
            .group_by(c.c.rotulo, c.c.origem),
            p,
            c,
        )
        return [dict(row) for row in self.session.execute(stmt).mappings()]

    def para_exportar(self, rotulos):
        ultimo = 0
        while True:
            rows = (
                self.session.execute(
                    self._select()
                    .where(c.c.rotulo.in_(rotulos), p.c.id > ultimo)
                    .order_by(p.c.id)
                    .limit(500)
                )
                .mappings()
                .all()
            )
            if not rows:
                return
            for row in rows:
                yield dict(row)
            ultimo = rows[-1]["id"]
