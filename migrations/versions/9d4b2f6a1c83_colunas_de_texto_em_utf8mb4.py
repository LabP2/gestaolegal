"""Converte para utf8mb4 as colunas de texto ainda em latin1 (#191).

A conexão é utf8mb4. Nas colunas criadas em `latin1_general_ci`, um caractere
fora do latin1 dava erro 1366 na gravação e 1267 na busca e no login.

Usa MODIFY, e não CONVERT TO, para não trocar TEXT por MEDIUMTEXT. Cada tabela é
reescrita e recusa gravação enquanto isso: rode com a API e os workers parados.
Lê o esquema real, então reexecutar depois de uma interrupção só converte o que
falta.
"""

from itertools import groupby

import sqlalchemy as sa
from alembic import op

revision = "9d4b2f6a1c83"
down_revision = "7c3e9a1f5b24"
branch_labels = None
depends_on = None

COLUNAS_LATIN1 = sa.text(
    "SELECT TABLE_NAME, COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, "
    "IF(COLUMN_DEFAULT IS NULL, NULL, QUOTE(COLUMN_DEFAULT)), QUOTE(COLUMN_COMMENT) "
    "FROM information_schema.COLUMNS "
    "WHERE TABLE_SCHEMA = DATABASE() AND CHARACTER_SET_NAME = 'latin1' "
    "ORDER BY TABLE_NAME, ORDINAL_POSITION"
)


def upgrade() -> None:
    conn = op.get_bind()
    linhas = conn.execute(COLUNAS_LATIN1).all()
    # Uma instrução por tabela: cada ALTER reescreve a tabela inteira.
    for tabela, colunas in groupby(linhas, key=lambda linha: linha[0]):
        alteracoes = ", ".join(
            f"MODIFY `{nome}` {tipo} CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci "
            + ("NULL" if nulavel == "YES" else "NOT NULL")
            + (f" DEFAULT {padrao}" if padrao is not None else "")
            + f" COMMENT {comentario}"
            for _, nome, tipo, nulavel, padrao, comentario in colunas
        )
        conn.exec_driver_sql(f"ALTER TABLE `{tabela}` {alteracoes}".replace("%", "%%"))


def downgrade() -> None:
    # Mantém UTF-8: voltar a latin1 perderia caracteres gravados após o upgrade.
    pass
