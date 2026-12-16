"""Migration da sugestão de relevância: troca idempotente e downgrade de estrutura."""

import importlib
import json
from pathlib import Path

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy.dialects import mysql, sqlite
from sqlalchemy.schema import CreateIndex, CreateTable

from gestaolegal.database.tables import metadata

migration = importlib.import_module("migrations.versions.f3a5b7c9d1e2_djen_sugestao_relevancia")
CONGELADO = json.loads((Path(__file__).parent / "dados" / "djen_contextos_esquema.json").read_text())


def ddl(tabela, dialeto):
    return [str(CreateTable(tabela).compile(dialect=dialeto)).strip()] + sorted(
        str(CreateIndex(i).compile(dialect=dialeto)).strip() for i in tabela.indexes
    )


def test_downgrade_recria_a_estrutura_exata_da_revisao_anterior():
    for nome, dialeto in (("mysql", mysql.dialect()), ("sqlite", sqlite.dialect())):
        recriadas = {t.name: ddl(t, dialeto) for t in migration.tabelas_antigas()}
        assert recriadas == CONGELADO[nome]


def test_tabelas_novas_iguais_as_do_codigo():
    for dialeto in (mysql.dialect(), sqlite.dialect()):
        for tabela in migration.tabelas_novas():
            assert ddl(tabela, dialeto) == ddl(metadata.tables[tabela.name], dialeto)


def _rodar(conn, passo):
    with Operations.context(MigrationContext.configure(conn)):
        getattr(migration, passo)()


def _tabelas(conn):
    return set(sa.inspect(conn).get_table_names())


def test_upgrade_idempotente_e_downgrade_sem_tocar_classificacoes(capsys):
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        # Banco da revisão anterior: tudo do código, sem as novas, com as antigas.
        for tabela in metadata.sorted_tables:
            if tabela.name not in migration.NOVAS:
                tabela.create(conn)
        for tabela in migration.tabelas_antigas():
            tabela.create(conn)
        conn.exec_driver_sql("INSERT INTO djen_contextos (id, tenant_id, unidade_id, nome, nomes, tribunais, criado_em) "
                             "VALUES (1, 1, 1, 'Contexto', '[]', '[]', '2026-01-01')")
        conn.exec_driver_sql("INSERT INTO djen_classificacoes (id, id_publicacao, rotulo, origem, tenant_id) "
                             "VALUES (1, 1, 'relevante', 'busca_parte', 1)")

        _rodar(conn, "upgrade")
        assert "djen_contextos: 1 linha(s) (tenant 1: 1)" in capsys.readouterr().out
        assert not _tabelas(conn) & set(migration.ANTIGAS)
        assert set(migration.NOVAS) <= _tabelas(conn)
        _rodar(conn, "upgrade")  # repetir não falha

        _rodar(conn, "downgrade")
        assert set(migration.ANTIGAS) <= _tabelas(conn)
        assert not _tabelas(conn) & set(migration.NOVAS)
        assert conn.exec_driver_sql("SELECT COUNT(*) FROM djen_contextos").scalar_one() == 0
        _rodar(conn, "downgrade")

        # Falha no meio do upgrade (DDL do MySQL não volta): a nova execução continua.
        conn.exec_driver_sql("DROP TABLE djen_contexto_historico")
        conn.exec_driver_sql("DROP TABLE djen_publicacao_contextos")
        # Queda logo depois do CREATE TABLE, antes dos CREATE INDEX separados.
        conn.execute(CreateTable(metadata.tables["djen_sugestao_treinos"]))
        _rodar(conn, "upgrade")
        assert not _tabelas(conn) & set(migration.ANTIGAS)
        assert set(migration.NOVAS) <= _tabelas(conn)
        for nome in migration.NOVAS:
            assert {i.name for i in metadata.tables[nome].indexes} <= {
                i["name"] for i in sa.inspect(conn).get_indexes(nome)
            }
        assert conn.exec_driver_sql("SELECT rotulo, origem FROM djen_classificacoes").one() == ("relevante", "busca_parte")
