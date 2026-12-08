"""Pastas na aba Arquivos do caso: um nível só, sem subpasta.

- Cria `pastasCaso` (nome único por caso; a collation utf8mb4_0900_ai_ci
  ignora caixa e acento).
- `arquivosCaso` ganha `id_pasta`, nulo = raiz. Sem backfill: os anexos
  existentes ficam na raiz.
- A FK de `id_pasta` não tem ON DELETE: o banco recusa excluir pasta que
  ainda tem arquivo, a mesma regra do service. A aplicação não apaga caso
  fisicamente; quem apagar à mão precisa tirar os arquivos antes.

Aditiva: o código anterior ignora as duas coisas.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision = "d4e6f8a0b2c3"
down_revision = "c3d5e7f9a1b2"
branch_labels = None
depends_on = None

FK_PASTA = "fkt_arquivosCaso_id_pasta"


def upgrade() -> None:
    op.create_table(
        "pastasCaso",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("id_caso", sa.Integer, nullable=False),
        sa.Column(
            "nome",
            mysql.VARCHAR(255, charset="utf8mb4", collation="utf8mb4_0900_ai_ci"),
            nullable=False,
        ),
        sa.Column("criado_em", sa.DateTime, nullable=False),
        sa.Column("id_criado_por", sa.Integer, nullable=True),
        sa.Column("tenant_id", sa.Integer, nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], name="fk_pastasCaso_tenant"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_pastasCaso_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "id_caso", "nome", name="uq_pastasCaso_caso_nome"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "id_caso"],
            ["casos.tenant_id", "casos.id"],
            name="fkt_pastasCaso_id_caso",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "id_criado_por"],
            ["usuarios.tenant_id", "usuarios.id"],
            name="fkt_pastasCaso_id_criado_por",
        ),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_0900_ai_ci",
    )
    op.create_index("ix_pastasCaso_tenant_id", "pastasCaso", ["tenant_id"])
    op.execute(
        "ALTER TABLE `arquivosCaso` "
        "ADD COLUMN id_pasta INT NULL, "
        f"ADD CONSTRAINT {FK_PASTA} FOREIGN KEY (tenant_id, id_pasta) "
        "REFERENCES `pastasCaso` (tenant_id, id)"
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.execute(sa.text("SELECT COUNT(*) FROM `pastasCaso`")).scalar():
        raise RuntimeError(
            "Há pastas criadas: o downgrade perderia a organização dos arquivos. "
            "Decisão humana."
        )
    op.execute(f"ALTER TABLE `arquivosCaso` DROP FOREIGN KEY {FK_PASTA}")
    op.execute(f"ALTER TABLE `arquivosCaso` DROP INDEX {FK_PASTA}, DROP COLUMN id_pasta")
    op.drop_table("pastasCaso")
