"""Carga do vínculo nome monitorado -> parte (migration d6e7f8a9b0c1)."""

import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa

from gestaolegal.database.tables import metadata

MIGRATION = (
    Path(__file__).resolve().parents[2]
    / "migrations/versions/d6e7f8a9b0c1_djen_monitor_id_parte.py"
)


def _migration():
    spec = importlib.util.spec_from_file_location("id_parte_migration", MIGRATION)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture
def conn():
    engine = sa.create_engine("sqlite:///:memory:")
    metadata.create_all(engine)
    with engine.connect() as c:
        for sql in (
            "INSERT INTO tenants (id, nome, sigla, slug, ativo, criado_em) VALUES"
            " (1, 'A', 'A', 'a', 1, '2026-01-01'), (2, 'B', 'B', 'b', 1, '2026-01-01')",
            "INSERT INTO unidades (id, tenant_id, nome, sigla, ativa, criado) VALUES"
            " (1, 1, 'U', 'U', 1, '2026-01-01'), (2, 1, 'V', 'V', 1, '2026-01-01'),"
            " (3, 2, 'W', 'W', 1, '2026-01-01')",
            "INSERT INTO atendidos (id, tenant_id, unidade_id, nome, status)"
            " VALUES (1, 1, 2, 'Maria Nova Lima', 1)",
        ):
            c.execute(sa.text(sql))
        yield c


def _parte(conn, pid, nome, tenant=1, ativo=1, variacoes=()):
    conn.execute(sa.text(
        "INSERT INTO partes (id, tenant_id, tipo, nome, ativo, criado_em)"
        " VALUES (:id, :t, 'fisica', :n, :a, '2026-01-01')"
    ), dict(id=pid, t=tenant, n=nome, a=ativo))
    for i, v in enumerate(variacoes):
        conn.execute(sa.text(
            "INSERT INTO parte_nomes (tenant_id, id_parte, nome, nome_normalizado)"
            " VALUES (:t, :p, :n, :k)"
        ), dict(t=tenant, p=pid, n=v, k=_migration().chave(v)))


def _monitor(conn, mid, valor, tipo="parte", tenant=1, unidade=1):
    conn.execute(sa.text(
        "INSERT INTO djen_monitoramentos (id, tenant_id, unidade_id, tipo, valor, tribunais, criado_em)"
        " VALUES (:id, :t, :u, :tipo, :v, '[]', '2026-11-01')"
    ), dict(id=mid, t=tenant, u=unidade, tipo=tipo, v=valor))


def _vinculos(conn):
    return dict(conn.execute(sa.text("SELECT id, id_parte FROM djen_monitoramentos")).all())


def test_vincula_so_sem_ambiguidade_e_no_mesmo_tenant(conn):
    m = _migration()
    _parte(conn, 1, "José da Silva")
    _parte(conn, 2, "Banco Fictício SA", variacoes=["BANCO FICT"])
    _parte(conn, 3, "Fulano A", variacoes=["HOMONIMO"])
    _parte(conn, 4, "Fulano B", variacoes=["Homônimo"])
    _parte(conn, 5, "Inativa", ativo=0, variacoes=["SO INATIVA"])
    _parte(conn, 6, "Outro NPJ", tenant=2, variacoes=["SO OUTRO NPJ"])
    _monitor(conn, 1, "JOSE DA SILVA")  # nome principal, sem acento
    _monitor(conn, 2, "BANCO FICT")  # variação
    _monitor(conn, 3, "HOMONIMO")  # duas partes: fica nulo
    _monitor(conn, 4, "SO INATIVA")
    _monitor(conn, 5, "SO OUTRO NPJ")
    _monitor(conn, 6, "BANCO FICT", tipo="oab")
    assert m.preencher(conn) == (2, 1)
    assert _vinculos(conn) == {1: 1, 2: 2, 3: None, 4: None, 5: None, 6: None}
    # Repetir não muda nada nem conta de novo o que já tem vínculo.
    assert m.preencher(conn) == (0, 1)


def test_parte_com_atendido_so_na_unidade_do_atendido(conn):
    m = _migration()
    conn.execute(sa.text(
        "INSERT INTO partes (id, tenant_id, tipo, id_atendido, ativo, criado_em)"
        " VALUES (7, 1, 'fisica', 1, 1, '2026-01-01')"
    ))
    _monitor(conn, 1, "MARIA NOVA LIMA", unidade=1)
    _monitor(conn, 2, "MARIA NOVA LIMA", unidade=2)
    assert m.preencher(conn) == (1, 0)
    assert _vinculos(conn) == {1: None, 2: 7}


def test_origem_manual_fora_dos_tribunais_do_monitor_perde_o_monitor(conn):
    m = _migration()
    conn.execute(sa.text(
        "INSERT INTO djen_monitoramentos (id, tenant_id, unidade_id, tipo, valor, tribunais, criado_em)"
        " VALUES (1, 1, 1, 'parte', 'UFMG', '[\"TRF6\"]', '2026-11-01'),"
        " (2, 1, 1, 'oab', '1/MG', '[]', '2026-11-01')"
    ))
    for pid, tribunal in ((10, "TRT3"), (11, "TRF6")):
        conn.execute(sa.text(
            "INSERT INTO djen_publicacoes (id, tenant_id, id_djen, numero_processo,"
            " data_disponibilizacao, sigla_tribunal, capturada_em)"
            " VALUES (:id, 1, :id, '1', '2026-11-01', :t, '2026-11-02')"
        ), dict(id=pid, t=tribunal))
    # (id, publicação, monitor, automática): só a 1 muda.
    for oid, pid, mid, auto in ((1, 10, 1, 0), (2, 11, 1, 0), (3, 10, 1, 1), (4, 10, 2, 0)):
        conn.execute(sa.text(
            "INSERT INTO djen_publicacao_origens (id, tenant_id, id_publicacao, unidade_id, id_monitor,"
            " tipo, valor, automatica, estimada, registrada_em)"
            " VALUES (:o, 1, :p, 1, :m, 'nome', :v, :a, 0, '2026-11-02')"
        ), dict(o=oid, p=pid, m=mid, v=f"V{oid}", a=auto))
    assert m.corrigir_origens(conn) == 1
    linhas = dict(conn.execute(sa.text("SELECT id, id_monitor FROM djen_publicacao_origens")).all())
    assert linhas == {1: None, 2: 1, 3: 1, 4: 2}
