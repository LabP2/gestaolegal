"""Sugestão de relevância do DJEN: troca os contextos por um modelo por unidade.

docs/plano-djen-sugestao-relevancia.md, seção 7.

Upgrade (cada passo confere `has_table` e os índices de cada tabela, então
repetir depois de uma falha no meio continua de onde parou; DDL no MySQL não é
transacional):

1. imprime, por tenant, quantas linhas há nas cinco tabelas de contextos;
2. remove `djen_contexto_historico`, `djen_publicacao_contextos`,
   `djen_treinos`, `djen_modelos` e `djen_contextos`, nessa ordem;
3. cria `djen_sugestao_treinos` (a fila), `djen_sugestao_modelos` e
   `djen_sugestoes`, com nomes novos para que código ou tabela antigos nunca
   se confundam com os novos.

Perde-se no upgrade: contextos, rótulos e histórico por contexto (decisões
humanas que não se regeneram), treinos e modelos antigos. Faça o backup das
cinco tabelas antes (`mysqldump ... djen_contextos djen_publicacao_contextos
djen_contexto_historico djen_treinos djen_modelos`) e pare o `djen-ml-worker`
antes do `migrate`: o worker antigo lê essas tabelas a cada 15 s e um treino em
curso seguraria o DROP em espera de metadata lock.

Downgrade: reversão de ESTRUTURA, não de dados. Remove as três tabelas novas
(modelos, treinos e sugestões se regeneram treinando de novo) e recria as
cinco antigas vazias, com as colunas, tipos, índices e FKs da revisão
anterior (só a ordem das colunas pode diferir). Para voltar
com os dados, restaure o backup nas tabelas recriadas.

`djen_classificacoes`, `djen_classificacao_historico`, publicações,
comunicações, acessos, origens, processos e eventos não mudam.
"""

import hashlib

import sqlalchemy as sa
from alembic import op
from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
)

revision = "f3a5b7c9d1e2"
down_revision = "d6e7f8a9b0c1"
branch_labels = None
depends_on = None

ANTIGAS = (
    "djen_contexto_historico",
    "djen_publicacao_contextos",
    "djen_treinos",
    "djen_modelos",
    "djen_contextos",
)
NOVAS = ("djen_sugestoes", "djen_sugestao_modelos", "djen_sugestao_treinos")


# Cópias congeladas dos helpers de gestaolegal/database/tables.py: a migration
# não pode mudar se o código da aplicação mudar.
def coluna_unidade():
    return Column("unidade_id", Integer, nullable=False, index=True)


def coluna_tenant():
    return Column("tenant_id", Integer, ForeignKey("tenants.id"), nullable=False, index=True)


def unica_tenant_id(tabela):
    return UniqueConstraint("tenant_id", "id", name=f"uq_{tabela}_tenant_id_id")


def fk_tenant(tabela, coluna, alvo, ondelete=None):
    nome = f"fkt_{tabela}_{coluna}"
    if len(nome) > 64:
        nome = f"{nome[:55]}_{hashlib.sha1(nome.encode()).hexdigest()[:8]}"
    return ForeignKeyConstraint(
        ["tenant_id", coluna], [f"{alvo}.tenant_id", f"{alvo}.id"], name=nome, ondelete=ondelete
    )


def _metadata():
    """MetaData com as tabelas referenciadas, só para resolver as FKs."""
    metadata = MetaData()
    for nome in ("tenants", "unidades", "usuarios", "djen_publicacoes"):
        Table(nome, metadata, Column("id", Integer, primary_key=True), Column("tenant_id", Integer))
    return metadata


def tabelas_antigas():
    metadata = _metadata()
    djen_contextos = Table(
        'djen_contextos', metadata,
        Column('id', Integer, primary_key=True),
        Column('nome', String(150), nullable=False),
        Column('descricao', Text),
        Column('criterios', JSON),
        Column('versao', Integer, nullable=False, server_default='1'),
        Column('avaliacoes_versao', Integer, nullable=False, server_default='0'),
        Column('revisoes', JSON),
        Column('nomes', JSON, nullable=False),
        Column('tribunais', JSON, nullable=False),
        Column('criado_em', DateTime, nullable=False),
        Column('treino_status', String(20), nullable=False, server_default='ocioso'),
        Column('treino_token', String(36)),
        Column('treino_erro', String(500)),
        Column('treino_solicitado_em', DateTime),
        Column('treino_iniciado_em', DateTime),
        Column('treino_finalizado_em', DateTime),
        coluna_unidade(), coluna_tenant(),
        unica_tenant_id('djen_contextos'),
        fk_tenant('djen_contextos', 'unidade_id', 'unidades'),
    )
    djen_modelos = Table(
        'djen_modelos', metadata,
        Column('id', Integer, primary_key=True),
        Column('contexto_id', Integer, nullable=False),
        Column('criado_em', DateTime, nullable=False),
        Column('artefato', JSON, nullable=False),
        Column('metricas', JSON, nullable=False),
        coluna_tenant(), unica_tenant_id('djen_modelos'),
        fk_tenant('djen_modelos', 'contexto_id', 'djen_contextos'),
    )
    djen_publicacao_contextos = Table(
        'djen_publicacao_contextos', metadata,
        Column('id', Integer, primary_key=True),
        Column('id_publicacao', Integer, nullable=False),
        Column('contexto_id', Integer, nullable=False),
        Column('ativo', Boolean, nullable=False, server_default='1'),
        Column('rotulo', String(20), nullable=False),
        Column('origem', String(30), nullable=False),
        Column('id_rotulado_por', Integer, nullable=True),
        Column('rotulado_em', DateTime, nullable=True),
        Column('modelo_id', Integer, nullable=True),
        Column('sugestao', String(20), nullable=True),
        Column('probabilidade', String(24), nullable=True),
        coluna_tenant(), unica_tenant_id('djen_publicacao_contextos'),
        UniqueConstraint('tenant_id', 'id_publicacao', 'contexto_id', name='uq_djen_pub_contexto'),
        Index('ix_djen_contexto_rotulo', 'tenant_id', 'contexto_id', 'rotulo'),
        CheckConstraint("rotulo IN ('relevante','irrelevante','nao_classificado')", name='ck_djen_ctx_rotulo'),
        fk_tenant('djen_publicacao_contextos', 'id_publicacao', 'djen_publicacoes'),
        fk_tenant('djen_publicacao_contextos', 'contexto_id', 'djen_contextos'),
        fk_tenant('djen_publicacao_contextos', 'id_rotulado_por', 'usuarios'),
        fk_tenant('djen_publicacao_contextos', 'modelo_id', 'djen_modelos'),
    )
    djen_contexto_historico = Table(
        'djen_contexto_historico', metadata,
        Column('id', Integer, primary_key=True),
        Column('relacao_id', Integer, nullable=False),
        Column('rotulo_anterior', String(20), nullable=False),
        Column('rotulo', String(20), nullable=False),
        Column('origem', String(30), nullable=False),
        Column('id_rotulado_por', Integer, nullable=True),
        Column('rotulado_em', DateTime, nullable=False),
        Column('modelo_id', Integer, nullable=True),
        Column('sugestao', String(20), nullable=True),
        # Estado da relação antes da mudança; permite reverter sem inferir a origem.
        Column('origem_anterior', String(30), nullable=True),
        Column('id_rotulado_por_anterior', Integer, nullable=True),
        Column('rotulado_em_anterior', DateTime, nullable=True),
        coluna_tenant(),
        fk_tenant('djen_contexto_historico', 'relacao_id', 'djen_publicacao_contextos'),
        fk_tenant('djen_contexto_historico', 'id_rotulado_por', 'usuarios'),
        fk_tenant('djen_contexto_historico', 'modelo_id', 'djen_modelos'),
    )

    # Uma linha por pedido; logs e métricas pertencem à execução, não ao estado atual da tela.
    djen_treinos = Table(
        'djen_treinos', metadata,
        Column('id', Integer, primary_key=True),
        Column('contexto_id', Integer, nullable=False),
        Column('token', String(36), nullable=False),
        Column('status', String(20), nullable=False),
        Column('etapa', String(80), nullable=False),
        Column('etapas_concluidas', Integer, nullable=False, server_default='0'),
        Column('solicitado_em', DateTime, nullable=False),
        Column('iniciado_em', DateTime),
        Column('finalizado_em', DateTime),
        Column('contexto_snapshot', JSON, nullable=False),
        Column('logs', JSON, nullable=False),
        Column('metricas', JSON),
        Column('modelo_id', Integer),
        Column('erro', String(500)),
        coluna_tenant(), unica_tenant_id('djen_treinos'),
        UniqueConstraint('tenant_id', 'token', name='uq_djen_treino_token'),
        Index('ix_djen_treino_contexto', 'tenant_id', 'contexto_id', 'id'),
        fk_tenant('djen_treinos', 'contexto_id', 'djen_contextos'),
        fk_tenant('djen_treinos', 'modelo_id', 'djen_modelos'),
    )
    return [metadata.tables[n] for n in reversed(ANTIGAS)]


def tabelas_novas():
    metadata = _metadata()
    djen_sugestao_treinos = Table(
        "djen_sugestao_treinos",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("token", String(36), nullable=False),
        Column("ativo", Boolean, nullable=True),
        Column("motivo", String(12), nullable=False),  # automatico | manual
        Column("id_solicitado_por", Integer, nullable=True),
        # na_fila | executando | concluido | insuficiente | erro
        Column("status", String(15), nullable=False),
        Column("etapa", String(80), nullable=False),
        Column("etapas_concluidas", Integer, nullable=False, server_default="0"),
        Column("solicitado_em", DateTime, nullable=False),
        Column("iniciado_em", DateTime, nullable=True),
        Column("finalizado_em", DateTime, nullable=True),
        # Maior id de djen_classificacao_historico lido no início: base do gatilho.
        Column("corte_historico_id", Integer, nullable=True),
        Column("logs", JSON, nullable=False),
        Column("metricas", JSON, nullable=True),
        # Recorte reprodutível do treino; nunca sai pela API.
        Column("manifesto", JSON, nullable=True),
        Column("erro", String(500), nullable=True),
        coluna_unidade(),
        coluna_tenant(),
        unica_tenant_id("djen_sugestao_treinos"),
        UniqueConstraint("tenant_id", "token", name="uq_djen_sug_treino_token"),
        UniqueConstraint("tenant_id", "unidade_id", "ativo", name="uq_djen_sug_treino_ativo"),
        Index("ix_djen_sug_treino_unidade", "tenant_id", "unidade_id", "id"),
        fk_tenant("djen_sugestao_treinos", "unidade_id", "unidades"),
        fk_tenant("djen_sugestao_treinos", "id_solicitado_por", "usuarios"),
    )

    # O modelo ativo da unidade é o de maior id.
    djen_sugestao_modelos = Table(
        "djen_sugestao_modelos",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("treino_id", Integer, nullable=False),
        Column("criado_em", DateTime, nullable=False),
        Column("artefato", JSON, nullable=False),  # JSON, nunca pickle
        Column("metricas", JSON, nullable=False),
        coluna_unidade(),
        coluna_tenant(),
        unica_tenant_id("djen_sugestao_modelos"),
        Index("ix_djen_sug_modelo_unidade", "tenant_id", "unidade_id", "id"),
        fk_tenant("djen_sugestao_modelos", "unidade_id", "unidades"),
        fk_tenant("djen_sugestao_modelos", "treino_id", "djen_sugestao_treinos"),
    )

    # Uma sugestão por publicação e unidade. Score nulo: sem texto ("sem sugestão").
    djen_sugestoes = Table(
        "djen_sugestoes",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("id_publicacao", Integer, nullable=False),
        Column("modelo_id", Integer, nullable=False),
        Column("score", Float, nullable=True),
        Column("texto_hash", String(64), nullable=True),
        Column("calculada_em", DateTime, nullable=False),
        coluna_unidade(),
        coluna_tenant(),
        UniqueConstraint("tenant_id", "unidade_id", "id_publicacao", name="uq_djen_sugestao_publicacao"),
        Index("ix_djen_sugestao_ordem", "tenant_id", "unidade_id", "modelo_id", "score"),
        fk_tenant("djen_sugestoes", "id_publicacao", "djen_publicacoes"),
        fk_tenant("djen_sugestoes", "unidade_id", "unidades"),
        fk_tenant("djen_sugestoes", "modelo_id", "djen_sugestao_modelos"),
    )
    return [metadata.tables[n] for n in reversed(NOVAS)]


def _contagens(bind):
    for nome in reversed(ANTIGAS):
        if not sa.inspect(bind).has_table(nome):
            print(f"{nome}: ausente")
            continue
        linhas = bind.execute(
            sa.text(f"SELECT tenant_id, COUNT(*) FROM {nome} GROUP BY tenant_id ORDER BY tenant_id")
        ).all()
        total = sum(n for _, n in linhas)
        detalhe = ", ".join(f"tenant {t}: {n}" for t, n in linhas)
        print(f"{nome}: {total} linha(s)" + (f" ({detalhe})" if detalhe else ""))


def _criar(bind, tabela):
    """Cria a tabela e, à parte, cada índice que falte: o MySQL roda os
    CREATE INDEX depois do CREATE TABLE, e uma queda entre eles deixaria a
    tabela sem índice numa retomada que só olhasse `has_table`."""
    if not sa.inspect(bind).has_table(tabela.name):
        tabela.create(bind)
    existentes = {i["name"] for i in sa.inspect(bind).get_indexes(tabela.name)}
    for indice in tabela.indexes:
        if indice.name not in existentes:
            indice.create(bind)


def upgrade():
    bind = op.get_bind()
    print("Sugestão de relevância: linhas que serão removidas com os contextos")
    _contagens(bind)
    for nome in ANTIGAS:
        if sa.inspect(bind).has_table(nome):
            op.drop_table(nome)
    for tabela in tabelas_novas():
        _criar(bind, tabela)


def downgrade():
    bind = op.get_bind()
    for nome in NOVAS:
        if sa.inspect(bind).has_table(nome):
            op.drop_table(nome)
    for tabela in tabelas_antigas():
        _criar(bind, tabela)
