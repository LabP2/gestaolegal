"""Ensaio G1–G5 em MySQL novo; nunca recebe URL de banco existente.

MULTITENANT_MYSQL_TEST=1 uv run pytest tests/database/test_multitenant_mysql.py -v
Cria um container com nome/porta exclusivos e dados em tmpfs; remove no finally.
"""

import os
import runpy
import secrets
import subprocess
import time
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import MetaData, Table, create_engine, inspect, select, text
from sqlalchemy import bindparam as sa_bindparam
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError, OperationalError

ROOT = Path(__file__).resolve().parents[2]
DJEN = "d3e4f5a6b7c8"
AVULSOS = "f1a2b3c4d5e6"
pytestmark = pytest.mark.skipif(
    os.environ.get("MULTITENANT_MYSQL_TEST") != "1",
    reason="MySQL descartável: habilite MULTITENANT_MYSQL_TEST=1",
)


def _docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


@pytest.fixture
def mysql_descartavel():
    nome = f"gl-multitenant-test-{secrets.token_hex(6)}"
    senha = secrets.token_hex(24)
    engine = None
    # Se run falhar depois de criar o container, o finally também o remove.
    try:
        _docker("run", "-d", "--name", nome, "--label", "purpose=multitenant-test",
                "--tmpfs", "/var/lib/mysql:rw,size=2g", "-p", "127.0.0.1::3306",
                "-e", f"MYSQL_ROOT_PASSWORD={senha}", "-e", "MYSQL_DATABASE=mt_test",
                "mysql:8.0.42")
        porta = int(_docker("port", nome, "3306/tcp").rsplit(":", 1)[1])
        url = URL.create("mysql+pymysql", username="root", password=senha,
                         host="127.0.0.1", port=porta, database="mt_test")
        engine = create_engine(url, connect_args={"connect_timeout": 2})
        limite = time.monotonic() + 180
        while True:
            try:
                with engine.connect() as conn:
                    assert conn.execute(text("SELECT VERSION()")).scalar().startswith("8.0.42")
                break
            except OperationalError:
                if time.monotonic() >= limite:
                    pytest.fail("MySQL descartável não aceitou conexão TCP em 180s")
                time.sleep(1)
        cfg = Config(str(ROOT / "migrations/alembic.ini"))
        cfg.set_main_option("script_location", str(ROOT / "migrations"))
        cfg.attributes["database_url"] = url
        yield engine, cfg
    finally:
        if engine is not None:
            engine.dispose()
        subprocess.run(["docker", "rm", "-f", "-v", nome], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _schema(engine):
    insp = inspect(engine)
    return {
        tabela: {
            "colunas": [(c["name"], str(c["type"]), c["nullable"], str(c["default"]))
                        for c in insp.get_columns(tabela)],
            "fks": sorted((f["name"], f["constrained_columns"], f["referred_table"],
                           f["referred_columns"], f["options"])
                          for f in insp.get_foreign_keys(tabela)),
            "indices": sorted((i["name"], i["column_names"], bool(i["unique"]))
                              for i in insp.get_indexes(tabela)),
            "pk": insp.get_pk_constraint(tabela),
        }
        for tabela in sorted(insp.get_table_names())
    }


def test_migrations_com_dois_npjs(mysql_descartavel):
    from scripts.seed_database import seed_database

    engine, cfg = mysql_descartavel
    command.upgrade(cfg, "b1c2d3e4f5a6")
    seed_database(engine, senha="123456", tenants=("daj-ufmg", "npj-demo"))
    with engine.begin() as conn:
        unidade = conn.execute(text("SELECT id FROM unidades WHERE tenant_id=2 LIMIT 1")).scalar_one()
        escala, unidade_original = conn.execute(
            text("SELECT id, unidade_id FROM plantao WHERE tenant_id=1 LIMIT 1")
        ).one()
        conn.execute(text("UPDATE plantao SET unidade_id=:u WHERE id=:id"), {"u": unidade, "id": escala})
    # G2: preflight aborta antes de qualquer DDL.
    antes = _schema(engine)
    with pytest.raises(RuntimeError, match=r"plantao.unidade_id -> unidades: 1 registro"):
        command.upgrade(cfg, "head")
    assert _schema(engine) == antes
    with engine.begin() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "b1c2d3e4f5a6"
        conn.execute(text("UPDATE plantao SET unidade_id=:u WHERE id=:id"), {"u": unidade_original, "id": escala})
    command.upgrade(cfg, "head")
    # G1: conferir o esquema migrado, não o create_all do metadata.
    m2 = runpy.run_path(str(ROOT / "migrations/versions/b1c2d3e4f5a6_tenant_id.py"))
    m3 = runpy.run_path(str(ROOT / "migrations/versions/c2d3e4f5a6b7_fks_compostas.py"))
    insp = inspect(engine)
    assert len(m2["TABELAS"]) == 28
    for tabela in m2["TABELAS"]:
        tabela = "anexos" if tabela in ("arquivosCaso", "arquivosEvento") else tabela
        assert next(c for c in insp.get_columns(tabela) if c["name"] == "tenant_id")["nullable"] is False
    for tabela, coluna, pai, _, _ in m3["FKS"]:
        tabela = "anexos" if tabela in ("arquivosCaso", "arquivosEvento") else tabela
        assert any(f["constrained_columns"] == ["tenant_id", coluna]
                   and f["referred_table"] == pai and f["referred_columns"] == ["tenant_id", "id"]
                   for f in insp.get_foreign_keys(tabela))
    # G3: INSERT e UPDATE cruzados falham mesmo sem guarda de aplicação.
    plantao = Table("plantao", MetaData(), autoload_with=engine)
    with engine.connect() as conn:
        linha = dict(conn.execute(select(plantao).where(plantao.c.id == escala)).mappings().one())
    linha.pop("id")
    linha["unidade_id"] = unidade
    for stmt in (plantao.insert().values(**linha), plantao.update().where(plantao.c.id == escala).values(unidade_id=unidade)):
        with pytest.raises(IntegrityError) as erro, engine.begin() as conn:
            conn.execute(stmt)
        assert erro.value.orig.args[0] == 1452
    # G4: igualdade inclui nomes dos índices e ações das FKs.
    antes = _schema(engine)
    command.downgrade(cfg, "b1c2d3e4f5a6")
    command.upgrade(cfg, "head")
    assert _schema(engine) == antes
    fk = next(f for f in inspect(engine).get_foreign_keys("anexos")
              if f["constrained_columns"] == ["tenant_id", "id_caso"])
    assert fk["options"].get("ondelete") in (None, "RESTRICT", "NO ACTION")
    # G5: M2 não pode ser removida com dados do segundo NPJ.
    with pytest.raises(RuntimeError, match="Remova-os antes do downgrade"):
        command.downgrade(cfg, "a0b1c2d3e4f5")
    command.upgrade(cfg, "head")
    # O ciclo de downgrade apagou as tabelas posteriores à M2. As partes do
    # processo voltam pela própria migration b8c4d2e6f1a3, que as recria a
    # partir dos casos; a OAB do DJEN, o seed completa, e só ela. A
    # reexecução seguinte não cria nada.
    criados = seed_database(engine, senha="123456", tenants=("daj-ufmg", "npj-demo"))
    assert set(criados) == {"djen_oabs"}
    assert not seed_database(engine, senha="123456", tenants=("daj-ufmg", "npj-demo"))


def test_api_com_fks_mysql(mysql_descartavel, monkeypatch, tmp_path):
    """Fluxos reais dos services com guarda e FKs ligadas, sem SMTP."""
    from scripts.seed_database import seed_database
    from sqlalchemy.orm import sessionmaker

    engine, cfg = mysql_descartavel
    command.upgrade(cfg, "head")
    seed_database(engine, senha="123456", tenants=("daj-ufmg", "npj-demo"))
    for nome in ("DB_USER", "DB_PASSWORD", "DB_HOST", "DB_NAME", "JWT_SECRET_KEY"):
        monkeypatch.setenv(nome, "teste-descartavel")
    monkeypatch.setenv("FLASK_ENV", "testing")
    from gestaolegal import create_app
    from gestaolegal.config import Config as AppConfig
    from gestaolegal.database import session as db
    from gestaolegal.database.guarda_tenant import instalar_guarda
    from gestaolegal.services.plataforma_service import PlataformaService

    instalar_guarda(engine)
    monkeypatch.setattr(db, "engine", engine)
    monkeypatch.setattr(db, "SessionLocal", sessionmaker(bind=engine))

    class TestConfig(AppConfig):
        TESTING = True
        MAIL_SUPPRESS_SEND = True
        PRIVATE_FILES_ROOT = str(tmp_path)
        JWT_SECRET_KEY = "somente-para-teste-descartavel-sem-uso-real"

    app = create_app(TestConfig)
    client = app.test_client()

    def dados(response, status=200):
        assert response.status_code == status, response.get_data(as_text=True)
        return (response.get_json(silent=True) or {}).get("data")

    def login(email, senha="123456"):
        token = dados(client.post("/api/auth/login", json={"email": email, "password": senha}))["token"]
        h = {"Authorization": f"Bearer {token}"}
        me = dados(client.get("/api/user/me", headers=h))
        return {**h, "X-Unidade-Id": str(me["unidades"][0]["id"])}, me

    a, ma = login("admin@ufmg.br")
    b, mb = login("admin@npjdemo.br")
    for dono, atacante, usuario in ((a, b, ma), (b, a, mb)):
        dados(client.get("/api/atendido/", headers={**atacante, "X-Unidade-Id": dono["X-Unidade-Id"]}), 403)
        atendido = dados(client.get("/api/atendido/", headers=dono))["items"][0]
        dados(client.get(f'/api/atendido/{atendido["id"]}', headers=atacante), 404)
        dados(client.delete(f'/api/user/{usuario["id"]}', headers=atacante), 404)
        dados(client.post("/api/caso/", headers=atacante, json={
            "area_direito": "civel", "situacao_deferimento": "ativo",
            "id_usuario_responsavel": usuario["id"], "ids_clientes": [atendido["id"]],
        }), 400)
    with app.test_request_context():
        PlataformaService().criar_admin("Revisor fictício", "review@example.test", "12345678")
        db.get_session().commit()
    token = dados(client.post("/api/plataforma/auth/login", json={
        "email": "review@example.test", "password": "12345678",
    }))["token"]
    ph = {"Authorization": f"Bearer {token}"}
    dados(client.get("/api/atendido/", headers={**ph, "X-Unidade-Id": a["X-Unidade-Id"]}), 401)
    dados(client.get("/api/plataforma/tenants", headers=a), 401)
    criado = dados(client.post("/api/plataforma/tenants", headers=ph, json={
        "nome": "NPJ Fictício", "sigla": "REV", "slug": "revisao-ficticia",
        "unidade_nome": "Sede", "unidade_sigla": "SD",
        "admin_nome": "Admin Fictício", "admin_email": "novo@example.test",
    }), 201)
    link = criado["link_primeiro_acesso"].rsplit("/", 1)[-1]
    url_ativo = f'/api/plataforma/tenants/{criado["tenant"]["id"]}/ativo'
    dados(client.patch(url_ativo, headers=ph, json={"ativo": False}))
    dados(client.get(f"/api/auth/reset-password/{link}/validate"), 400)
    dados(client.post("/api/auth/reset-password", json={"token": link, "password": "12345678"}), 400)
    dados(client.patch(url_ativo, headers=ph, json={"ativo": True}))
    dados(client.post("/api/auth/reset-password", json={"token": link, "password": "12345678"}))
    novo, _ = login("novo@example.test", "12345678")
    dados(client.patch(url_ativo, headers=ph, json={"ativo": False}))
    dados(client.get("/api/user/me", headers=novo), 401)
    dados(client.post("/api/auth/login", json={"email": "novo@example.test", "password": "12345678"}), 401)


def test_migration_djen(mysql_descartavel):
    """DJEN (d3e4f5a6b7c8): numero_cnj dos existentes, chave desligada, ida e volta.

    Vai só até a revisão do DJEN: o downgrade a partir do head passaria antes
    pela migration dos processos sem caso, e o esquema "depois" não seria o
    desta migration.
    """
    from scripts.seed_database import seed_database

    engine, cfg = mysql_descartavel
    command.upgrade(cfg, "c2d3e4f5a6b7")
    seed_database(engine, senha="123456", tenants=("daj-ufmg", "npj-demo"))
    with engine.begin() as conn:
        ids = conn.execute(text("SELECT id FROM processos ORDER BY id LIMIT 2")).scalars().all()
        conn.execute(text("UPDATE processos SET numero = '1000001-11.2026.8.13.0001' WHERE id = :id"), {"id": ids[0]})
        conn.execute(text("UPDATE processos SET numero = 'ANTIGO 123/99' WHERE id = :id"), {"id": ids[1]})
    antes = _schema(engine)
    command.upgrade(cfg, DJEN)
    with engine.connect() as conn:
        cnj = dict(conn.execute(text("SELECT id, numero_cnj FROM processos WHERE id IN :ids")
                                .bindparams(sa_bindparam("ids", expanding=True)), {"ids": ids}).all())
        assert cnj == {ids[0]: "10000011120268130001", ids[1]: None}
        assert conn.execute(text("SELECT COUNT(*) FROM processos WHERE djen_pendente = 1")).scalar() == 0
        assert conn.execute(text("SELECT COUNT(*) FROM tenants WHERE djen_ativo = 1")).scalar() == 0
    depois = _schema(engine)
    # Ida e volta: o downgrade devolve o esquema anterior e o upgrade o refaz.
    command.downgrade(cfg, "c2d3e4f5a6b7")
    assert _schema(engine) == antes
    command.upgrade(cfg, DJEN)
    assert _schema(engine) == depois
    # A FK composta impede publicação de um NPJ apontar para caso de outro.
    with engine.connect() as conn:
        caso_outro = conn.execute(text("SELECT id FROM casos WHERE tenant_id = 2 LIMIT 1")).scalar_one()
        unidade_daj = conn.execute(text("SELECT id FROM unidades WHERE tenant_id = 1 LIMIT 1")).scalar_one()
    with pytest.raises(IntegrityError) as erro, engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO djen_comunicacoes (tenant_id, id_djen, numero_processo, data_disponibilizacao,"
            " situacao, capturada_em, unidade_id, id_caso) VALUES (1, 1, '1', CURDATE(), 'vinculada',"
            " NOW(), :u, :c)"), {"u": unidade_daj, "c": caso_outro})
    assert erro.value.orig.args[0] == 1452
    # djen_oabs: a mesma OAB nos dois NPJs (unicidade por tenant), mas nunca
    # com a unidade do outro NPJ.
    with engine.connect() as conn:
        unidade_outro = conn.execute(text("SELECT id FROM unidades WHERE tenant_id = 2 LIMIT 1")).scalar_one()
    with engine.begin() as conn:
        for tenant, unidade in ((1, unidade_daj), (2, unidade_outro)):
            conn.execute(text(
                "INSERT INTO djen_oabs (tenant_id, numero_oab, uf_oab, unidade_id, criado_em)"
                " VALUES (:t, '123456', 'MG', :u, NOW())"), {"t": tenant, "u": unidade})
    with pytest.raises(IntegrityError) as erro, engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO djen_oabs (tenant_id, numero_oab, uf_oab, unidade_id, criado_em)"
            " VALUES (1, '654321', 'MG', :u, NOW())"), {"u": unidade_outro})
    assert erro.value.orig.args[0] == 1452
    with pytest.raises(IntegrityError) as erro, engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO djen_oabs (tenant_id, numero_oab, uf_oab, unidade_id, criado_em)"
            " VALUES (1, '123456', 'MG', :u, NOW())"), {"u": unidade_daj})
    assert erro.value.orig.args[0] == 1062
    # Evento do DJEN (sem autor) impede o downgrade, que não apaga eventos.
    with engine.begin() as conn:
        caso, unidade = conn.execute(
            text("SELECT id, unidade_id FROM casos WHERE tenant_id = 1 LIMIT 1")).one()
        conn.execute(text(
            "INSERT INTO eventos (tenant_id, id_caso, tipo, data_evento, data_criacao, status,"
            " unidade_id, origem) VALUES (1, :c, 'Intimação', CURDATE(), NOW(), 1, :u, 'djen')"),
            {"c": caso, "u": unidade})
    with pytest.raises(RuntimeError, match="Remova-os antes do downgrade"):
        command.downgrade(cfg, "c2d3e4f5a6b7")
    assert _schema(engine) == depois


def _colunas_atendido(engine) -> dict[str, tuple]:
    with engine.connect() as conn:
        return {
            r[0]: tuple(r[1:])
            for r in conn.execute(text(
                "SELECT COLUMN_NAME, COLUMN_TYPE, CHARACTER_SET_NAME, COLLATION_NAME, IS_NULLABLE "
                "FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() "
                "AND TABLE_NAME = 'atendidos'"))
        }


def test_migration_processos_avulsos(mysql_descartavel):
    """Processos sem caso (f1a2b3c4d5e6): unidade do caso, nulidade dos dados do
    atendido sem mudar charset, FKs compostas e ida e volta.

    Vai só até a própria revisão: o esquema "depois" não inclui as migrations
    seguintes (banco de exemplos), que têm teste próprio.
    """
    from scripts.seed_database import seed_database

    engine, cfg = mysql_descartavel
    command.upgrade(cfg, DJEN)
    seed_database(engine, senha="123456", tenants=("daj-ufmg", "npj-demo"))
    antes = _schema(engine)
    colunas_antes = _colunas_atendido(engine)
    command.upgrade(cfg, AVULSOS)
    with engine.connect() as conn:
        # Todo processo herdou a unidade do próprio caso.
        assert conn.execute(text(
            "SELECT COUNT(*) FROM processos p JOIN casos c ON c.id = p.id_caso "
            "AND c.tenant_id = p.tenant_id WHERE p.unidade_id = c.unidade_id")).scalar() == \
            conn.execute(text("SELECT COUNT(*) FROM processos")).scalar() > 0
        assert conn.execute(text("SELECT COUNT(*) FROM atendidos WHERE sem_triagem <> 0")).scalar() == 0
    colunas = _colunas_atendido(engine)
    for coluna in ("data_nascimento", "cpf", "celular", "email", "estado_civil",
                   "como_conheceu", "procurou_outro_local", "pj_constituida"):
        # Só a nulidade muda; tipo, charset e collation (latin1 legado) ficam.
        assert colunas_antes[coluna][3] == "NO" and colunas[coluna][3] == "YES", coluna
        assert colunas[coluna][:3] == colunas_antes[coluna][:3], coluna
    assert {k: v for k, v in colunas.items() if k != "sem_triagem"}.keys() == colunas_antes.keys()
    depois = _schema(engine)
    insp = inspect(engine)
    assert next(c for c in insp.get_columns("processos") if c["name"] == "id_caso")["nullable"] is True
    assert any(f["constrained_columns"] == ["tenant_id", "unidade_id"] and f["referred_table"] == "unidades"
               for f in insp.get_foreign_keys("processos"))

    # FKs compostas: processo sem caso e parte nunca cruzam NPJs.
    with engine.connect() as conn:
        unidade_daj = conn.execute(text("SELECT id FROM unidades WHERE tenant_id = 1 LIMIT 1")).scalar_one()
        unidade_outro = conn.execute(text("SELECT id FROM unidades WHERE tenant_id = 2 LIMIT 1")).scalar_one()
        usuario = conn.execute(text("SELECT id FROM usuarios WHERE tenant_id = 1 LIMIT 1")).scalar_one()
        atendido_outro = conn.execute(text("SELECT id FROM atendidos WHERE tenant_id = 2 LIMIT 1")).scalar_one()
    novo_processo = (
        "INSERT INTO processos (tenant_id, especie, status, id_criado_por, unidade_id) "
        "VALUES (1, 'Ação', 1, :u, :unidade)"
    )
    with pytest.raises(IntegrityError) as erro, engine.begin() as conn:
        conn.execute(text(novo_processo), {"u": usuario, "unidade": unidade_outro})
    assert erro.value.orig.args[0] == 1452
    with engine.begin() as conn:
        processo = conn.execute(text(novo_processo), {"u": usuario, "unidade": unidade_daj}).lastrowid
        parte = conn.execute(text(
            "INSERT INTO atendidos (tenant_id, nome, status, sem_triagem, unidade_id) "
            "VALUES (1, 'Parte Fictícia', 1, 1, :unidade)"), {"unidade": unidade_daj}).lastrowid
        conn.execute(text(
            "INSERT INTO processo_partes (tenant_id, id_processo, id_atendido, polo) "
            "VALUES (1, :p, :a, 'passivo')"), {"p": processo, "a": parte})
        conn.execute(text(
            "INSERT INTO atendido_nomes (tenant_id, id_atendido, nome) VALUES (1, :a, 'UFMG')"),
            {"a": parte})
    for sql, valores in (
        ("INSERT INTO processo_partes (tenant_id, id_processo, id_atendido) VALUES (1, :p, :a)",
         {"p": processo, "a": atendido_outro}),
        ("INSERT INTO atendido_nomes (tenant_id, id_atendido, nome) VALUES (1, :a, 'X')",
         {"a": atendido_outro}),
    ):
        with pytest.raises(IntegrityError) as erro, engine.begin() as conn:
            conn.execute(text(sql), valores)
        assert erro.value.orig.args[0] == 1452
    with pytest.raises(IntegrityError) as erro, engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO atendido_nomes (tenant_id, id_atendido, nome) VALUES (1, :a, 'UFMG')"),
            {"a": parte})
    assert erro.value.orig.args[0] == 1062

    # O downgrade recusa antes de qualquer DDL enquanto houver processo sem
    # caso ou parte sem triagem.
    with pytest.raises(RuntimeError, match="Remova-os antes do downgrade"):
        command.downgrade(cfg, DJEN)
    assert _schema(engine) == depois
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM atendido_nomes"))
        conn.execute(text("DELETE FROM processo_partes"))
        conn.execute(text("DELETE FROM processos WHERE id = :p"), {"p": processo})
        conn.execute(text("DELETE FROM atendidos WHERE id = :a"), {"a": parte})
    command.downgrade(cfg, DJEN)
    assert _schema(engine) == antes
    assert _colunas_atendido(engine) == colunas_antes
    command.upgrade(cfg, AVULSOS)
    assert _schema(engine) == depois


def test_migration_djen_acervo(mysql_descartavel):
    """Acervo até seus contextos: unicode, unicidade, FKs e rollback.

    Fixar a revisão mantém a comparação exata do esquema desta migration;
    tabelas posteriores têm seus próprios testes, inclusive M1 de anexos.
    """
    from scripts.seed_database import seed_database
    engine, cfg = mysql_descartavel
    command.upgrade(cfg, AVULSOS)
    seed_database(engine, senha="123456", tenants=("daj-ufmg", "npj-demo"))
    antes = _schema(engine)
    command.upgrade(cfg, "27f86bd31ac9")
    depois = _schema(engine)
    assert set(depois) - set(antes) == {"djen_publicacoes", "djen_classificacoes", "djen_classificacao_historico", "djen_consultas", "djen_consulta_resultados", "djen_monitoramentos", "djen_publicacao_unidades", "djen_contextos", "djen_modelos", "djen_publicacao_contextos", "djen_contexto_historico"}
    texto = "Intimação — prazo ≥ 15 dias 📎"
    novo = "INSERT INTO djen_publicacoes (tenant_id, id_djen, numero_processo, data_disponibilizacao, texto_plano, capturada_em) VALUES (:t, 1, '00000000020268130001', '2026-11-05', :texto, NOW())"
    with engine.begin() as conn:
        p1 = conn.execute(text(novo), {"t": 1, "texto": texto}).lastrowid
        p2 = conn.execute(text(novo), {"t": 2, "texto": texto}).lastrowid
        assert conn.execute(text("SELECT texto_plano FROM djen_publicacoes WHERE tenant_id=1")).scalar_one() == texto
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(text(novo), {"t": 1, "texto": texto})
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(text("INSERT INTO djen_classificacoes (tenant_id, id_publicacao, rotulo, origem) VALUES (1, :p, 'relevante', 'classificacao')"), {"p": p2})
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO djen_classificacoes (tenant_id, id_publicacao, rotulo, origem) VALUES (1, :p, 'relevante', 'classificacao')"), {"p": p1})
    command.downgrade(cfg, AVULSOS)
    assert _schema(engine) == antes
    command.upgrade(cfg, "27f86bd31ac9")
    assert _schema(engine) == depois


def test_acervo_concorrente_mysql(mysql_descartavel):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from datetime import date
    from flask import Flask
    from sqlalchemy.orm import Session
    from scripts.seed_database import seed_database
    from gestaolegal.repositories.djen_acervo_repository import DjenAcervoRepository
    from gestaolegal.utils.request_context import contexto_tenant
    engine, cfg = mysql_descartavel
    command.upgrade(cfg, 'head')
    seed_database(engine, senha='123456', tenants=('daj-ufmg', 'npj-demo'))
    app = Flask(__name__)
    barreira = Barrier(2)
    def gravar():
        with app.test_request_context(), contexto_tenant(1), Session(engine) as session:
            repo = object.__new__(DjenAcervoRepository)
            repo.session = session
            barreira.wait(timeout=10)
            pid = repo.guardar(dict(id_djen=98123, numero_processo='00000000020268130001', data_disponibilizacao=date(2026,11,5), texto_plano='Texto sintético 📎'))
            session.commit()
            return pid
    with ThreadPoolExecutor(max_workers=2) as executor:
        ids = list(executor.map(lambda _: gravar(), range(2)))
    assert ids[0] == ids[1]
    with engine.connect() as conn:
        assert conn.execute(text('SELECT COUNT(*) FROM djen_publicacoes')).scalar_one() == 1
        assert conn.execute(text('SELECT COUNT(*) FROM djen_classificacoes')).scalar_one() == 1


def test_monitoramento_migra_acesso_e_oabs(mysql_descartavel):
    from scripts.seed_database import seed_database
    engine,cfg=mysql_descartavel
    command.upgrade(cfg,'b3c4d5e6f7a8')
    seed_database(engine,senha='123456',tenants=('daj-ufmg','npj-demo'))
    with engine.begin() as conn:
        pid=conn.execute(text("INSERT INTO djen_publicacoes (tenant_id,id_djen,numero_processo,data_disponibilizacao,capturada_em) VALUES (1,880001,'00000000020268130001','2026-11-01',NOW())")).lastrowid
        qid=conn.execute(text("INSERT INTO djen_consultas (tenant_id,origem,parametros,inicio,status,unidade_id) VALUES (1,'parte','{}',NOW(),'ok',1)")).lastrowid
        conn.execute(text("INSERT INTO djen_consulta_resultados (tenant_id,id_consulta,id_publicacao) VALUES (1,:q,:p)"),{'q':qid,'p':pid})
        conn.execute(text("INSERT INTO djen_oabs (tenant_id,numero_oab,uf_oab,ativo,criado_em,unidade_id) VALUES (1,'123456','MG',0,NOW(),1)"))
    command.upgrade(cfg,'head')
    with engine.begin() as conn:
        assert conn.execute(text('SELECT id_publicacao,unidade_id,origem FROM djen_publicacao_unidades WHERE tenant_id=1')).one()==(pid,1,'parte')
        # A OAB do orientador do seed (990001, pausada) também migra.
        assert sorted(conn.execute(text('SELECT valor,ativo FROM djen_monitoramentos WHERE tenant_id=1')).all())==[('123456/MG',0),('990001/MG',0)]
        conn.execute(text('DELETE FROM djen_consulta_resultados WHERE tenant_id=1'))
        conn.execute(text('DELETE FROM djen_consultas WHERE tenant_id=1'))
        assert conn.execute(text('SELECT COUNT(*) FROM djen_publicacao_unidades WHERE tenant_id=1')).scalar()==1
        assert conn.execute(text('SELECT COUNT(*) FROM djen_publicacoes WHERE tenant_id=1')).scalar()==1


def test_sugestao_migration_e_fk_de_tenant(mysql_descartavel, monkeypatch):
    """Contextos saem, a sugestão entra; o downgrade devolve a estrutura exata."""
    # gestaolegal.database.tables importa a Config, que exige estas variáveis;
    # o teste não usa a aplicação, só o banco descartável.
    for nome in ('DB_USER', 'DB_PASSWORD', 'DB_HOST', 'DB_NAME', 'JWT_SECRET_KEY'):
        monkeypatch.setenv(nome, 'teste-descartavel')
    from scripts.seed_database import seed_database
    engine, cfg = mysql_descartavel
    command.upgrade(cfg, 'd6e7f8a9b0c1')
    seed_database(engine, senha='123456', tenants=('daj-ufmg', 'npj-demo'))
    with engine.begin() as conn:
        pid = conn.execute(text("INSERT INTO djen_publicacoes (tenant_id,id_djen,numero_processo,data_disponibilizacao,capturada_em) VALUES (1,880002,'00000000020268130001','2026-11-01',NOW())")).lastrowid
        conn.execute(text("INSERT INTO djen_classificacoes (tenant_id,id_publicacao,rotulo,origem) VALUES (1,:p,'relevante','busca_parte')"), {'p': pid})
        conn.execute(text("INSERT INTO djen_contextos (tenant_id,unidade_id,nome,nomes,tribunais,criado_em) VALUES (1,1,'Teste','[\"Parte Teste\"]','[]',NOW())"))
    antes = _schema(engine)
    command.upgrade(cfg, 'head')
    depois = _schema(engine)
    assert {'djen_contextos', 'djen_modelos', 'djen_treinos', 'djen_publicacao_contextos', 'djen_contexto_historico'} & set(depois) == set()
    assert {'djen_sugestao_treinos', 'djen_sugestao_modelos', 'djen_sugestoes'} <= set(depois)
    with engine.begin() as conn:
        tid = conn.execute(text("INSERT INTO djen_sugestao_treinos (tenant_id,unidade_id,token,ativo,motivo,status,etapa,solicitado_em,logs) VALUES (1,1,'a',1,'manual','na_fila','Na fila',NOW(),'[]')")).lastrowid
        mid = conn.execute(text("INSERT INTO djen_sugestao_modelos (tenant_id,unidade_id,treino_id,criado_em,artefato,metricas) VALUES (1,1,:t,NOW(),'{}','{}')"), {'t': tid}).lastrowid
    # Um treino ativo por unidade; NULL (finalizado) não conta.
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(text("INSERT INTO djen_sugestao_treinos (tenant_id,unidade_id,token,ativo,motivo,status,etapa,solicitado_em,logs) VALUES (1,1,'b',1,'manual','na_fila','Na fila',NOW(),'[]')"))
    with engine.begin() as conn:
        for token in ('c', 'd'):
            conn.execute(text("INSERT INTO djen_sugestao_treinos (tenant_id,unidade_id,token,ativo,motivo,status,etapa,solicitado_em,logs) VALUES (1,1,:k,NULL,'manual','erro','Falhou',NOW(),'[]')"), {'k': token})
    # Sugestão de outro tenant apontando para publicação e modelo do primeiro.
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(text("INSERT INTO djen_sugestoes (tenant_id,unidade_id,id_publicacao,modelo_id,score,calculada_em) VALUES (2,1,:p,:m,0.9,NOW())"), {'p': pid, 'm': mid})
    command.upgrade(cfg, 'head')  # sem nada a fazer
    command.downgrade(cfg, 'd6e7f8a9b0c1')
    # As tabelas antigas nasceram de ALTERs sucessivos: só a ordem das colunas muda.
    sem_ordem = lambda e: {t: dict(v, colunas=sorted(v["colunas"])) for t, v in e.items()}  # noqa: E731
    assert sem_ordem(_schema(engine)) == sem_ordem(antes)
    with engine.connect() as conn:
        assert conn.execute(text('SELECT COUNT(*) FROM djen_contextos')).scalar_one() == 0
        assert conn.execute(text('SELECT rotulo FROM djen_classificacoes WHERE id_publicacao=:p'), {'p': pid}).scalar_one() == 'relevante'
    command.upgrade(cfg, 'head')
    assert _schema(engine) == depois
    # Queda logo depois do CREATE TABLE da fila, antes dos CREATE INDEX: a
    # retomada cria os índices que faltam.
    from sqlalchemy.schema import CreateTable
    from gestaolegal.database.tables import metadata
    import importlib
    migration = importlib.import_module('migrations.versions.f3a5b7c9d1e2_djen_sugestao_relevancia')
    command.downgrade(cfg, 'd6e7f8a9b0c1')
    with engine.begin() as conn:
        for nome in migration.ANTIGAS:
            conn.execute(text(f'DROP TABLE {nome}'))
        conn.execute(CreateTable(metadata.tables['djen_sugestao_treinos']))
    command.upgrade(cfg, 'head')
    assert _schema(engine) == depois


def test_sugestao_funcional_e_concorrencia_mysql(mysql_descartavel, monkeypatch, tmp_path):
    """API real: dois pedidos de treino concorrentes, treino, upsert e filtro."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from sqlalchemy.orm import sessionmaker
    from scripts.seed_database import seed_database
    engine, cfg = mysql_descartavel
    command.upgrade(cfg, 'head')
    seed_database(engine, senha='123456', tenants=('daj-ufmg', 'npj-demo'))
    for nome in ('DB_USER', 'DB_PASSWORD', 'DB_HOST', 'DB_NAME', 'JWT_SECRET_KEY'):
        monkeypatch.setenv(nome, 'teste-descartavel')
    from gestaolegal import create_app
    from gestaolegal.config import Config as AppConfig
    from gestaolegal.database import session as db
    from gestaolegal.database.guarda_tenant import instalar_guarda
    from gestaolegal.services.djen_sugestao_service import DjenSugestaoService
    from gestaolegal.utils.request_context import contexto_tenant, sem_tenant
    monkeypatch.setattr(db, 'engine', engine)
    monkeypatch.setattr(db, 'SessionLocal', sessionmaker(bind=engine))
    class TestConfig(AppConfig):
        TESTING = True
        MAIL_SUPPRESS_SEND = True
        PRIVATE_FILES_ROOT = str(tmp_path)
        JWT_SECRET_KEY = 'teste-descartavel-sugestao-chave-com-mais-de-32-bytes'
    app = create_app(TestConfig)
    with sem_tenant('fixture MySQL descartável'), engine.begin() as conn:
        conn.execute(text('UPDATE tenants SET djen_ativo=1'))
        uid = conn.execute(text('SELECT id FROM unidades WHERE tenant_id=1 ORDER BY id LIMIT 1')).scalar_one()
        def publicar(id_djen, processo, texto):
            pub = conn.exec_driver_sql(
                "INSERT INTO djen_publicacoes (tenant_id,id_djen,numero_processo,data_disponibilizacao,capturada_em,texto_plano,destinatarios) VALUES (1,%s,%s,DATE_ADD('2026-06-01', INTERVAL %s DAY),NOW(),%s,'[]')",
                (id_djen, f"{processo:020d}", processo, texto)).lastrowid
            conn.exec_driver_sql("INSERT INTO djen_publicacao_unidades (tenant_id,id_publicacao,unidade_id,origem) VALUES (1,%s,%s,'parte')", (pub, uid))
            conn.exec_driver_sql("INSERT INTO djen_publicacao_origens (tenant_id,id_publicacao,unidade_id,tipo,valor,automatica,estimada,registrada_em) VALUES (1,%s,%s,'nome','Parte Sintetica',1,0,NOW())", (pub, uid))
            return pub
        for i in range(240):
            positivo = (i // 6) % 2 == 0
            texto = ('intimacao audiencia conciliacao prazo' if positivo else 'licitacao pregao fornecedor contrato') + f' ref{i}'
            pub = publicar(900000 + i, 1 + i // 6, texto)
            conn.exec_driver_sql("INSERT INTO djen_comunicacoes (tenant_id,id_publicacao,situacao,unidade_id) VALUES (1,%s,%s,%s)", (pub, 'vinculada' if positivo else 'descartada', uid))
            conn.exec_driver_sql("INSERT INTO djen_classificacoes (tenant_id,id_publicacao,rotulo,origem,rotulado_em) VALUES (1,%s,%s,%s,NOW())", (pub, 'relevante' if positivo else 'irrelevante', 'busca_parte' if positivo else 'descarte'))
        nova = publicar(990001, 900, 'intimacao audiencia conciliacao prazo nova')
        conn.exec_driver_sql("INSERT INTO djen_classificacoes (tenant_id,id_publicacao,rotulo,origem) VALUES (1,%s,'nao_classificado','captura')", (nova,))
    instalar_guarda(engine)
    client = app.test_client()
    def login(email):
        resp = client.post('/api/auth/login', json={'email': email, 'password': '123456'})
        assert resp.status_code == 200, resp.json
        h = {'Authorization': 'Bearer ' + resp.json['data']['token']}
        me = client.get('/api/user/me', headers=h).json['data']
        return {**h, 'X-Unidade-Id': str(me['unidades'][0]['id'])}
    h = login('admin@ufmg.br')
    assert h['X-Unidade-Id'] == str(uid)
    barreira = Barrier(2)
    def pedir():
        with app.test_client() as paralelo:
            barreira.wait(timeout=10)
            return paralelo.post('/api/djen/sugestao/treinar', headers=h, json={}).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: pedir(), range(2))) == [202, 409]
    from scripts.processar_djen_modelos import executar_item
    with app.test_request_context(), contexto_tenant(1):
        item = dict(DjenSugestaoService().proximo_na_fila())
    resultado = executar_item(app, 1, uid, item['id'], item['token'])
    assert resultado and resultado['metricas']['contagens']['exemplos'] == 240
    assert executar_item(app, 1, uid, item['id'], item['token']) is None  # já executado
    assert executar_item(app, 1, uid) == 1
    # ON DUPLICATE KEY: só modelo mais novo troca a sugestão gravada.
    with app.test_request_context(), contexto_tenant(1):
        s = DjenSugestaoService()
        from gestaolegal.repositories.djen_sugestao_repository import hash_texto
        texto_nova = 'intimacao audiencia conciliacao prazo nova'
        assert s.gravar_sugestoes(uid, resultado['id'], [dict(id_publicacao=nova, score=0.0, texto_hash=hash_texto(texto_nova))]) == 1
    acervo = client.get('/api/djen/acervo', headers=h, query_string={'sugestao': 'interessa'}).json['data']
    assert [x['id'] for x in acervo['items']] == [nova] and acervo['items'][0]['sugestao'] == 'interessa'
    dados = client.get('/api/djen/sugestao', headers=h).json['data']
    assert dados['modelo']['id'] == resultado['id'] and dados['treinos'][0]['status'] == 'concluido'


def test_sugestao_corridas_com_decisao_e_recaptura_mysql(mysql_descartavel, monkeypatch):
    """O lote da inferência lê candidatas; outra conexão decide uma e recaptura
    o texto de outra antes da gravação. No REPEATABLE READ o retrato do lote
    não vê nada disso: a gravação precisa ler com bloqueio."""
    import threading
    from datetime import date
    from sqlalchemy.orm import Session
    from scripts.seed_database import seed_database
    from gestaolegal.repositories.djen_acervo_repository import DjenAcervoRepository
    from gestaolegal.repositories.djen_sugestao_repository import DjenSugestaoRepository, hash_texto
    from gestaolegal.utils.request_context import contexto_tenant
    engine, cfg = mysql_descartavel
    command.upgrade(cfg, 'head')
    seed_database(engine, senha='123456', tenants=('daj-ufmg',))
    antigo, novo = 'texto antigo sintetico', 'texto novo sintetico'
    with engine.begin() as conn:
        uid = conn.execute(text('SELECT id FROM unidades WHERE tenant_id=1 ORDER BY id LIMIT 1')).scalar_one()
        tid = conn.execute(text("INSERT INTO djen_sugestao_treinos (tenant_id,unidade_id,token,motivo,status,etapa,solicitado_em,logs) VALUES (1,:u,'t','manual','concluido','Concluído',NOW(),'[]')"), {'u': uid}).lastrowid
        mid = conn.execute(text("INSERT INTO djen_sugestao_modelos (tenant_id,unidade_id,treino_id,criado_em,artefato,metricas) VALUES (1,:u,:t,NOW(),'{}','{}')"), {'u': uid, 't': tid}).lastrowid
        pids = []
        for i in range(4):
            pid = conn.execute(text("INSERT INTO djen_publicacoes (tenant_id,id_djen,numero_processo,data_disponibilizacao,capturada_em,texto_plano) VALUES (1,:i,:cnj,'2026-12-01',NOW(),:t)"), {'i': 880100 + i, 'cnj': f'{i + 1:020d}', 't': antigo}).lastrowid
            pids.append(pid)
            conn.execute(text("INSERT INTO djen_publicacao_origens (tenant_id,unidade_id,id_publicacao,tipo,valor,automatica,estimada,registrada_em) VALUES (1,:u,:p,'nome','Parte Sintetica',1,0,NOW())"), {'u': uid, 'p': pid})
        # A quarta já tem comunicação pendente na unidade: elegível até alguém decidir.
        conn.execute(text("INSERT INTO djen_comunicacoes (tenant_id,unidade_id,id_publicacao,situacao) VALUES (1,:u,:p,'pendente')"), {'u': uid, 'p': pids[3]})
    def contar(pid):
        with engine.connect() as conn:
            return conn.execute(text('SELECT COUNT(*) FROM djen_sugestoes WHERE id_publicacao=:p'), {'p': pid}).scalar_one()
    lote = lambda ps, t=antigo: [dict(id_publicacao=p, score=.9, texto_hash=hash_texto(t)) for p in ps]  # noqa: E731
    with contexto_tenant(1), Session(engine) as session:
        repo = object.__new__(DjenSugestaoRepository)
        repo.session = session
        repo.modelo_ativo(uid)  # abre o retrato, como no worker
        assert len(repo.candidatas(uid, mid)) == 4
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO djen_comunicacoes (tenant_id,unidade_id,id_publicacao,situacao) VALUES (1,:u,:p,'descartada')"), {'u': uid, 'p': pids[0]})
            conn.execute(text("UPDATE djen_publicacoes SET texto_plano=:t WHERE id=:p"), {'t': novo, 'p': pids[1]})
            conn.execute(text("DELETE FROM djen_sugestoes WHERE id_publicacao=:p"), {'p': pids[1]})
        assert repo.gravar_sugestoes(uid, mid, lote(pids[:3])) == 1
        assert (contar(pids[0]), contar(pids[1]), contar(pids[2])) == (0, 0, 1)
        # Recapturada: volta à fila e o mesmo modelo grava sobre o texto novo.
        assert pids[1] in [x['id'] for x in repo.candidatas(uid, mid)]
        assert repo.gravar_sugestoes(uid, mid, lote([pids[1]], novo)) == 1
        session.commit()

        # Decisão ainda sem commit: a gravação espera por ela e não grava.
        decisao = engine.connect()
        trans = decisao.begin()
        decisao.execute(text("UPDATE djen_comunicacoes SET situacao='descartada' WHERE id_publicacao=:p"), {'p': pids[3]})
        gravadas = []

        def gravar():
            with contexto_tenant(1):
                gravadas.append(repo.gravar_sugestoes(uid, mid, lote([pids[3]])))
        fio = threading.Thread(target=gravar)
        fio.start()
        fio.join(1.5)
        assert fio.is_alive()  # bloqueada pela decisão em curso
        trans.commit()
        decisao.close()
        fio.join(30)
        assert gravadas == [0] and contar(pids[3]) == 0

        # Mesmo modelo, texto trocado sem passar pela recaptura: ON DUPLICATE
        # KEY troca score, hash e horário juntos.
        with engine.begin() as conn:
            conn.execute(text("UPDATE djen_publicacoes SET texto_plano='terceiro texto' WHERE id=:p"), {'p': pids[2]})
        assert repo.gravar_sugestoes(uid, mid, [dict(id_publicacao=pids[2], score=.1, texto_hash=hash_texto('terceiro texto'))]) == 1
        with engine.connect() as conn:
            assert conn.execute(text('SELECT score, texto_hash FROM djen_sugestoes WHERE id_publicacao=:p'), {'p': pids[2]}).one() == (.1, hash_texto('terceiro texto'))

        # Recaptura de publicação decidida preserva a sugestão histórica.
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO djen_comunicacoes (tenant_id,unidade_id,id_publicacao,situacao) VALUES (1,:u,:p,'vinculada')"), {'u': uid, 'p': pids[2]})
        monkeypatch.setattr('gestaolegal.repositories.repository.get_session', lambda: session)
        for i in (1, 2):
            DjenAcervoRepository().guardar(dict(id_djen=880100 + i, numero_processo=f'{i + 1:020d}', data_disponibilizacao=date(2026, 12, 1), texto_plano='recapturado'))
        session.commit()
        assert (contar(pids[1]), contar(pids[2])) == (0, 1)


def test_filtro_polo_mysql_mesmo_destinatario(mysql_descartavel):
    from sqlalchemy import Column, Integer, JSON
    from gestaolegal.repositories.djen_filtros import filtrar_identificacao

    engine, _ = mysql_descartavel
    tabela = Table('publicacoes_polo_teste', MetaData(), Column('id', Integer, primary_key=True), Column('destinatarios', JSON))
    tabela.create(engine)
    with engine.begin() as conn:
        conn.execute(tabela.insert(), [
            {'id': 1, 'destinatarios': [{'nome': 'UFMG', 'polo': 'A'}, {'nome': 'Outra', 'polo': 'P'}]},
            {'id': 2, 'destinatarios': [{'nome': 'UFMG', 'polo': 'P'}, {'nome': 'Outra', 'polo': 'A'}]},
            {'id': 3, 'destinatarios': [{'nome': 'UFMG'}]},
            {'id': 4, 'destinatarios': [{'nome': 'UFMG_100%', 'polo': 'A'}]},
        ])
        for nome, polo, ids in [('ufmg', 'A', {1, 4}), ('UFMG', 'P', {2}),
                                ('Outra', 'P', {1}), ('UFMG_100%', 'A', {4}),
                                (None, 'P', {1, 2})]:
            stmt = filtrar_identificacao(select(tabela.c.id), tabela, 'mysql', nome_parte=nome, polo=polo)
            assert set(conn.execute(stmt).scalars()) == ids


def _colunas_de_texto(engine) -> dict[tuple, tuple]:
    with engine.connect() as conn:
        return {
            (r[0], r[1]): tuple(r[2:])
            for r in conn.execute(text(
                "SELECT TABLE_NAME, COLUMN_NAME, CHARACTER_SET_NAME, COLLATION_NAME, COLUMN_TYPE, "
                "IS_NULLABLE, COLUMN_DEFAULT, COLUMN_COMMENT FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() AND CHARACTER_SET_NAME IS NOT NULL"))
        }


def test_migration_utf8mb4(mysql_descartavel):
    """#191: gravar ou comparar texto fora do latin1 dava erro 1366 ou 1267."""
    from scripts.seed_database import seed_database

    engine, cfg = mysql_descartavel
    command.upgrade(cfg, "7c3e9a1f5b24")
    with engine.begin() as conn:
        # DEFAULT e COMMENT também precisam sobreviver ao MODIFY.
        conn.execute(text(
            "ALTER TABLE lembretes ADD COLUMN teste VARCHAR(20) CHARACTER SET latin1 "
            "COLLATE latin1_general_ci NOT NULL DEFAULT 'it''s 5% ção' COMMENT 'anotação'"))
    seed_database(engine, senha="123456", tenants=("daj-ufmg",))
    metadata = MetaData()
    metadata.reflect(engine)

    def dados():
        with engine.connect() as conn:
            return {
                t.name: sorted(map(repr, conn.execute(select(t))))
                for t in metadata.sorted_tables if t.name != "alembic_version"
            }

    antes, esquema_antes, dados_antes = _colunas_de_texto(engine), _indices(engine), dados()
    assert any(c[0] == "latin1" for c in antes.values())

    command.upgrade(cfg, "9d4b2f6a1c83")
    depois = _colunas_de_texto(engine)
    assert {c[0] for c in depois.values()} == {"utf8mb4"}
    # Charset e collation mudam; tipo, nulidade, DEFAULT e COMMENT ficam.
    assert {k: c[2:] for k, c in depois.items()} == {k: c[2:] for k, c in antes.items()}
    assert {depois[k][1] for k, c in antes.items() if c[0] == "latin1"} == {"utf8mb4_0900_ai_ci"}
    assert _indices(engine) == esquema_antes
    assert dados() == dados_antes

    with engine.begin() as conn:
        conn.execute(text("UPDATE atendidos SET obs = 'ж 😀' ORDER BY id LIMIT 1"))
        assert conn.execute(text("SELECT COUNT(*) FROM atendidos WHERE obs LIKE '%ж%'")).scalar() == 1
        assert conn.execute(text("SELECT COUNT(*) FROM usuarios WHERE email = 'ж@x.br'")).scalar() == 0

    # O downgrade não volta a latin1: perderia o que foi gravado depois.
    command.downgrade(cfg, "7c3e9a1f5b24")
    assert _colunas_de_texto(engine) == depois
    # Reexecutar é seguro, como depois de uma interrupção no meio.
    command.upgrade(cfg, "9d4b2f6a1c83")
    assert _colunas_de_texto(engine) == depois


def _indices(engine):
    return {t: (s["indices"], s["fks"], s["pk"]) for t, s in _schema(engine).items()}


# A revisão das origens, não "head": a retomada repete só ela (a seguinte não é reexecutável).
ORIGENS = "c5d6e7f8a9b0"


def test_origens_djen_grafias_equivalentes_e_retomada(mysql_descartavel):
    """Duas buscas por grafias iguais na collation (JOSE/JOSÉ) não derrubam a
    carga, uma carga interrompida é retomada repetindo o upgrade e, na
    retomada, o log exato promove a origem estimada já gravada."""
    from scripts.seed_database import seed_database
    engine, cfg = mysql_descartavel
    command.upgrade(cfg, "a7b8c9d0e1f2")
    seed_database(engine, senha="123456", tenants=("daj-ufmg",))
    with engine.begin() as conn:
        pid = conn.execute(text("INSERT INTO djen_publicacoes (tenant_id,id_djen,numero_processo,data_disponibilizacao,capturada_em) VALUES (1,880003,'00000000020268130001','2026-11-01',NOW())")).lastrowid
        for nome in ("JOSE DA SILVA", "José da Silva"):
            qid = conn.execute(text("INSERT INTO djen_consultas (tenant_id,origem,parametros,inicio,status,unidade_id,modo) VALUES (1,'parte',:p,NOW(),'ok',1,'manual')"), {"p": f'{{"nome": "{nome}"}}'}).lastrowid
            conn.execute(text("INSERT INTO djen_consulta_resultados (tenant_id,id_consulta,id_publicacao) VALUES (1,:q,:p)"), {"q": qid, "p": pid})
    command.upgrade(cfg, ORIGENS)
    consulta = text("SELECT valor, estimada FROM djen_publicacao_origens WHERE id_publicacao=:p")
    with engine.connect() as conn:
        assert conn.execute(consulta, {"p": pid}).all() == [("JOSE DA SILVA", 0)]
    # Carga interrompida: tabela criada, linhas parciais, revisão não marcada.
    command.stamp(cfg, "a7b8c9d0e1f2")
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM djen_publicacao_origens"))
    command.upgrade(cfg, ORIGENS)
    with engine.connect() as conn:
        assert conn.execute(consulta, {"p": pid}).all() == [("JOSE DA SILVA", 0)]
    # Retomada com estimativa persistida antes: o log exato a promove.
    command.stamp(cfg, "a7b8c9d0e1f2")
    with engine.begin() as conn:
        conn.execute(text("UPDATE djen_publicacao_origens SET estimada=1, automatica=1, registrada_em='2020-01-01'"))
    command.upgrade(cfg, ORIGENS)
    with engine.connect() as conn:
        assert conn.execute(text(
            "SELECT valor, estimada, automatica, registrada_em > '2020-01-01' FROM djen_publicacao_origens"
        )).all() == [("JOSE DA SILVA", 0, 1, 1)]  # consulta sem executor: automática
