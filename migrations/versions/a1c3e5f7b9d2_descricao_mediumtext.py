"""Descrição do caso e da orientação jurídica em MEDIUMTEXT (16 MB).

As duas descrições passam a ser HTML do editor de texto rico; TEXT (64 KB)
ficaria curto. O limite de gravação está em gestaolegal/utils/texto_rico.py.

Usa MODIFY lendo o esquema real: charset, collation, NULL e comentário de cada
coluna continuam os mesmos (MODIFY sem CHARACTER SET cairia no padrão da
tabela). Cada ALTER reescreve a tabela e recusa gravação enquanto isso: rode
com a API parada. Reexecutar só altera o que ainda for TEXT.

Downgrade volta a TEXT e recusa se alguma descrição passar de 65.535 bytes
(seria cortada).
"""

import sqlalchemy as sa
from alembic import op

revision = "a1c3e5f7b9d2"
down_revision = "f3a5b7c9d1e2"
branch_labels = None
depends_on = None

COLUNAS = (("casos", "descricao"), ("orientacao_juridica", "descricao"))

ESQUEMA = sa.text(
    "SELECT DATA_TYPE, CHARACTER_SET_NAME, COLLATION_NAME, IS_NULLABLE, "
    "QUOTE(COLUMN_COMMENT) FROM information_schema.COLUMNS "
    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :tabela AND COLUMN_NAME = :coluna"
)


def _modificar(de: str, para: str) -> None:
    conn = op.get_bind()
    if conn.dialect.name != "mysql":
        return  # Fora do MySQL, TEXT já não tem esse teto.
    for tabela, coluna in COLUNAS:
        tipo, charset, collation, nulavel, comentario = conn.execute(
            ESQUEMA, {"tabela": tabela, "coluna": coluna}
        ).one()
        if tipo.lower() != de:
            continue
        if para == "text":
            maior = conn.exec_driver_sql(
                f"SELECT COALESCE(MAX(LENGTH(`{coluna}`)), 0) FROM `{tabela}`"
            ).scalar()
            if maior > 65535:
                raise RuntimeError(
                    f"{tabela}.{coluna} tem texto de {maior} bytes; TEXT comporta 65535. "
                    "Encurte esses registros antes do downgrade."
                )
        sql = (
            f"ALTER TABLE `{tabela}` MODIFY `{coluna}` {para.upper()} "
            f"CHARACTER SET {charset} COLLATE {collation} "
            + ("NULL" if nulavel == "YES" else "NOT NULL")
            + f" COMMENT {comentario}"
        )
        conn.exec_driver_sql(sql.replace("%", "%%"))


def upgrade() -> None:
    _modificar("text", "mediumtext")


def downgrade() -> None:
    _modificar("mediumtext", "text")
