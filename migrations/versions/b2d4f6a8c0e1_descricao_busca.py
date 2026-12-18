"""Coluna `descricao_busca` (texto puro) em casos e orientacao_juridica.

A descrição passou a ser HTML (revisão a1c3e5f7b9d2); `ilike` sobre o HTML não
acha "Pedido de alimentos" quando "alimentos" está em negrito, e casa nomes de
tags. A busca passa a olhar esta coluna, gravada junto com a descrição pelos
inputs (`DescricaoRica.descricao_busca`).

Upgrade: cria a coluna (MEDIUMTEXT NULL, com o charset e a collation da
`descricao` da mesma tabela) e a preenche, em lotes, com
`descricao_em_texto(descricao)`. Reexecutar só cria o que falta e só preenche
linhas ainda nulas. Linha sem a coluna preenchida continua achável: a busca cai
na `descricao` original (repositories/repository.py, `busca_descricao`).

Downgrade: remove a coluna (é derivada; nada se perde).
"""

import sqlalchemy as sa
from alembic import op

revision = "b2d4f6a8c0e1"
down_revision = "a1c3e5f7b9d2"
branch_labels = None
depends_on = None

TABELAS = ("casos", "orientacao_juridica")
LOTE = 500


def upgrade() -> None:
    # A conversão é a mesma da gravação (uma definição só, para a busca não divergir).
    # Importada aqui: `alembic heads` carrega este arquivo sem o pacote no path.
    from gestaolegal.utils.texto_rico import descricao_em_texto

    conn = op.get_bind()
    inspetor = sa.inspect(conn)
    for tabela in TABELAS:
        if "descricao_busca" not in {c["name"] for c in inspetor.get_columns(tabela)}:
            if conn.dialect.name == "mysql":
                charset, collation = conn.execute(
                    sa.text(
                        "SELECT CHARACTER_SET_NAME, COLLATION_NAME FROM information_schema.COLUMNS "
                        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t AND COLUMN_NAME = 'descricao'"
                    ),
                    {"t": tabela},
                ).one()
                conn.exec_driver_sql(
                    f"ALTER TABLE `{tabela}` ADD COLUMN `descricao_busca` MEDIUMTEXT "
                    f"CHARACTER SET {charset} COLLATE {collation} NULL AFTER `descricao`"
                )
            else:
                op.add_column(tabela, sa.Column("descricao_busca", sa.Text(), nullable=True))

        t = sa.table(tabela, sa.column("id"), sa.column("descricao"), sa.column("descricao_busca"))
        ultimo = 0
        while True:
            linhas = conn.execute(
                sa.select(t.c.id, t.c.descricao)
                .where(t.c.id > ultimo, t.c.descricao_busca.is_(None), t.c.descricao.is_not(None))
                .order_by(t.c.id)
                .limit(LOTE)
            ).all()
            if not linhas:
                break
            for id_, descricao in linhas:
                conn.execute(
                    t.update().where(t.c.id == id_).values(descricao_busca=descricao_em_texto(descricao))
                )
            ultimo = linhas[-1][0]


def downgrade() -> None:
    for tabela in TABELAS:
        op.drop_column(tabela, "descricao_busca")
