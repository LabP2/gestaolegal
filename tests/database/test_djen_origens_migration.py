"""Carga retroativa da origem das publicações (migration c5d6e7f8a9b0)."""

import importlib.util
import json
from pathlib import Path

import pytest
import sqlalchemy as sa

from gestaolegal.database.tables import metadata

MIGRATION = (
    Path(__file__).resolve().parents[2]
    / "migrations/versions/c5d6e7f8a9b0_djen_publicacao_origens.py"
)


def _migration():
    spec = importlib.util.spec_from_file_location("origens_migration", MIGRATION)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture
def conn():
    engine = sa.create_engine("sqlite:///:memory:")
    metadata.create_all(engine)
    with engine.connect() as c:
        for sql in (
            "INSERT INTO tenants (id, nome, sigla, slug, ativo, criado_em) VALUES (1, 'A', 'A', 'a', 1, '2026-01-01')",
            "INSERT INTO unidades (id, tenant_id, nome, sigla, ativa, criado) "
            "VALUES (1, 1, 'U', 'U', 1, '2026-01-01'), (2, 1, 'V', 'V', 1, '2026-01-01')",
        ):
            c.execute(sa.text(sql))
        yield c


def _publicacao(conn, pid, numero, destinatarios=(), advogados=(), tribunal="TJMG", unidades=(1,)):
    conn.execute(
        sa.text(
            "INSERT INTO djen_publicacoes (id, tenant_id, id_djen, numero_processo, "
            "data_disponibilizacao, sigla_tribunal, destinatarios, advogados, capturada_em) "
            "VALUES (:id, 1, :id, :n, '2026-11-01', :trib, :d, :a, '2026-11-02')"
        ),
        dict(id=pid, n=numero, trib=tribunal, d=json.dumps(list(destinatarios)),
             a=json.dumps(list(advogados))),
    )
    for unidade in unidades:
        conn.execute(
            sa.text(
                "INSERT INTO djen_publicacao_unidades (tenant_id, id_publicacao, unidade_id, origem) "
                "VALUES (1, :id, :u, 'processo')"
            ),
            dict(id=pid, u=unidade),
        )


def _monitor(conn, mid, tipo, valor, tribunais=()):
    conn.execute(
        sa.text(
            "INSERT INTO djen_monitoramentos (id, tenant_id, unidade_id, tipo, valor, tribunais, criado_em) "
            "VALUES (:id, 1, 1, :t, :v, :trib, '2026-11-01')"
        ),
        dict(id=mid, t=tipo, v=valor, trib=json.dumps(list(tribunais))),
    )


def test_logs_dao_origem_exata_e_resto_e_deduzido(conn):
    m = _migration()
    _monitor(conn, 1, "parte", "JOSE DA SILVA", ["TJMG"])
    _monitor(conn, 2, "oab", "62840/MG")
    _monitor(conn, 3, "processo", "1" * 20)
    _publicacao(conn, 10, "1" * 20)
    _publicacao(conn, 11, "2" * 20, destinatarios=[{"nome": "José  da Silva Neto"}])
    _publicacao(conn, 12, "3" * 20, advogados=[{"numero_oab": "062840", "uf_oab": "mg"}])
    _publicacao(conn, 13, "4" * 20, destinatarios=[{"nome": "OUTRA PESSOA"}])
    conn.execute(sa.text(
        "INSERT INTO djen_consultas (id, tenant_id, unidade_id, origem, parametros, inicio, status, modo, id_executor) "
        "VALUES (1, 1, 1, 'parte', '{\"nome\": \"Fulano  de Tal\"}', '2026-11-03', 'ok', 'manual', NULL)"
    ))
    conn.execute(sa.text(
        "INSERT INTO djen_consulta_resultados (tenant_id, id_consulta, id_publicacao) VALUES (1, 1, 13)"
    ))

    contagem = dict(exatas=1, estimadas=3, pares_sem_origem=0, sem_origem=0)
    assert m.preencher(conn) == contagem
    linhas = conn.execute(sa.text(
        "SELECT id_publicacao, tipo, valor, id_monitor, automatica, estimada "
        "FROM djen_publicacao_origens ORDER BY id_publicacao"
    )).all()
    assert [tuple(r) for r in linhas] == [
        (10, "processo", "1" * 20, 3, 1, 1),
        (11, "nome", "JOSE DA SILVA", 1, 1, 1),
        (12, "oab", "62840/MG", 2, 1, 1),
        # Sem executor, a consulta conta como automática (rotina antiga).
        (13, "nome", "FULANO DE TAL", None, 1, 0),
    ]
    # Reexecutar, como depois de uma falha, não duplica nada.
    assert m.preencher(conn) == contagem


def test_nome_so_casa_no_tribunal_do_monitor(conn):
    _monitor(conn, 1, "parte", "JOSE DA SILVA", ["TJMG"])
    _publicacao(conn, 30, "6" * 20, destinatarios=[{"nome": "JOSE DA SILVA"}], tribunal="TJSP")
    assert _migration().preencher(conn)["estimadas"] == 0


def test_conta_pares_e_publicacoes_sem_origem(conn):
    _monitor(conn, 3, "processo", "1" * 20)
    # Origem só na unidade 1 (o monitor é dela); a unidade 2 fica sem.
    _publicacao(conn, 20, "1" * 20, unidades=(1, 2))
    _publicacao(conn, 21, "5" * 20, destinatarios=[{"nome": "NINGUEM"}])
    contagem = _migration().preencher(conn)
    assert (contagem["pares_sem_origem"], contagem["sem_origem"]) == (2, 1)


def test_lotes_pequenos_cobrem_todo_o_acervo(conn, monkeypatch):
    m = _migration()
    monkeypatch.setattr(m, "LOTE", 2)
    _monitor(conn, 3, "processo", "1" * 20)
    for pid in range(40, 47):
        _publicacao(conn, pid, "1" * 20)
    assert m.preencher(conn)["estimadas"] == 7
