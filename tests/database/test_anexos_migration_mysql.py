"""M1 no MySQL 8.0.42 descartável: dados, constraints e rollback."""
import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError

from tests.database.test_multitenant_mysql import mysql_descartavel, pytestmark

M1 = "e5f7a9b1c3d5"
ANTES = "d4e6f8a0b2c3"


def test_anexos_m1_mysql(mysql_descartavel):
    from scripts.seed_database import seed_database
    engine, cfg = mysql_descartavel
    command.upgrade(cfg, ANTES)
    seed_database(engine, senha="123456", tenants=("daj-ufmg", "npj-demo"))
    with engine.begin() as c:
        caso = c.execute(text("SELECT id FROM casos WHERE tenant_id=1 LIMIT 1")).scalar_one()
        outro = c.execute(text("SELECT id FROM casos WHERE tenant_id=1 AND id<>:id LIMIT 1"), {"id":caso}).scalar_one()
        atendido = c.execute(text("SELECT id FROM atendidos WHERE tenant_id=1 LIMIT 1")).scalar_one()
        pasta = c.execute(text("INSERT INTO pastasCaso(tenant_id,id_caso,nome,criado_em) VALUES(1,:id,'Documentos',NOW())"), {"id":caso}).lastrowid
        anexo = c.execute(text("INSERT INTO arquivosCaso(tenant_id,id_caso,id_pasta,link_arquivo) VALUES(1,:id,:p,'referencia-preservada.pdf')"), {"id":caso,"p":pasta}).lastrowid
    command.upgrade(cfg, M1)
    with engine.connect() as c:
        assert c.execute(text("SELECT link_arquivo FROM anexos WHERE id=:id"), {"id":anexo}).scalar_one() == 'referencia-preservada.pdf'
    # CHECK: nenhum ou dois donos; FK: arquivo/pai de outro dono; UNIQUE: raiz.
    invalidos = [
        ("INSERT INTO anexos(tenant_id) VALUES(1)", {}),
        ("INSERT INTO anexos(tenant_id,id_caso,id_atendido) VALUES(1,:c,:a)", {"c":caso,"a":atendido}),
        ("INSERT INTO anexos(tenant_id,id_caso,id_pasta) VALUES(1,:c,:p)", {"c":outro,"p":pasta}),
        ("INSERT INTO anexos(tenant_id,id_atendido,id_pasta) VALUES(1,:a,:p)", {"a":atendido,"p":pasta}),
        ("INSERT INTO pastas_anexos(tenant_id,id_caso,id_pasta_pai,nome,criado_em) VALUES(1,:c,:p,'Filha',NOW())", {"c":outro,"p":pasta}),
        ("INSERT INTO pastas_anexos(tenant_id,id_caso,nome,criado_em) VALUES(1,:c,'DOCUMENTOS',NOW())", {"c":caso}),
    ]
    for sql, params in invalidos:
        with pytest.raises((IntegrityError, OperationalError)), engine.begin() as c:
            c.execute(text(sql), params)
    with engine.begin() as c:
        nova = c.execute(text("INSERT INTO pastas_anexos(tenant_id,id_atendido,nome,criado_em) VALUES(1,:a,'Documentos',NOW())"), {"a":atendido}).lastrowid
    with pytest.raises(RuntimeError, match="downgrade recusado"):
        command.downgrade(cfg, ANTES)
    with engine.begin() as c:
        c.execute(text("DELETE FROM pastas_anexos WHERE id=:id"), {"id":nova})
    command.downgrade(cfg, ANTES)
    with engine.connect() as c:
        assert c.execute(text("SELECT id_pasta,link_arquivo FROM arquivosCaso WHERE id=:id"), {"id":anexo}).one() == (pasta,'referencia-preservada.pdf')
    command.upgrade(cfg, M1)
