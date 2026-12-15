"""Vínculo do nome monitorado com a parte por chave estrangeira.

`djen_monitoramentos.id_parte` (nulo, FK composta para `partes`): cada nome
monitorado aponta para no máximo uma parte; uma parte pode ter vários nomes.
Até aqui o vínculo era deduzido pela grafia (variação em `parte_nomes` ou
nome principal, pela chave sem acento nem caixa).

Carga: o monitor por nome que casa, pela mesma regra da tela (parte ativa,
sem atendido ou com atendido da unidade do monitor), com exatamente uma
parte recebe `id_parte`. Mais de uma parte (homônimos) fica nulo e entra na
contagem de ambíguos impressa no fim. Repetir a carga não muda o que já tem
`id_parte`.

Origem manual (migration c5d6e7f8a9b0 e gravação até aqui): a busca manual
pelo mesmo tipo e valor de um monitor gravava o `id_monitor` dele sem olhar
o tribunal. A origem manual de publicação de tribunal fora da lista do monitor
(quando ela não é vazia) perde o `id_monitor`; tipo, valor e o restante ficam.
Critério: tribunal da publicação e tribunais atuais do monitor. O log da
consulta (`djen_consultas.parametros.tribunal`) não decide: tem retenção, e a
busca sem tribunal é justamente o caso a corrigir.

Sem ondelete: a FK composta não admite SET NULL (tenant_id é NOT NULL) e a
parte nunca é apagada, só desativada.
"""

import json
import unicodedata
from collections import defaultdict

import sqlalchemy as sa
from alembic import op

revision = "d6e7f8a9b0c1"
down_revision = "c5d6e7f8a9b0"
branch_labels = None
depends_on = None

FK = "fkt_djen_monitoramentos_id_parte"


def chave(texto):
    """Cópia de `gestaolegal.utils.texto.normalizar_chave` (a migration não importa o app)."""
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFKD", texto or "") if not unicodedata.combining(c)
    )
    return " ".join(sem_acento.casefold().split())


def preencher(bind):
    """Grava `id_parte` nos monitores sem ambiguidade; devolve (vinculados, ambiguos)."""
    monitores = bind.execute(sa.text(
        "SELECT id, tenant_id, unidade_id, valor FROM djen_monitoramentos"
        " WHERE tipo = 'parte' AND id_parte IS NULL"
    )).all()
    if not monitores:
        return 0, 0
    # (tenant, chave) -> {id_parte}; id_parte -> unidade do atendido (None: sem atendido).
    por_chave = defaultdict(set)
    unidade_da_parte = {}
    for tenant, id_parte, unidade, nome in bind.execute(sa.text(
        "SELECT p.tenant_id, p.id, a.unidade_id, COALESCE(a.nome, p.nome) FROM partes p"
        " LEFT JOIN atendidos a ON a.id = p.id_atendido AND a.tenant_id = p.tenant_id"
        " WHERE p.ativo = 1"
    )):
        unidade_da_parte[id_parte] = unidade
        por_chave[(tenant, chave(nome))].add(id_parte)
    for tenant, id_parte, normalizado in bind.execute(sa.text(
        "SELECT tenant_id, id_parte, nome_normalizado FROM parte_nomes"
    )):
        if id_parte in unidade_da_parte:  # só parte ativa
            por_chave[(tenant, normalizado)].add(id_parte)
    vinculados = ambiguos = 0
    for id_monitor, tenant, unidade, valor in monitores:
        partes = [
            p for p in por_chave.get((tenant, chave(valor)), ())
            if unidade_da_parte[p] in (None, unidade)
        ]
        if len(partes) > 1:
            ambiguos += 1
        elif partes:
            bind.execute(
                sa.text("UPDATE djen_monitoramentos SET id_parte = :p WHERE id = :id"),
                dict(p=partes[0], id=id_monitor),
            )
            vinculados += 1
    return vinculados, ambiguos


def corrigir_origens(bind):
    """Tira o `id_monitor` da origem manual de tribunal que o monitor não consulta."""
    linhas = bind.execute(sa.text(
        "SELECT o.id, m.tribunais, p.sigla_tribunal FROM djen_publicacao_origens o"
        " JOIN djen_monitoramentos m ON m.id = o.id_monitor AND m.tenant_id = o.tenant_id"
        " JOIN djen_publicacoes p ON p.id = o.id_publicacao AND p.tenant_id = o.tenant_id"
        " WHERE o.automatica = 0"
    )).all()
    ids = []
    for id_origem, tribunais, sigla in linhas:
        if isinstance(tribunais, str):
            tribunais = json.loads(tribunais)
        if tribunais and sigla not in tribunais:
            ids.append(id_origem)
    for i in range(0, len(ids), 500):
        bind.execute(
            sa.text("UPDATE djen_publicacao_origens SET id_monitor = NULL WHERE id IN :ids")
            .bindparams(sa.bindparam("ids", expanding=True)),
            dict(ids=ids[i:i + 500]),
        )
    return len(ids)


def upgrade():
    op.add_column("djen_monitoramentos", sa.Column("id_parte", sa.Integer, nullable=True))
    op.create_foreign_key(
        FK, "djen_monitoramentos", "partes", ["tenant_id", "id_parte"], ["tenant_id", "id"]
    )
    vinculados, ambiguos = preencher(op.get_bind())
    print(f"djen_monitoramentos.id_parte: {vinculados} vinculados, {ambiguos} ambíguos (nulos)")
    print(f"djen_publicacao_origens: {corrigir_origens(op.get_bind())} origens manuais sem monitor")


def downgrade():
    op.drop_constraint(FK, "djen_monitoramentos", type_="foreignkey")
    op.drop_column("djen_monitoramentos", "id_parte")
