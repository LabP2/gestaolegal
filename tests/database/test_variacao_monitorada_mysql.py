"""Variação monitorada no DJEN sob concorrência, em MySQL 8 descartável.

VARIACAO_MYSQL_TEST=1 uv run --locked --extra extra pytest tests/database/test_variacao_monitorada_mysql.py -v

O SQLite dos testes de API não tem snapshot nem travas do InnoDB. Aqui duas
conexões reais disputam a mesma variação (REPEATABLE READ, utf8mb4_0900_ai_ci),
com o service sem interceptação. Cria um container com nome/porta exclusivos e
dados em tmpfs; remove no finally. Adaptado do harness da auditoria do PR #509.
"""

import os
import secrets
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime
from threading import Event
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

pytestmark = pytest.mark.skipif(
    os.environ.get("VARIACAO_MYSQL_TEST") != "1",
    reason="MySQL descartável: habilite VARIACAO_MYSQL_TEST=1",
)

ADMIN = SimpleNamespace(id=None, urole="admin", unidades=[])


def _docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


@pytest.fixture(scope="module")
def banco():
    for k, v in dict(DB_USER="x", DB_PASSWORD="x", DB_HOST="x", DB_NAME="x",
                     JWT_SECRET_KEY="teste-mysql").items():
        os.environ.setdefault(k, v)
    from flask import Flask

    from gestaolegal.database import session as db
    from gestaolegal.database import tables as t

    nome = f"gl-variacao-test-{secrets.token_hex(6)}"
    senha = secrets.token_hex(24)
    engine = None
    anterior = db.SessionLocal
    try:
        _docker("run", "-d", "--name", nome, "--label", "purpose=variacao-test",
                "--tmpfs", "/var/lib/mysql:rw,size=1g", "-p", "127.0.0.1::3306",
                "-e", f"MYSQL_ROOT_PASSWORD={senha}", "-e", "MYSQL_DATABASE=var_test",
                "mysql:8.0.42")
        porta = int(_docker("port", nome, "3306/tcp").rsplit(":", 1)[1])
        url = URL.create("mysql+pymysql", username="root", password=senha, host="127.0.0.1",
                         port=porta, database="var_test", query={"charset": "utf8mb4"})
        engine = create_engine(url, pool_size=8, connect_args={"connect_timeout": 2})
        limite = time.monotonic() + 180
        while True:
            try:
                with engine.connect() as conn:
                    conn.execute(text("SELECT 1"))
                break
            except OperationalError:
                if time.monotonic() >= limite:
                    pytest.fail("MySQL descartável não aceitou conexão TCP em 180s")
                time.sleep(1)
        t.metadata.create_all(engine)
        with engine.begin() as c:
            c.execute(t.tenants.insert().values(id=1, nome="Tenant", sigla="T1", slug="t1",
                                                criado_em=datetime.now(), djen_ativo=True))
            c.execute(t.unidades.insert().values(id=1, tenant_id=1, nome="Unidade", sigla="U1",
                                                 ativa=True, criado=datetime.now()))
            assert c.execute(text("SELECT @@transaction_isolation")).scalar() == "REPEATABLE-READ"
        db.SessionLocal = sessionmaker(bind=engine, autoflush=False)
        yield SimpleNamespace(engine=engine, app=Flask(__name__), db=db, t=t)
    finally:
        db.SessionLocal = anterior
        if engine is not None:
            engine.dispose()
        subprocess.run(["docker", "rm", "-f", "-v", nome], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


@pytest.fixture
def b(banco):
    t = banco.t
    with banco.engine.begin() as c:
        for tabela in (t.auditoria_cadastro, t.parte_nomes, t.djen_monitoramentos, t.partes):
            c.execute(tabela.delete())
    return banco


@contextmanager
def req(b):
    from gestaolegal.utils.request_context import RequestContext

    with b.app.test_request_context("/"):
        RequestContext.set_tenant(1)
        RequestContext.set_unidade_ativa(1)
        RequestContext.set_current_user(ADMIN)
        try:
            yield b.db.get_session()
        except BaseException:
            b.db.get_session().rollback()
            raise
        finally:
            b.db.get_session().close()
            RequestContext.clear()


def parte(b, pid, nome):
    from gestaolegal.utils.texto import normalizar_chave

    with b.engine.begin() as c:
        c.execute(b.t.partes.insert().values(id=pid, tenant_id=1, tipo="fisica", nome=f"Parte {pid}",
                                             criado_em=datetime.now()))
        c.execute(b.t.parte_nomes.insert().values(id=pid, tenant_id=1, id_parte=pid, nome=nome,
                                                  nome_normalizado=normalizar_chave(nome)))


def monitor(b, valor):
    with b.engine.begin() as c:
        c.execute(b.t.djen_monitoramentos.insert().values(
            id=1, tenant_id=1, unidade_id=1, tipo="parte", valor=valor, tribunais=["TJMG"],
            criado_em=datetime.now()))


def estado(b):
    with b.engine.connect() as c:
        nomes = {r.id: r.nome for r in c.execute(select(b.t.parte_nomes))}
        monitores = [r.valor for r in c.execute(select(b.t.djen_monitoramentos))]
    return nomes, monitores


def editar(b, pid, nome):
    from gestaolegal.services.parte_service import ParteService

    with req(b) as s:
        ParteService().editar_nome(pid, pid, nome, "tela_partes", ADMIN)
        s.commit()


def adicionar(b, pid, nome):
    from gestaolegal.services.parte_service import ParteService

    with req(b) as s:
        ParteService().adicionar_nome(pid, nome, "tela_partes", ADMIN)
        s.commit()


def snapshot(s, b):
    # Como a autenticação faz antes do service: a primeira leitura fixa o snapshot.
    s.execute(select(b.t.tenants.c.id)).all()


def test_edicao_depois_de_outra_confirmada_segue_o_monitor(b):
    from gestaolegal.services.parte_service import ParteService

    parte(b, 1, "Nome Antigo")
    monitor(b, "NOME ANTIGO")
    with req(b) as s:
        snapshot(s, b)
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(editar, b, 1, "Nome Intermediario").result(timeout=20)
        ParteService().editar_nome(1, 1, "Nome Final", "tela_partes", ADMIN)
        s.commit()
    assert estado(b) == ({1: "Nome Final"}, ["NOME FINAL"])
    with b.engine.connect() as c:
        antes = [r.antes["nome"] for r in c.execute(
            select(b.t.auditoria_cadastro).where(b.t.auditoria_cadastro.c.entidade == "parte_nome")
            .order_by(b.t.auditoria_cadastro.c.id))]
    assert antes == ["Nome Antigo", "Nome Intermediario"]


def test_remocao_depois_de_edicao_confirmada_ve_o_monitor(b):
    from gestaolegal.exceptions import ValidationException
    from gestaolegal.services.parte_service import ParteService

    parte(b, 1, "Nome Antigo")
    monitor(b, "NOME ANTIGO")
    with req(b) as s:
        snapshot(s, b)
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(editar, b, 1, "Nome Novo").result(timeout=20)
        with pytest.raises(ValidationException):
            ParteService().remover_nome(1, 1, "tela_partes", ADMIN)
    assert estado(b) == ({1: "Nome Novo"}, ["NOME NOVO"])


def test_compartilhamento_confirmado_depois_do_snapshot_recusa(b):
    from gestaolegal.exceptions import ConflictException
    from gestaolegal.services.parte_service import ParteService

    parte(b, 1, "Nome Antigo")
    parte(b, 2, "Nome Livre")
    monitor(b, "NOME ANTIGO")
    with req(b) as s:
        snapshot(s, b)
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(adicionar, b, 2, "Nóme Antigo").result(timeout=20)
        with pytest.raises(ConflictException):
            ParteService().editar_nome(1, 1, "Nome Novo", "tela_partes", ADMIN)
    nomes, monitores = estado(b)
    assert nomes[1] == "Nome Antigo" and "Nóme Antigo" in nomes.values()
    assert monitores == ["NOME ANTIGO"]


def test_compartilhamento_durante_a_edicao_espera_o_commit(b):
    """A variação igual acrescentada durante a edição espera o commit: não
    entra entre a conferência e a mudança do monitor."""
    from gestaolegal.services.parte_service import ParteService

    parte(b, 1, "Nome Antigo")
    parte(b, 2, "Nome Livre")
    monitor(b, "NOME ANTIGO")
    comecou, terminou = Event(), Event()

    def acrescentar():
        comecou.set()
        adicionar(b, 2, "Nome Antigo")
        terminou.set()

    with ThreadPoolExecutor(max_workers=1) as pool:
        with req(b) as s:
            ParteService().editar_nome(1, 1, "Nome Novo", "tela_partes", ADMIN)
            futuro = pool.submit(acrescentar)
            assert comecou.wait(5)
            time.sleep(0.5)
            assert not terminou.is_set()
            s.commit()
        futuro.result(timeout=20)
    nomes, monitores = estado(b)
    assert nomes[1] == "Nome Novo" and "Nome Antigo" in nomes.values()
    assert monitores == ["NOME NOVO"]
