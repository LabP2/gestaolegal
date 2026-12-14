"""Primeiro endereço da ficha sob concorrência, em MySQL 8 descartável.

ENDERECO_MYSQL_TEST=1 uv run --locked --extra extra pytest tests/database/test_endereco_triagem_mysql.py -v

Parte sem triagem não tem endereco_id; dois salvamentos que leram a ficha sem
endereço não podem criar dois endereços (um ficaria órfão). O SQLite dos testes
de API não tem snapshot nem travas do InnoDB; aqui duas conexões reais disputam a
mesma ficha (REPEATABLE READ). Container com nome/porta exclusivos, dados em tmpfs.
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
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

pytestmark = pytest.mark.skipif(
    os.environ.get("ENDERECO_MYSQL_TEST") != "1",
    reason="MySQL descartável: habilite ENDERECO_MYSQL_TEST=1",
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

    nome = f"gl-endereco-test-{secrets.token_hex(6)}"
    senha = secrets.token_hex(24)
    engine = None
    anterior = db.SessionLocal
    try:
        _docker("run", "-d", "--name", nome, "--label", "purpose=endereco-test",
                "--tmpfs", "/var/lib/mysql:rw,size=1g", "-p", "127.0.0.1::3306",
                "-e", f"MYSQL_ROOT_PASSWORD={senha}", "-e", "MYSQL_DATABASE=end_test",
                "mysql:8.0.42")
        porta = int(_docker("port", nome, "3306/tcp").rsplit(":", 1)[1])
        url = URL.create("mysql+pymysql", username="root", password=senha, host="127.0.0.1",
                         port=porta, database="end_test", query={"charset": "utf8mb4"})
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
                                                criado_em=datetime.now(), djen_ativo=False))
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


def parte_sem_endereco(b):
    from gestaolegal.models.atendido_input import AtendidoSimplificadoInput
    from gestaolegal.services.atendido_service import AtendidoService

    with req(b) as s:
        aid = AtendidoService().criar_simplificado(AtendidoSimplificadoInput(nome="Parte")).id
        s.commit()
    return aid


def salvar(b, aid, **dados):
    from gestaolegal.models.atendido_input import AtendidoUpdateInput
    from gestaolegal.services.atendido_service import AtendidoService

    with req(b) as s:
        AtendidoService().update(aid, AtendidoUpdateInput(**dados))
        s.commit()


def estado(b, aid):
    t = b.t
    with b.engine.connect() as c:
        total = c.execute(select(func.count()).select_from(t.enderecos)).scalar()
        eid = c.execute(select(t.atendidos.c.endereco_id).where(t.atendidos.c.id == aid)).scalar()
        endereco = c.execute(select(t.enderecos).where(t.enderecos.c.id == eid)).mappings().first()
    return total, endereco


def test_segundo_salvamento_com_leitura_antiga_reusa_o_endereco(banco):
    b = banco
    from gestaolegal.models.atendido_input import AtendidoUpdateInput
    from gestaolegal.services.atendido_service import AtendidoService

    aid = parte_sem_endereco(b)
    antes, _ = estado(b, aid)
    with req(b) as s:
        # A primeira leitura fixa o snapshot: a ficha aparece sem endereço.
        assert AtendidoService().repository.find_by_id(aid).endereco_id is None
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(salvar, b, aid, logradouro="Rua A", numero="10", cidade="BH").result(timeout=20)
        AtendidoService().update(aid, AtendidoUpdateInput(cep="30130-110"))
        s.commit()
    total, endereco = estado(b, aid)
    assert total == antes + 1
    assert (endereco["logradouro"], endereco["numero"], endereco["cep"]) == ("Rua A", "10", "30130-110")


def test_salvamentos_simultaneos_esperam_a_trava_e_criam_um_endereco(banco):
    b = banco
    from gestaolegal.models.atendido_input import AtendidoUpdateInput
    from gestaolegal.services.atendido_service import AtendidoService

    aid = parte_sem_endereco(b)
    antes, _ = estado(b, aid)
    travou, segue = Event(), Event()

    def primeiro():
        with req(b) as s:
            AtendidoService().update(aid, AtendidoUpdateInput(logradouro="Rua B"))
            travou.set()  # endereço criado, ficha travada, ainda sem commit
            assert segue.wait(20)
            s.commit()

    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(primeiro)
        assert travou.wait(20)
        b2 = pool.submit(salvar, b, aid, bairro="Centro")
        time.sleep(1)
        assert not b2.done()  # o segundo espera a trava da ficha
        segue.set()
        a.result(timeout=20)
        b2.result(timeout=20)
    total, endereco = estado(b, aid)
    assert total == antes + 1
    assert (endereco["logradouro"], endereco["bairro"]) == ("Rua B", "Centro")


def test_leitura_antiga_e_edicao_de_nome_e_bairro_nao_entram_em_deadlock(banco, monkeypatch):
    # Conferência final do PR #512 (F2): A leu a ficha sem endereço; outro salvamento
    # cria o endereço; B, com leitura nova, edita bairro e nome. Com ordens de trava
    # diferentes (A: ficha → endereço; B: endereço → ficha) o InnoDB abortava A com
    # erro 1213. Com a ordem única ficha → endereço, A espera B e os dois concluem.
    import threading

    from gestaolegal.models.atendido_input import AtendidoUpdateInput
    from gestaolegal.repositories.atendido_repository import AtendidoRepository
    from gestaolegal.services.atendido_service import AtendidoService

    b = banco
    aid = parte_sem_endereco(b)
    salvar(b, aid, logradouro="Rua Inicial")  # já com endereço, como B verá
    antes, _ = estado(b, aid)
    b_travou, libera_b = Event(), Event()
    travar = AtendidoRepository.travar_endereco_id

    def travar_e_pausar(self, id):
        valor = travar(self, id)
        if threading.current_thread().name == "B":
            b_travou.set()
            assert libera_b.wait(20)
        return valor

    monkeypatch.setattr(AtendidoRepository, "travar_endereco_id", travar_e_pausar)
    a_leu, resultados = Event(), {}

    def a():
        threading.current_thread().name = "A"
        with req(b) as s:
            # Snapshot antigo, fixado antes de B gravar.
            AtendidoService().repository.find_by_id(aid)
            a_leu.set()
            assert b_travou.wait(20)
            AtendidoService().update(aid, AtendidoUpdateInput(cep="30130-110"))
            s.commit()

    def b_edita():
        threading.current_thread().name = "B"
        salvar(b, aid, bairro="Centro", nome="Nome atualizado")

    with ThreadPoolExecutor(max_workers=2) as pool:
        fa = pool.submit(a)
        assert a_leu.wait(20)
        fb = pool.submit(b_edita)
        assert b_travou.wait(20)
        time.sleep(1)
        assert not fa.done()  # A espera a trava da ficha, segurada por B
        libera_b.set()
        resultados = [f.result(timeout=30) for f in (fa, fb)]
    assert resultados == [None, None]
    total, endereco = estado(b, aid)
    assert total == antes
    assert (endereco["logradouro"], endereco["bairro"], endereco["cep"]) == ("Rua Inicial", "Centro", "30130-110")
    with b.engine.connect() as c:
        assert c.execute(select(b.t.atendidos.c.nome).where(b.t.atendidos.c.id == aid)).scalar() == "Nome atualizado"
