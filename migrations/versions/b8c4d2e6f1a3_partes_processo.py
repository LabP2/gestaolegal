"""Cadastro de partes do processo, etapa aditiva (docs/plano-partes-processo.md, §6.1).

- Cria `partes`, `parte_nomes` e `auditoria_cadastro`.
- `processo_partes` ganha `id_parte` e `lado`; `id_atendido` passa a aceitar
  nulo (legado, removido na fase 5). CHECK de `polo` e `lado`.
- Backfill: uma parte por atendido que aparece em `processo_partes`, em
  `casos_atendidos` de caso com processo ou em `atendido_nomes`; os atendidos
  de cada processo de caso viram vínculo `representado`; as linhas antigas
  recebem o lado pela comparação de polos (§6.1.4), ou NULL para revisão.
- Copia `atendido_nomes` para `parte_nomes`. Nada é apagado.
- Cada parte e cada vínculo criados ou classificados registram
  `auditoria_cadastro` com `origem = 'migracao'`.
- Valida ao final (§6.1.6) e aborta com RuntimeError se algo não fechar.

`posicao_assistido` em produção tem "autor", "Autor", "reu" e "Réu": a
comparação ignora caixa e acento.

O downgrade recusa quando já existe vínculo ou parte que não veio de
atendido: voltar exigiria apagar dados, e isso é decisão humana.

Só MySQL: o SQLite dos testes usa `create_all` com o `tables.py`.
"""

import json
import unicodedata
from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op

revision = "b8c4d2e6f1a3"
down_revision = "a7e3c1d9f042"
branch_labels = None
depends_on = None

POLO_DA_POSICAO = {"autor": "ativo", "reu": "passivo", "interessado": "outro", "terceiro": "outro"}
OPOSTO = {"ativo": "passivo", "passivo": "ativo"}


def normalizar_chave(texto: str | None) -> str:
    """Cópia de gestaolegal.utils.texto.normalizar_chave (migration não importa o app)."""
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFKD", texto or "") if not unicodedata.combining(c)
    )
    return " ".join(sem_acento.casefold().split())


def polo_da_posicao(posicao: str | None) -> str | None:
    return POLO_DA_POSICAO.get(normalizar_chave(posicao))


def lado_inicial(polo: str | None, posicao: str | None) -> str | None:
    """§6.1.4: mesmo polo do assistido → representado; oposto → adversario;
    qualquer lado indeterminado → None (revisão manual)."""
    do_assistido = polo_da_posicao(posicao)
    if polo not in OPOSTO or do_assistido not in OPOSTO:
        return None
    return "representado" if polo == do_assistido else "adversario"


def tipo_do_atendido(cnpj: str | None, pj_constituida: str | None) -> str:
    if any(c.isdigit() for c in cnpj or "") or normalizar_chave(pj_constituida) == "sim":
        return "juridica"
    return "fisica"


def _criar_tabelas() -> None:
    op.create_table(
        "partes",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("tipo", sa.String(15), nullable=False),
        sa.Column("id_atendido", sa.Integer, nullable=True),
        sa.Column("nome", sa.String(150), nullable=True),
        sa.Column("cpf", sa.String(11), nullable=True),
        sa.Column("cnpj", sa.String(14), nullable=True),
        sa.Column("obs", sa.Text, nullable=True),
        sa.Column("criado_em", sa.DateTime, nullable=False),
        sa.Column("id_criado_por", sa.Integer, nullable=True),
        sa.Column("tenant_id", sa.Integer, nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], name="fk_partes_tenant"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_partes_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "id_atendido", name="uq_partes_tenant_atendido"),
        sa.UniqueConstraint("tenant_id", "cpf", name="uq_partes_tenant_cpf"),
        sa.UniqueConstraint("tenant_id", "cnpj", name="uq_partes_tenant_cnpj"),
        sa.CheckConstraint(
            "(id_atendido IS NOT NULL AND nome IS NULL AND cpf IS NULL AND cnpj IS NULL)"
            " OR (id_atendido IS NULL AND nome IS NOT NULL AND TRIM(nome) <> '')",
            name="ck_partes_origem",
        ),
        sa.CheckConstraint(
            "tipo IN ('fisica','juridica','orgao_publico')", name="ck_partes_tipo"
        ),
        sa.CheckConstraint("cpf IS NULL OR cnpj IS NULL", name="ck_partes_documento"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "id_atendido"],
            ["atendidos.tenant_id", "atendidos.id"],
            name="fkt_partes_id_atendido",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "id_criado_por"],
            ["usuarios.tenant_id", "usuarios.id"],
            name="fkt_partes_id_criado_por",
        ),
    )
    op.create_index("ix_partes_tenant_id", "partes", ["tenant_id"])

    op.create_table(
        "parte_nomes",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("id_parte", sa.Integer, nullable=False),
        sa.Column("nome", sa.String(150), nullable=False),
        sa.Column("nome_normalizado", sa.String(150), nullable=False),
        sa.Column("tenant_id", sa.Integer, nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], name="fk_parte_nomes_tenant"),
        sa.UniqueConstraint(
            "tenant_id", "id_parte", "nome_normalizado", name="uq_parte_nomes_tenant_nome"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "id_parte"],
            ["partes.tenant_id", "partes.id"],
            name="fkt_parte_nomes_id_parte",
        ),
    )
    op.create_index("ix_parte_nomes_tenant_id", "parte_nomes", ["tenant_id"])
    op.create_index(
        "ix_parte_nomes_tenant_normalizado", "parte_nomes", ["tenant_id", "nome_normalizado"]
    )

    op.create_table(
        "auditoria_cadastro",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("unidade_id", sa.Integer, nullable=True),
        sa.Column("id_usuario", sa.Integer, nullable=True),
        sa.Column("entidade", sa.String(20), nullable=False),
        sa.Column("id_entidade", sa.Integer, nullable=False),
        sa.Column("id_parte", sa.Integer, nullable=True),
        sa.Column("origem", sa.String(20), nullable=False),
        sa.Column("acao", sa.String(30), nullable=False),
        sa.Column("antes", sa.JSON, nullable=True),
        sa.Column("depois", sa.JSON, nullable=True),
        sa.Column("criado_em", sa.DateTime, nullable=False),
        sa.Column("tenant_id", sa.Integer, nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_auditoria_cadastro_tenant"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "unidade_id"],
            ["unidades.tenant_id", "unidades.id"],
            name="fkt_auditoria_cadastro_unidade_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "id_usuario"],
            ["usuarios.tenant_id", "usuarios.id"],
            name="fkt_auditoria_cadastro_id_usuario",
        ),
    )
    op.create_index("ix_auditoria_cadastro_tenant_id", "auditoria_cadastro", ["tenant_id"])
    op.create_index("ix_auditoria_cadastro_id_parte", "auditoria_cadastro", ["id_parte"])


def _alterar_processo_partes() -> None:
    op.execute(
        "ALTER TABLE `processo_partes` "
        "MODIFY COLUMN id_atendido INT NULL, "
        "ADD COLUMN id_parte INT NULL AFTER id_atendido, "
        "ADD COLUMN lado VARCHAR(15) NULL AFTER polo, "
        "ADD CONSTRAINT uq_processo_partes_tenant_id_parte "
        "UNIQUE (tenant_id, id_processo, id_parte), "
        "ADD CONSTRAINT fkt_processo_partes_id_parte "
        "FOREIGN KEY (tenant_id, id_parte) REFERENCES partes (tenant_id, id), "
        "ADD CONSTRAINT ck_processo_partes_polo "
        "CHECK (polo IS NULL OR polo IN ('ativo','passivo','outro')), "
        "ADD CONSTRAINT ck_processo_partes_lado "
        "CHECK (lado IS NULL OR lado IN ('representado','adversario','interessado'))"
    )


def _auditar(bind, tenant_id, entidade, id_entidade, id_parte, acao, depois, agora):
    bind.execute(
        sa.text(
            "INSERT INTO auditoria_cadastro (tenant_id, unidade_id, id_usuario, entidade, "
            "id_entidade, id_parte, origem, acao, antes, depois, criado_em) VALUES "
            "(:t, NULL, NULL, :e, :ie, :ip, 'migracao', :a, NULL, :d, :c)"
        ),
        dict(t=tenant_id, e=entidade, ie=id_entidade, ip=id_parte, a=acao,
             d=json.dumps(depois, ensure_ascii=False), c=agora),
    )


def _contar(bind, sql: str) -> int:
    return int(bind.execute(sa.text(sql)).scalar() or 0)


def migrar_dados(bind) -> dict[str, int]:
    """Backfill e validação (§6.1, passos 2 a 6). Idempotente: não duplica."""
    agora = datetime.now(timezone.utc).replace(tzinfo=None)
    linhas_antes = _contar(bind, "SELECT COUNT(*) FROM processo_partes")
    resumo = dict.fromkeys(
        ("partes", "vinculos_caso", "representado", "adversario", "pendente", "nomes"), 0
    )

    # 2. Uma parte por tenant + atendido.
    atendidos = bind.execute(sa.text(
        "SELECT a.tenant_id, a.id, a.cnpj, a.pj_constituida FROM atendidos a "
        "WHERE (a.tenant_id, a.id) IN ("
        "  SELECT tenant_id, id_atendido FROM processo_partes WHERE id_atendido IS NOT NULL"
        "  UNION SELECT ca.tenant_id, ca.id_atendido FROM casos_atendidos ca"
        "    JOIN processos p ON p.id_caso = ca.id_caso AND p.tenant_id = ca.tenant_id"
        "    WHERE ca.id_atendido IS NOT NULL"
        "  UNION SELECT tenant_id, id_atendido FROM atendido_nomes)"
        " AND NOT EXISTS (SELECT 1 FROM partes pa"
        "   WHERE pa.tenant_id = a.tenant_id AND pa.id_atendido = a.id)"
        " ORDER BY a.tenant_id, a.id"
    )).all()
    for tenant_id, id_atendido, cnpj, pj in atendidos:
        tipo = tipo_do_atendido(cnpj, pj)
        id_parte = bind.execute(
            sa.text(
                "INSERT INTO partes (tenant_id, tipo, id_atendido, criado_em) "
                "VALUES (:t, :tipo, :a, :c)"
            ),
            dict(t=tenant_id, tipo=tipo, a=id_atendido, c=agora),
        ).lastrowid
        _auditar(bind, tenant_id, "parte", id_parte, id_parte, "criar",
                 {"id_atendido": id_atendido, "tipo": tipo}, agora)
        resumo["partes"] += 1

    bind.execute(sa.text(
        "UPDATE processo_partes pp JOIN partes pa "
        "ON pa.tenant_id = pp.tenant_id AND pa.id_atendido = pp.id_atendido "
        "SET pp.id_parte = pa.id WHERE pp.id_parte IS NULL"
    ))

    # 4. Linhas existentes: lado pela comparação de polos (antes do passo 3,
    # para que só elas passem por esta regra).
    # Atendido que também é cliente do caso do processo segue o passo 3.
    existentes = bind.execute(sa.text(
        "SELECT pp.id, pp.tenant_id, pp.id_parte, pp.polo, p.posicao_assistido, "
        "EXISTS (SELECT 1 FROM casos_atendidos ca WHERE ca.tenant_id = p.tenant_id "
        "  AND ca.id_caso = p.id_caso AND ca.id_atendido = pp.id_atendido) AS do_caso "
        "FROM processo_partes pp JOIN processos p "
        "ON p.id = pp.id_processo AND p.tenant_id = pp.tenant_id "
        "WHERE pp.lado IS NULL ORDER BY pp.id"
    )).all()
    for id_vinculo, tenant_id, id_parte, polo, posicao, do_caso in existentes:
        if do_caso:
            lado, polo, regra = "representado", polo or polo_da_posicao(posicao), "atendido_do_caso"
        else:
            lado, regra = lado_inicial(polo, posicao), "polo_vs_posicao"
        if lado:
            bind.execute(
                sa.text("UPDATE processo_partes SET lado = :l, polo = :p WHERE id = :i"),
                dict(l=lado, p=polo, i=id_vinculo),
            )
        resumo[lado or "pendente"] += 1
        _auditar(bind, tenant_id, "processo_parte", id_vinculo, id_parte, "classificar",
                 {"polo": polo, "lado": lado, "regra": regra}, agora)

    # 3. Processos de caso: cada atendido do caso vira representado.
    do_caso = bind.execute(sa.text(
        "SELECT DISTINCT p.tenant_id, p.id, ca.id_atendido, pa.id, p.posicao_assistido "
        "FROM processos p "
        "JOIN casos_atendidos ca ON ca.id_caso = p.id_caso AND ca.tenant_id = p.tenant_id "
        "JOIN partes pa ON pa.tenant_id = ca.tenant_id AND pa.id_atendido = ca.id_atendido "
        "WHERE NOT EXISTS (SELECT 1 FROM processo_partes pp WHERE pp.tenant_id = p.tenant_id "
        "  AND pp.id_processo = p.id AND pp.id_parte = pa.id) "
        "ORDER BY p.id, ca.id_atendido"
    )).all()
    for tenant_id, id_processo, id_atendido, id_parte, posicao in do_caso:
        polo = polo_da_posicao(posicao)
        id_vinculo = bind.execute(
            sa.text(
                "INSERT INTO processo_partes (tenant_id, id_processo, id_atendido, id_parte, "
                "polo, lado) VALUES (:t, :p, :a, :pa, :polo, 'representado')"
            ),
            dict(t=tenant_id, p=id_processo, a=id_atendido, pa=id_parte, polo=polo),
        ).lastrowid
        _auditar(bind, tenant_id, "processo_parte", id_vinculo, id_parte, "criar",
                 {"polo": polo, "lado": "representado", "regra": "atendido_do_caso"}, agora)
        resumo["vinculos_caso"] += 1

    # 5. Variações do nome.
    nomes = bind.execute(sa.text(
        "SELECT an.tenant_id, pa.id, an.nome FROM atendido_nomes an "
        "JOIN partes pa ON pa.tenant_id = an.tenant_id AND pa.id_atendido = an.id_atendido "
        "ORDER BY an.id"
    )).all()
    esperados = set()
    for tenant_id, id_parte, nome in nomes:
        chave = normalizar_chave(nome)
        esperados.add((tenant_id, id_parte, chave))
        inserido = bind.execute(
            sa.text(
                "INSERT IGNORE INTO parte_nomes (tenant_id, id_parte, nome, nome_normalizado) "
                "VALUES (:t, :p, :n, :k)"
            ),
            dict(t=tenant_id, p=id_parte, n=nome, k=chave),
        )
        if inserido.rowcount:
            resumo["nomes"] += 1

    # 6. Validação.
    erros = []
    linhas_depois = _contar(bind, "SELECT COUNT(*) FROM processo_partes")
    if linhas_depois != linhas_antes + resumo["vinculos_caso"]:
        erros.append(f"processo_partes: {linhas_antes} + {resumo['vinculos_caso']} != {linhas_depois}")
    if n := _contar(bind, "SELECT COUNT(*) FROM processo_partes WHERE id_parte IS NULL"):
        erros.append(f"{n} vínculo(s) sem id_parte")
    if n := _contar(bind,
        "SELECT COUNT(*) FROM processo_partes pp JOIN partes pa ON pa.id = pp.id_parte "
        "WHERE pa.tenant_id <> pp.tenant_id OR NOT (pa.id_atendido <=> pp.id_atendido)"):
        erros.append(f"{n} vínculo(s) com parte de outro tenant ou outro atendido")
    if n := _contar(bind,
        "SELECT COUNT(*) FROM (SELECT tenant_id, id_atendido FROM partes "
        "WHERE id_atendido IS NOT NULL GROUP BY tenant_id, id_atendido HAVING COUNT(*) > 1) d"):
        erros.append(f"{n} atendido(s) com mais de uma parte")
    total_nomes = _contar(bind, "SELECT COUNT(*) FROM parte_nomes")
    if total_nomes < len(esperados) or _contar(bind, "SELECT COUNT(*) FROM atendido_nomes") != len(nomes):
        erros.append(f"parte_nomes: {total_nomes} para {len(esperados)} variações distintas")
    if n := _contar(bind,
        "SELECT COUNT(*) FROM processos p JOIN casos_atendidos ca "
        "ON ca.id_caso = p.id_caso AND ca.tenant_id = p.tenant_id AND ca.id_atendido IS NOT NULL "
        "WHERE NOT EXISTS (SELECT 1 FROM processo_partes pp WHERE pp.tenant_id = p.tenant_id "
        "AND pp.id_processo = p.id AND pp.id_atendido = ca.id_atendido)"):
        erros.append(f"{n} atendido(s) de caso sem vínculo no processo")
    if erros:
        raise RuntimeError("Migração das partes não fechou: " + "; ".join(erros))
    resumo["linhas_antes"], resumo["linhas_depois"] = linhas_antes, linhas_depois
    return resumo


def upgrade() -> None:
    bind = op.get_bind()
    _criar_tabelas()
    _alterar_processo_partes()
    resumo = migrar_dados(bind)
    print(f"partes_processo: {resumo}")


def downgrade() -> None:
    bind = op.get_bind()
    if _contar(bind, "SELECT COUNT(*) FROM partes WHERE id_atendido IS NULL") or _contar(
        bind, "SELECT COUNT(*) FROM processo_partes WHERE id_atendido IS NULL"
    ):
        raise RuntimeError(
            "Há partes sem atendido: o downgrade as apagaria. Decisão humana."
        )
    # Os vínculos de processo de caso criados aqui ficam: o código anterior
    # mostra `processo_partes` e completa com o caso sem repetir o atendido.
    op.execute(
        "ALTER TABLE `processo_partes` "
        "DROP CHECK ck_processo_partes_lado, DROP CHECK ck_processo_partes_polo, "
        "DROP FOREIGN KEY fkt_processo_partes_id_parte"
    )
    op.execute(
        "ALTER TABLE `processo_partes` "
        "DROP INDEX uq_processo_partes_tenant_id_parte, "
        "DROP INDEX fkt_processo_partes_id_parte, "
        "DROP COLUMN lado, DROP COLUMN id_parte, MODIFY COLUMN id_atendido INT NOT NULL"
    )
    op.drop_table("auditoria_cadastro")
    op.drop_table("parte_nomes")
    op.drop_table("partes")
