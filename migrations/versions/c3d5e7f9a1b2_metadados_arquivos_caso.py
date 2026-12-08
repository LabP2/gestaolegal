"""Metadados dos anexos do caso: nome de exibição, tamanho, data e autor.

Colunas nulas, sem backfill: os anexos anteriores continuam mostrando o nome
derivado da referência (sem acentos) e ficam sem tamanho, data e autor. O
autor nulo significa que só os gerentes de anexos renomeiam.

`nome` é utf8mb4 explícito, como `arquivosEvento.link_arquivo`: a tabela veio
da 2.0 e pode ter outro charset padrão.
"""

from alembic import op

revision = "c3d5e7f9a1b2"
down_revision = "b8c4d2e6f1a3"
branch_labels = None
depends_on = None

FK = "fkt_arquivosCaso_id_criado_por"


def upgrade() -> None:
    op.execute(
        "ALTER TABLE `arquivosCaso` "
        "ADD COLUMN nome VARCHAR(255) CHARACTER SET utf8mb4 "
        "COLLATE utf8mb4_0900_ai_ci NULL, "
        "ADD COLUMN tamanho BIGINT NULL, "
        "ADD COLUMN criado_em DATETIME NULL, "
        "ADD COLUMN id_criado_por INT NULL, "
        f"ADD CONSTRAINT {FK} FOREIGN KEY (tenant_id, id_criado_por) "
        "REFERENCES usuarios (tenant_id, id)"
    )


def downgrade() -> None:
    op.execute(f"ALTER TABLE `arquivosCaso` DROP FOREIGN KEY {FK}")
    op.execute(
        "ALTER TABLE `arquivosCaso` DROP INDEX " + FK + ", "
        "DROP COLUMN id_criado_por, DROP COLUMN criado_em, "
        "DROP COLUMN tamanho, DROP COLUMN nome"
    )
