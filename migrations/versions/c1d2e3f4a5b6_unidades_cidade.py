"""Coluna `cidade` em `unidades`: padrão do local de assinatura dos documentos gerados.

Nullable e sem preenchimento: cada NPJ informa a cidade na tela de unidades.
Enquanto vazia, o formulário do documento usa o último local digitado no
navegador.
"""

import sqlalchemy as sa
from alembic import op

revision = "c1d2e3f4a5b6"
down_revision = "f3a5b7c9d1e2"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("unidades", sa.Column("cidade", sa.String(100), nullable=True))


def downgrade():
    op.drop_column("unidades", "cidade")
