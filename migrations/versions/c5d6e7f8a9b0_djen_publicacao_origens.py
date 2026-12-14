"""Origem de cada publicação do DJEN: por qual nome, OAB ou processo chegou.

O acervo anterior é preenchido em duas etapas:

1. pelos logs de consulta ainda retidos (`djen_consulta_resultados`), que
   dizem exatamente qual consulta trouxe a publicação (`estimada` falso);
2. por dedução, para todo par publicação-unidade: destinatários (no tribunal
   do monitor), advogados/OAB e número do processo comparados aos monitores
   da unidade (`estimada` verdadeiro). O que já veio pelo log fica exato; os
   demais monitores que trariam a publicação entram como estimadas.

A carga anda em lotes, cada um gravado em sua própria transação, e o INSERT
ignora a chave já existente segundo a collation do banco: no MySQL
`JOSE DA SILVA` e `JOSÉ DA SILVA` são a mesma origem, e fica a primeira.

Retomada: se a carga falhar ou for interrompida, a tabela fica criada e a
revisão não é marcada. Corrigida a causa, basta repetir o `upgrade`: a tabela
e o índice existentes são mantidos e a carga continua sem duplicar nada.

Limite: não há histórico da configuração dos monitores. Um monitor removido
do cadastro ou uma busca manual cujo log expirou não são recuperáveis.
"""

import json
import time
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

revision = "c5d6e7f8a9b0"
down_revision = "a7b8c9d0e1f2"
branch_labels = None
depends_on = None

TABELA = "djen_publicacao_origens"
INDICE = "ix_djen_pub_origem_valor"
TIPOS = {"parte": "nome", "oab": "oab", "processo": "processo"}
LOTE = 500

origens = sa.table(
    TABELA,
    *(
        sa.column(nome)
        for nome in (
            "id", "tenant_id", "id_publicacao", "unidade_id", "id_monitor", "tipo",
            "valor", "automatica", "estimada", "registrada_em",
        )
    ),
)


def _json(valor):
    return json.loads(valor) if isinstance(valor, (str, bytes)) else valor


def _normal(texto):
    """Maiúsculas, sem acento e com espaços simples, para comparar nomes."""
    sem_acento = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore")
    return " ".join(sem_acento.decode().upper().split())


def _oab(numero, uf):
    return str(numero or "").lstrip("0"), str(uf or "").upper()


def tipo_valor(origem, parametros):
    """(tipo, valor) da origem de uma consulta, como a captura grava."""
    tipo = TIPOS.get(origem)
    valor = next(
        (parametros[k] for k in ("valor", "nome", "oab", "numero") if parametros.get(k)),
        None,
    )
    if not tipo or not valor:
        return None
    valor = " ".join(valor.split()).upper()
    if tipo == "processo":
        digitos = "".join(c for c in valor if c.isdigit())
        valor = digitos if len(digitos) == 20 else valor
    return tipo, valor


PROMOVIDAS = ("id_monitor", "automatica", "registrada_em")


def _gravar(bind, linhas, exatas=False):
    """INSERT por chave única, comparada pelo banco, em fatias de até LOTE.

    Na chave já ocupada nada muda, salvo quando `exatas` chegam sobre uma
    origem estimada: ela é promovida a exata com os dados do log. Uma
    estimativa nunca sobrescreve uma origem gravada.
    """
    for inicio in range(0, len(linhas), LOTE):
        # Um INSERT por fatia: em autocommit, um commit (e um fsync) por fatia.
        fatia = linhas[inicio : inicio + LOTE]
        if bind.dialect.name == "mysql":
            stmt = mysql_insert(origens).values(fatia)
            if exatas:
                estimada = origens.c.estimada
                # O MySQL aplica as atribuições em ordem: `estimada` por último.
                stmt = stmt.on_duplicate_key_update([
                    *((c, sa.func.if_(estimada, stmt.inserted[c], origens.c[c])) for c in PROMOVIDAS),
                    ("estimada", sa.func.if_(estimada, stmt.inserted.estimada, estimada)),
                ])
            else:
                stmt = stmt.on_duplicate_key_update(tipo=origens.c.tipo)  # no-op
        else:
            stmt = sqlite_insert(origens).values(fatia)
            if exatas:
                stmt = stmt.on_conflict_do_update(
                    index_elements=["tenant_id", "id_publicacao", "unidade_id", "tipo", "valor"],
                    set_={c: stmt.excluded[c] for c in (*PROMOVIDAS, "estimada")},
                    where=origens.c.estimada.is_(True),
                )
            else:
                stmt = stmt.on_conflict_do_nothing()
        bind.execute(stmt)


class Monitores:
    """Candidatos por unidade, indexados por número, OAB e nome."""

    def __init__(self, bind):
        self.ids = {}
        self.processos = defaultdict(set)
        self.oabs = defaultdict(dict)
        self.nomes = defaultdict(list)
        for m in bind.execute(
            sa.text(
                "SELECT id, tenant_id, unidade_id, tipo, valor, tribunais "
                "FROM djen_monitoramentos"
            )
        ).mappings():
            unidade = (m["tenant_id"], m["unidade_id"])
            tipo = TIPOS[m["tipo"]]
            self.ids.setdefault((*unidade, tipo, m["valor"]), m["id"])
            if tipo == "processo":
                self.processos[unidade].add(m["valor"])
            elif tipo == "oab":
                numero, _, uf = m["valor"].partition("/")
                self.oabs[unidade][_oab(numero, uf)] = m["valor"]
            else:
                tribunais = {t.upper() for t in _json(m["tribunais"]) or []}
                self.nomes[unidade].append((_normal(m["valor"]), m["valor"], tribunais))

    def casados(self, unidade, publicacao):
        """(tipo, valor) dos monitores da unidade que trariam a publicação."""
        if publicacao["numero_processo"] in self.processos[unidade]:
            yield "processo", publicacao["numero_processo"]
        oabs = self.oabs[unidade]
        for adv in _json(publicacao["advogados"]) or []:
            valor = oabs.get(_oab(adv.get("numero_oab"), adv.get("uf_oab")))
            if valor:
                yield "oab", valor
        if self.nomes[unidade]:
            nomes = [_normal(d.get("nome")) for d in _json(publicacao["destinatarios"]) or []]
            tribunal = (publicacao["sigla_tribunal"] or "").upper()
            for procurado, valor, tribunais in self.nomes[unidade]:
                # O monitor de nome só consulta os tribunais escolhidos.
                if (not tribunais or tribunal in tribunais) and any(
                    procurado in nome for nome in nomes
                ):
                    yield "nome", valor


def _pelos_logs(bind, monitores, agora):
    ultimo = 0
    while True:
        rows = bind.execute(
            sa.text(
                "SELECT r.id, q.tenant_id, r.id_publicacao, q.unidade_id, q.origem, "
                "q.parametros, q.modo, q.id_executor, q.inicio "
                "FROM djen_consulta_resultados r JOIN djen_consultas q "
                "ON q.id = r.id_consulta AND q.tenant_id = r.tenant_id "
                "WHERE r.id > :ultimo ORDER BY r.id LIMIT :lote"
            ),
            dict(ultimo=ultimo, lote=LOTE),
        ).mappings().all()
        if not rows:
            return
        linhas = []
        for r in rows:
            origem = tipo_valor(r["origem"], _json(r["parametros"]) or {})
            if origem:
                tenant, unidade = r["tenant_id"], r["unidade_id"]
                linhas.append(dict(
                    tenant_id=tenant, id_publicacao=r["id_publicacao"], unidade_id=unidade,
                    tipo=origem[0], valor=origem[1],
                    id_monitor=monitores.ids.get((tenant, unidade, *origem)),
                    automatica=r["modo"] == "automatico" or r["id_executor"] is None,
                    estimada=False, registrada_em=r["inicio"] or agora,
                ))
        _gravar(bind, linhas, exatas=True)
        ultimo = rows[-1]["id"]


def _por_deducao(bind, monitores, agora):
    contagem = dict(pares_sem_origem=0, sem_origem=0)
    ultimo = (0, 0)
    while True:
        ids = bind.execute(
            sa.text(
                "SELECT tenant_id, id FROM djen_publicacoes "
                "WHERE tenant_id > :t OR (tenant_id = :t AND id > :i) "
                "ORDER BY tenant_id, id LIMIT :lote"
            ),
            dict(t=ultimo[0], i=ultimo[1], lote=LOTE),
        ).all()
        if not ids:
            return contagem
        ultimo = tuple(ids[-1])
        por_tenant = defaultdict(list)
        for tenant, pid in ids:
            por_tenant[tenant].append(pid)
        for tenant, pids in por_tenant.items():
            filtro = dict(t=tenant, ids=pids)
            pares = {
                tuple(r)
                for tabela in ("djen_publicacao_unidades", "djen_comunicacoes")
                for r in bind.execute(
                    sa.text(
                        f"SELECT id_publicacao, unidade_id FROM {tabela} "
                        "WHERE tenant_id = :t AND id_publicacao IN :ids"
                    ).bindparams(sa.bindparam("ids", expanding=True)),
                    filtro,
                )
            }
            com_origem = {
                tuple(r)
                for r in bind.execute(
                    sa.text(
                        f"SELECT DISTINCT id_publicacao, unidade_id FROM {TABELA} "
                        "WHERE tenant_id = :t AND id_publicacao IN :ids"
                    ).bindparams(sa.bindparam("ids", expanding=True)),
                    filtro,
                )
            }
            # Todo par é deduzido, mesmo com origem exata: os monitores que
            # também o trariam entram como estimadas. Assim a retomada completa
            # um par gravado pela metade antes da falha, ainda que um log tenha
            # promovido parte dele; o INSERT não duplica nem rebaixa o gravado.
            publicacoes = {}
            if pares:
                publicacoes = {
                    p["id"]: p
                    for p in bind.execute(
                        sa.text(
                            "SELECT id, numero_processo, sigla_tribunal, destinatarios, "
                            "advogados, capturada_em FROM djen_publicacoes "
                            "WHERE tenant_id = :t AND id IN :ids"
                        ).bindparams(sa.bindparam("ids", expanding=True)),
                        dict(t=tenant, ids=sorted({pid for pid, _ in pares})),
                    ).mappings()
                }
            linhas = []
            for pid, unidade in sorted(pares):
                publicacao = publicacoes[pid]
                achados = dict.fromkeys(monitores.casados((tenant, unidade), publicacao))
                if achados:
                    com_origem.add((pid, unidade))
                elif (pid, unidade) not in com_origem:
                    contagem["pares_sem_origem"] += 1
                for tipo, valor in achados:
                    linhas.append(dict(
                        tenant_id=tenant, id_publicacao=pid, unidade_id=unidade,
                        tipo=tipo, valor=valor,
                        id_monitor=monitores.ids.get((tenant, unidade, tipo, valor)),
                        automatica=True, estimada=True,
                        registrada_em=publicacao["capturada_em"] or agora,
                    ))
            _gravar(bind, linhas)
            contagem["sem_origem"] += len(set(pids) - {pid for pid, _ in com_origem})


def preencher(bind):
    """Grava as origens que faltam, em lotes. Devolve as contagens finais.

    `exatas`/`estimadas`: linhas na tabela ao fim da carga;
    `pares_sem_origem`: pares publicação-unidade sem nenhuma origem;
    `sem_origem`: publicações sem origem em unidade alguma.
    """
    agora = datetime.now(timezone.utc).replace(tzinfo=None)
    monitores = Monitores(bind)
    _pelos_logs(bind, monitores, agora)
    contagem = _por_deducao(bind, monitores, agora)
    na_tabela = dict(
        bind.execute(sa.text(f"SELECT estimada, COUNT(*) FROM {TABELA} GROUP BY estimada")).all()
    )
    return dict(
        # False == 0 e True == 1 como chave: vale para MySQL e SQLite.
        exatas=na_tabela.get(0, 0), estimadas=na_tabela.get(1, 0), **contagem
    )


def upgrade():
    bind = op.get_bind()
    inspetor = sa.inspect(bind)
    if not inspetor.has_table(TABELA):
        op.create_table(
            TABELA,
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("id_publicacao", sa.Integer, nullable=False),
            sa.Column("id_monitor", sa.Integer, nullable=True),
            sa.Column("tipo", sa.String(10), nullable=False),
            sa.Column("valor", sa.String(150), nullable=False),
            sa.Column("automatica", sa.Boolean, nullable=False),
            sa.Column("estimada", sa.Boolean, nullable=False, server_default="0"),
            sa.Column("registrada_em", sa.DateTime, nullable=False),
            sa.Column("unidade_id", sa.Integer, nullable=False, index=True),
            sa.Column("tenant_id", sa.Integer, nullable=False, index=True),
            sa.UniqueConstraint(
                "tenant_id", "id_publicacao", "unidade_id", "tipo", "valor",
                name="uq_djen_pub_origem",
            ),
            sa.ForeignKeyConstraint(
                ["tenant_id", "id_publicacao"],
                ["djen_publicacoes.tenant_id", "djen_publicacoes.id"],
                name="fkt_djen_publicacao_origens_id_publicacao",
            ),
            sa.ForeignKeyConstraint(
                ["tenant_id", "unidade_id"],
                ["unidades.tenant_id", "unidades.id"],
                name="fkt_djen_publicacao_origens_unidade_id",
            ),
            sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
            sa.CheckConstraint(
                "tipo IN ('nome', 'oab', 'processo')", name="ck_djen_pub_origem_tipo"
            ),
        )
        inspetor = sa.inspect(bind)
    if INDICE not in {i["name"] for i in inspetor.get_indexes(TABELA)}:
        op.create_index(INDICE, TABELA, ["tenant_id", "unidade_id", "tipo", "valor"])
    inicio = time.monotonic()
    # Cada lote é gravado e confirmado à parte: nada de uma transação longa.
    with op.get_context().autocommit_block():
        contagem = preencher(bind)
    print(
        "djen_publicacao_origens: {exatas} pelos logs de consulta, {estimadas} "
        "estimadas, {pares_sem_origem} pares publicação-unidade e {sem_origem} "
        "publicações sem origem".format(**contagem)
        + f" ({time.monotonic() - inicio:.1f}s)"
    )


def downgrade():
    op.drop_table(TABELA)
