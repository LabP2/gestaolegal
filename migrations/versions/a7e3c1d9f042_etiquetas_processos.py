"""Etiquetas de processo: catálogo do NPJ e vínculo n-n com processos.

- `etiquetas` (nova): nome, nome normalizado (sem acento, casefold) único por
  tenant, cor opcional da paleta do front.
- `processo_etiquetas` (nova): vínculo processo x etiqueta, FKs compostas com
  o tenant.

Só MySQL: o SQLite dos testes usa `create_all` com o `tables.py`.
"""

import sqlalchemy as sa
from alembic import op

revision = "a7e3c1d9f042"
down_revision = "9d4b2f6a1c83"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "etiquetas",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("nome", sa.String(50), nullable=False),
        sa.Column("nome_normalizado", sa.String(50), nullable=False),
        sa.Column("cor", sa.String(20), nullable=True),
        sa.Column("tenant_id", sa.Integer, nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], name="fk_etiquetas_tenant"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_etiquetas_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "nome_normalizado", name="uq_etiquetas_tenant_nome"),
    )
    op.create_index("ix_etiquetas_tenant_id", "etiquetas", ["tenant_id"])

    op.create_table(
        "processo_etiquetas",
        sa.Column("id_processo", sa.Integer, nullable=False),
        sa.Column("id_etiqueta", sa.Integer, nullable=False),
        sa.Column("tenant_id", sa.Integer, nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_processo_etiquetas_tenant"
        ),
        sa.UniqueConstraint(
            "tenant_id", "id_processo", "id_etiqueta", name="uq_processo_etiquetas_vinculo"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "id_processo"],
            ["processos.tenant_id", "processos.id"],
            name="fkt_processo_etiquetas_id_processo",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "id_etiqueta"],
            ["etiquetas.tenant_id", "etiquetas.id"],
            name="fkt_processo_etiquetas_id_etiqueta",
        ),
    )
    op.create_index("ix_processo_etiquetas_tenant_id", "processo_etiquetas", ["tenant_id"])
    op.create_index(
        "ix_processo_etiquetas_etiqueta", "processo_etiquetas", ["tenant_id", "id_etiqueta"]
    )


def downgrade() -> None:
    op.drop_table("processo_etiquetas")
    op.drop_table("etiquetas")
