"""Generaliza arquivos e pastas no lugar, sem mover bytes.

MySQL 8.0.42 não aceita CHECK que referencie AUTO_INCREMENT (erro 3818).
Decisão aprovada: ciclos, inclusive pai igual ao id, ficam no service;
sem CHECK de pai e sem triggers. Reverter exige ausência de novos donos
ou subpastas. Downgrade antes de voltar à imagem antiga.
"""
import sqlalchemy as sa
from alembic import op

revision = "e5f7a9b1c3d5"
down_revision = "d4e6f8a0b2c3"
branch_labels = None
depends_on = None

DONOS = (("caso", "casos"), ("orientacao", "orientacao_juridica"),
         ("processo", "processos"), ("evento", "eventos"), ("atendido", "atendidos"))


def _sql(sql):
    op.execute(sa.text(sql))


def _drop_fks(tabela):
    for fk in sa.inspect(op.get_bind()).get_foreign_keys(tabela):
        op.drop_constraint(fk["name"], tabela, type_="foreignkey")


def _drop_indices(tabela):
    for index in sa.inspect(op.get_bind()).get_indexes(tabela):
        op.drop_index(index["name"], table_name=tabela)


def _base(tabela):
    _sql(f"ALTER TABLE `{tabela}` ADD INDEX ix_{tabela}_tenant_id (tenant_id), "
         f"ADD CONSTRAINT fk_{tabela}_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id), "
         f"ADD CONSTRAINT fkt_{tabela}_id_criado_por FOREIGN KEY (tenant_id,id_criado_por) REFERENCES usuarios(tenant_id,id)")


def upgrade():
    bind = op.get_bind()
    for descricao, query in (
        ("arquivosCaso sem caso", "SELECT COUNT(*) FROM arquivosCaso WHERE id_caso IS NULL"),
        ("pastasCaso com nome reservado Processos", "SELECT COUNT(*) FROM pastasCaso WHERE nome='Processos'"),
    ):
        total = bind.execute(sa.text(query)).scalar_one()
        if total:
            raise RuntimeError(f"{descricao}: {total} registro(s); corrija antes da migration")
    _drop_fks("arquivosCaso")
    _drop_fks("pastasCaso")
    _drop_indices("arquivosCaso")
    _drop_indices("pastasCaso")
    _sql("RENAME TABLE arquivosCaso TO anexos, pastasCaso TO pastas_anexos")
    for tabela in ("pastas_anexos", "anexos"):
        for dono, _ in DONOS[1:]:
            op.add_column(tabela, sa.Column(f"id_{dono}", sa.Integer, nullable=True))
    op.alter_column("pastas_anexos", "id_caso", existing_type=sa.Integer, nullable=True)
    op.add_column("pastas_anexos", sa.Column("id_pasta_pai", sa.Integer, nullable=True))
    op.add_column("pastas_anexos", sa.Column("id_pai_chave", sa.Integer, sa.Computed("COALESCE(id_pasta_pai, 0)", persisted=True)))
    op.create_unique_constraint("uq_pastas_anexos_tenant_id_id", "pastas_anexos", ["tenant_id", "id"])
    for dono, _ in DONOS:
        op.create_unique_constraint(f"uq_pastas_anexos_{dono}_id", "pastas_anexos", ["tenant_id", f"id_{dono}", "id"])
        op.create_unique_constraint(f"uq_pastas_anexos_{dono}_pai_nome", "pastas_anexos", ["tenant_id", f"id_{dono}", "id_pai_chave", "nome"])
    for tabela, coluna_pasta in (("pastas_anexos", "id_pasta_pai"), ("anexos", "id_pasta")):
        _base(tabela)
        for dono, alvo in DONOS:
            coluna = f"id_{dono}"
            # Índice compartilhado pela FK de dono (prefixo) e de pasta/pai.
            op.create_index(f"ix_{tabela}_{dono}_pasta", tabela, ["tenant_id", coluna, coluna_pasta])
            op.create_foreign_key(f"fkt_{tabela}_{coluna}", tabela, alvo, ["tenant_id", coluna], ["tenant_id", "id"])
            op.create_foreign_key(f"fkt_{tabela}_{dono}_pasta", tabela, "pastas_anexos", ["tenant_id", coluna, coluna_pasta], ["tenant_id", coluna, "id"])
        op.create_check_constraint(f"ck_{tabela}_um_dono", tabela, " + ".join(f"(id_{d} IS NOT NULL)" for d, _ in DONOS)+" = 1")


def downgrade():
    bind = op.get_bind()
    for tabela in ("anexos", "pastas_anexos"):
        filtro = " OR ".join(f"id_{d} IS NOT NULL" for d, _ in DONOS[1:])
        if tabela == "pastas_anexos":
            filtro += " OR id_pasta_pai IS NOT NULL"
        total = bind.execute(sa.text(f"SELECT COUNT(*) FROM {tabela} WHERE {filtro}")).scalar_one()
        if total:
            raise RuntimeError(f"Há {total} registro(s) em {tabela} com novos donos ou subpastas; downgrade recusado")
    for tabela in ("anexos", "pastas_anexos"):
        op.drop_constraint(f"ck_{tabela}_um_dono", tabela, type_="check")
        _drop_fks(tabela)
    for tabela in ("anexos", "pastas_anexos"):
        _drop_indices(tabela)
        for dono, _ in DONOS[1:]:
            op.drop_column(tabela, f"id_{dono}")
    op.drop_column("pastas_anexos", "id_pai_chave")
    op.drop_column("pastas_anexos", "id_pasta_pai")
    op.alter_column("pastas_anexos", "id_caso", existing_type=sa.Integer, nullable=False)
    _sql("RENAME TABLE anexos TO arquivosCaso, pastas_anexos TO pastasCaso")
    op.create_unique_constraint("uq_pastasCaso_tenant_id_id", "pastasCaso", ["tenant_id", "id"])
    op.create_unique_constraint("uq_pastasCaso_caso_nome", "pastasCaso", ["tenant_id", "id_caso", "nome"])
    for tabela in ("pastasCaso", "arquivosCaso"):
        _base(tabela)
        op.create_foreign_key(f"fkt_{tabela}_id_caso", tabela, "casos", ["tenant_id", "id_caso"], ["tenant_id", "id"], ondelete="CASCADE")
    op.create_foreign_key("fkt_arquivosCaso_id_pasta", "arquivosCaso", "pastasCaso", ["tenant_id", "id_pasta"], ["tenant_id", "id"])
