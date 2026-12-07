"""Esquema das partes (docs/plano-partes-processo.md, §2 e §10) e regras da
migração (§6.1.4), sem banco real. O ensaio no MySQL 8.0.42 fica em
test_multitenant_mysql.py (MULTITENANT_MYSQL_TEST=1)."""

import importlib.util
from datetime import datetime
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from gestaolegal.database.tables import metadata

MIGRATION = (
    Path(__file__).resolve().parents[2] / "migrations/versions/b8c4d2e6f1a3_partes_processo.py"
)


def _migration():
    spec = importlib.util.spec_from_file_location("partes_migration", MIGRATION)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@pytest.mark.parametrize(
    ("polo", "posicao", "lado"),
    [
        ("ativo", "Autor", "representado"),
        ("ativo", "autor", "representado"),
        ("passivo", "Réu", "representado"),
        ("passivo", "reu", "representado"),
        ("passivo", "autor", "adversario"),
        ("ativo", "Réu", "adversario"),
        (None, "autor", None),
        ("outro", "autor", None),
        ("ativo", None, None),
        ("ativo", "", None),
        ("ativo", "Interessado", None),
        ("passivo", "Terceiro", None),
    ],
)
def test_lado_inicial_da_migracao(polo, posicao, lado):
    assert _migration().lado_inicial(polo, posicao) == lado


def test_polo_e_tipo_derivados():
    m = _migration()
    assert [m.polo_da_posicao(p) for p in ("AUTOR", " réu ", "Terceiro", "", None, "x")] == [
        "ativo", "passivo", "outro", None, None, None
    ]
    assert m.tipo_do_atendido("12.345.678/0001-90", None) == "juridica"
    assert m.tipo_do_atendido(None, "sim") == "juridica"
    assert m.tipo_do_atendido("", "nao") == "fisica"


@pytest.fixture
def conn():
    engine = sa.create_engine("sqlite:///:memory:")

    @sa.event.listens_for(engine, "connect")
    def _fks(dbapi, _):
        dbapi.execute("PRAGMA foreign_keys=ON")

    metadata.create_all(engine)
    with engine.connect() as c:
        c.execute(sa.text("INSERT INTO tenants (id, nome, sigla, slug, ativo, criado_em) "
                          "VALUES (1, 'A', 'A', 'a', 1, '2026-01-01'), (2, 'B', 'B', 'b', 1, '2026-01-01')"))
        c.execute(sa.text("INSERT INTO unidades (id, tenant_id, nome, sigla, ativa, criado) "
                          "VALUES (1, 1, 'U', 'U', 1, '2026-01-01'), (2, 2, 'V', 'V', 1, '2026-01-01')"))
        c.execute(sa.text("INSERT INTO atendidos (id, tenant_id, nome, status, sem_triagem, unidade_id) "
                          "VALUES (10, 1, 'Fulana', 1, 0, 1), (20, 2, 'Beltrana', 1, 0, 2)"))
        c.commit()
        yield c


def _parte(conn, **valores):
    dados = {"tenant_id": 1, "tipo": "fisica", "criado_em": datetime(2026, 1, 1), **valores}
    return conn.execute(metadata.tables["partes"].insert().values(**dados)).inserted_primary_key[0]


@pytest.mark.parametrize(
    "valores",
    [
        {"id_atendido": 10, "nome": "Cópia"},  # ligada com nome local
        {"id_atendido": 10, "cpf": "12345678909"},  # ligada com documento local
        {},  # sem atendido e sem nome
        {"nome": "   "},  # nome em branco
        {"nome": "X", "tipo": "pessoa"},  # tipo inválido
        {"nome": "X", "cpf": "12345678909", "cnpj": "12345678000190"},  # os dois documentos
        {"id_atendido": 20},  # atendido de outro tenant (FK composta)
    ],
)
def test_partes_recusa_forma_invalida(conn, valores):
    with pytest.raises(IntegrityError):
        _parte(conn, **valores)
    conn.rollback()


def test_unicidades_das_partes(conn):
    _parte(conn, id_atendido=10)
    _parte(conn, nome="A", cpf="12345678909")
    _parte(conn, nome="Sem documento")
    _parte(conn, nome="Outro sem documento")  # vários NULL não colidem
    conn.commit()
    for valores in ({"id_atendido": 10}, {"nome": "B", "cpf": "12345678909"}):
        with pytest.raises(IntegrityError):
            _parte(conn, **valores)
        conn.rollback()


def test_processo_partes_recusa_lado_e_polo_invalidos_e_parte_de_outro_tenant(conn):
    usuarios = metadata.tables["usuarios"]
    obrigatorias = {  # só as NOT NULL sem default, com valores fictícios
        c.name: datetime(2026, 1, 1) if isinstance(c.type, (sa.Date, sa.DateTime))
        else 1 if isinstance(c.type, (sa.Integer, sa.Boolean, sa.Numeric)) else "x"
        for c in usuarios.columns
        if not c.nullable and c.default is None and c.server_default is None
    }
    conn.execute(usuarios.insert().values({**obrigatorias, "id": 1, "tenant_id": 1}))
    conn.execute(sa.text("INSERT INTO processos (id, tenant_id, especie, status, id_criado_por, unidade_id) "
                         "VALUES (5, 1, 'Ação', 1, 1, 1)"))
    parte = _parte(conn, nome="Adversário")
    outra = _parte(conn, tenant_id=2, nome="Do outro NPJ")
    y, z = _parte(conn, nome="Y"), _parte(conn, nome="Z")
    tabela = metadata.tables["processo_partes"]
    conn.execute(tabela.insert().values(tenant_id=1, id_processo=5, id_parte=parte, lado="adversario"))
    conn.commit()
    for valores in (
        {"id_parte": parte, "lado": "adversario"},  # vínculo repetido
        {"id_parte": y, "lado": "cliente"},
        {"id_parte": z, "lado": "representado", "polo": "reu"},
        {"id_parte": outra, "lado": "representado"},
    ):
        with pytest.raises(IntegrityError):
            conn.execute(tabela.insert().values(tenant_id=1, id_processo=5, **valores))
        conn.rollback()
