"""Coluna `ativo` em `partes`: a parte inativa sai do seletor, sem apagar nada.

A chave fica na lista de partes, como a de atendidos. Todas as partes
existentes nascem ativas.
"""

import sqlalchemy as sa
from alembic import op

revision = "a7b8c9d0e1f2"
down_revision = "f6a8b0c2d4e6"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "partes", sa.Column("ativo", sa.Boolean, nullable=False, server_default="1")
    )


def downgrade():
    op.drop_column("partes", "ativo")
