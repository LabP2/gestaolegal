"""Origem de cada publicação do DJEN: por qual nome, OAB ou processo chegou.

O acervo anterior é preenchido em duas etapas, idempotentes:

1. pelos logs de consulta ainda retidos (`djen_consulta_resultados`), que
   dizem exatamente qual consulta trouxe a publicação (`estimada` falso);
2. o que sobrar, por dedução: destinatários, advogados/OAB e número do
   processo comparados aos monitores da unidade (`estimada` verdadeiro).

Pares publicação-unidade sem nenhuma das duas ficam sem origem.
"""

import json
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op

revision = "c5d6e7f8a9b0"
down_revision = "a7b8c9d0e1f2"
branch_labels = None
depends_on = None

TIPOS = {"parte": "nome", "oab": "oab", "processo": "processo"}

origens = sa.table(
    "djen_publicacao_origens",
    *(
        sa.column(nome)
        for nome in (
            "tenant_id", "id_publicacao", "unidade_id", "id_monitor", "tipo",
            "valor", "automatica", "estimada", "registrada_em",
        )
    ),
)


def _json(valor):
    return json.loads(valor) if isinstance(valor, (str, bytes)) else (valor or {})


def _normal(texto):
    """Maiúsculas, sem acento e com espaços simples, para comparar nomes."""
    sem_acento = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore")
    return " ".join(sem_acento.decode().upper().split())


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


def casa(tipo, valor, publicacao):
    """A publicação traz o nome, a OAB ou o número monitorado?"""
    if tipo == "processo":
        return publicacao["numero_processo"] == valor
    if tipo == "oab":
        numero, _, uf = valor.partition("/")
        return any(
            str(a.get("numero_oab") or "").lstrip("0") == numero.lstrip("0")
            and str(a.get("uf_oab") or "").upper() == uf
            for a in _json(publicacao["advogados"]) or []
        )
    procurado = _normal(valor)
    return any(
        procurado in _normal(d.get("nome")) for d in _json(publicacao["destinatarios"]) or []
    )


def preencher(bind):
    """Grava as origens que faltam. Devolve as contagens da carga."""
    agora = datetime.now(timezone.utc).replace(tzinfo=None)
    monitores = {}
    por_unidade = defaultdict(list)
    for m in bind.execute(
        sa.text("SELECT id, tenant_id, unidade_id, tipo, valor FROM djen_monitoramentos")
    ).mappings():
        tipo = TIPOS[m["tipo"]]
        monitores[(m["tenant_id"], m["unidade_id"], tipo, m["valor"])] = m["id"]
        por_unidade[(m["tenant_id"], m["unidade_id"])].append((tipo, m["valor"]))
    existentes = {
        tuple(r)
        for r in bind.execute(
            sa.text(
                "SELECT tenant_id, id_publicacao, unidade_id, tipo, valor "
                "FROM djen_publicacao_origens"
            )
        )
    }
    novas = []

    def incluir(tenant, pid, unidade, tipo, valor, automatica, estimada, quando):
        chave = (tenant, pid, unidade, tipo, valor)
        if chave in existentes:
            return
        existentes.add(chave)
        novas.append(
            dict(
                tenant_id=tenant, id_publicacao=pid, unidade_id=unidade, tipo=tipo,
                valor=valor, id_monitor=monitores.get((tenant, unidade, tipo, valor)),
                automatica=automatica, estimada=estimada, registrada_em=quando or agora,
            )
        )

    for r in bind.execute(
        sa.text(
            "SELECT q.tenant_id, r.id_publicacao, q.unidade_id, q.origem, q.parametros, "
            "q.modo, q.id_executor, q.inicio FROM djen_consulta_resultados r "
            "JOIN djen_consultas q ON q.id = r.id_consulta AND q.tenant_id = r.tenant_id "
            "ORDER BY q.inicio"
        )
    ).mappings():
        origem = tipo_valor(r["origem"], _json(r["parametros"]))
        if origem:
            automatica = r["modo"] == "automatico" or r["id_executor"] is None
            incluir(r["tenant_id"], r["id_publicacao"], r["unidade_id"], *origem,
                    automatica, False, r["inicio"])
    exatas = len(novas)

    publicacoes = {
        (p["tenant_id"], p["id"]): p
        for p in bind.execute(
            sa.text(
                "SELECT id, tenant_id, numero_processo, destinatarios, advogados, "
                "capturada_em FROM djen_publicacoes"
            )
        ).mappings()
    }
    pares = set(
        tuple(r)
        for r in bind.execute(
            sa.text(
                "SELECT tenant_id, id_publicacao, unidade_id FROM djen_publicacao_unidades "
                "UNION SELECT tenant_id, id_publicacao, unidade_id FROM djen_comunicacoes"
            )
        )
    )
    com_origem = {chave[:3] for chave in existentes}
    for tenant, pid, unidade in sorted(pares - com_origem):
        publicacao = publicacoes[(tenant, pid)]
        for tipo, valor in por_unidade[(tenant, unidade)]:
            if casa(tipo, valor, publicacao):
                incluir(tenant, pid, unidade, tipo, valor, True, True,
                        publicacao["capturada_em"])
    for inicio in range(0, len(novas), 500):
        bind.execute(origens.insert(), novas[inicio : inicio + 500])

    com_origem = {chave[:2] for chave in existentes}
    return dict(
        exatas=exatas,
        estimadas=len(novas) - exatas,
        sem_origem=len(set(publicacoes) - com_origem),
    )


def upgrade():
    op.create_table(
        "djen_publicacao_origens",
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
    op.create_index(
        "ix_djen_pub_origem_valor",
        "djen_publicacao_origens",
        ["tenant_id", "unidade_id", "tipo", "valor"],
    )
    contagem = preencher(op.get_bind())
    print(
        "djen_publicacao_origens: {exatas} pelos logs de consulta, {estimadas} "
        "estimadas, {sem_origem} publicações sem origem".format(**contagem)
    )


def downgrade():
    op.drop_table("djen_publicacao_origens")
