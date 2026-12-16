"""Busca do histórico de um processo x rotina do DJEN, com o lock real do MySQL.

DJEN_TRAVA_MYSQL_TEST=1 uv run --locked --extra extra pytest tests/database/test_djen_trava_mysql.py -v

No SQLite `trava_da_rotina` sempre rende True. Aqui o GET_LOCK é o do MySQL 8:
com a rotina segurando a trava do NPJ, a busca do processo recusa sem chamar o
DJEN e o processo segue pendente; com a busca em andamento, a rotina recusa.
Container com nome/porta exclusivos e dados em tmpfs; removido no finally.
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
    os.environ.get("DJEN_TRAVA_MYSQL_TEST") != "1",
    reason="MySQL descartável: habilite DJEN_TRAVA_MYSQL_TEST=1",
)

ADMIN = SimpleNamespace(id=None, urole="admin", unidades=[])
CNJ = "10900084320234063800"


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

    nome = f"gl-djen-trava-test-{secrets.token_hex(6)}"
    senha = secrets.token_hex(24)
    engine = None
    anterior = db.SessionLocal
    try:
        _docker("run", "-d", "--name", nome, "--label", "purpose=djen-trava-test",
                "--tmpfs", "/var/lib/mysql:rw,size=1g", "-p", "127.0.0.1::3306",
                "-e", f"MYSQL_ROOT_PASSWORD={senha}", "-e", "MYSQL_DATABASE=trava_test",
                "mysql:8.0.42")
        porta = int(_docker("port", nome, "3306/tcp").rsplit(":", 1)[1])
        url = URL.create("mysql+pymysql", username="root", password=senha, host="127.0.0.1",
                         port=porta, database="trava_test", query={"charset": "utf8mb4"})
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
            # Só o processo importa aqui; o usuário criador não precisa existir (executor = None, como na rotina).
            c.execute(text("SET FOREIGN_KEY_CHECKS=0"))
            c.execute(t.processos.insert().values(
                id=1, tenant_id=1, unidade_id=1, especie="Outros", numero="1090008-43.2023.4.06.3800",
                numero_cnj=CNJ, status=True, id_criado_por=1, djen_pendente=True))
            c.execute(text("SET FOREIGN_KEY_CHECKS=1"))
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


def cliente(consultar):
    """Cliente DJEN falso: registra quem chamou o transporte externo."""
    chamadas = []

    def buscar_por_processo(numero):
        chamadas.append(numero)
        return consultar(numero)

    return SimpleNamespace(max_paginas=5, ao_receber_pagina=None, truncado=False,
                           teto_atingido=False, buscar_por_processo=buscar_por_processo,
                           chamadas=chamadas)


def pendente(b):
    with b.engine.connect() as c:
        return c.execute(select(b.t.processos.c.djen_pendente).where(b.t.processos.c.id == 1)).scalar()


@pytest.fixture
def b(banco):
    with banco.engine.begin() as c:
        c.execute(banco.t.processos.update().values(djen_pendente=True, djen_consultado_em=None))
    return banco


def test_busca_recusada_enquanto_a_rotina_segura_a_trava(b):
    from gestaolegal.exceptions import BusinessLogicException
    from gestaolegal.services.djen_service import DJENService

    falso = cliente(lambda numero: [])
    with req(b):
        # A rotina (`sincronizar`) segura esta mesma trava durante a execução.
        with DJENService(falso).sincronizacoes.trava_da_rotina() as livre:
            assert livre is True
            with ThreadPoolExecutor(max_workers=1) as pool:
                def buscar():
                    with req(b):
                        return DJENService(falso).buscar_processo(1, ADMIN, 1)

                with pytest.raises(BusinessLogicException) as erro:
                    pool.submit(buscar).result(timeout=20)
    assert erro.value.error_code == "DJEN_EM_EXECUCAO"
    assert falso.chamadas == []
    assert pendente(b)

    # Trava liberada: a mesma busca consulta o DJEN e tira a pendência.
    with req(b):
        DJENService(falso).buscar_processo(1, ADMIN, 1)
    assert falso.chamadas == [CNJ]
    assert not pendente(b)


def test_rotina_recusada_enquanto_a_busca_consulta(b):
    from gestaolegal.exceptions import BusinessLogicException
    from gestaolegal.services.djen_service import DJENService

    consultando, liberar = Event(), Event()

    def lento(numero):
        consultando.set()
        assert liberar.wait(20)
        return []

    falso = cliente(lento)

    def buscar():
        with req(b):
            return DJENService(falso).buscar_processo(1, ADMIN, 1)

    with ThreadPoolExecutor(max_workers=1) as pool:
        futuro = pool.submit(buscar)
        assert consultando.wait(20)
        try:
            with req(b):
                with pytest.raises(BusinessLogicException) as erro:
                    DJENService(cliente(lambda n: [])).sincronizar()
        finally:
            liberar.set()
        futuro.result(timeout=20)
    assert erro.value.error_code == "DJEN_EM_EXECUCAO"
    assert falso.chamadas == [CNJ]
    assert not pendente(b)
