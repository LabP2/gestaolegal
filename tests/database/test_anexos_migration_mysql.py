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


def test_anexos_m2_mysql(mysql_descartavel):
    from scripts.seed_database import seed_database
    engine, cfg = mysql_descartavel
    command.upgrade(cfg, M1)
    seed_database(engine, senha="123456", tenants=("daj-ufmg",))
    with engine.begin() as c:
        eventos = c.execute(text('SELECT id,id_caso FROM eventos WHERE tenant_id=1 ORDER BY id LIMIT 3')).all()
        assert len(eventos) == 3
        for i, (evento, caso) in enumerate(eventos):
            c.execute(text("UPDATE eventos SET data_evento='2026-12-09',status=:ativo WHERE id=:id"), {'ativo':i != 2,'id':evento})
            ref = ('a'*32+'_nome.pdf') if i == 0 else f'legado-{i}.pdf'
            c.execute(text('INSERT INTO arquivosEvento(tenant_id,id_evento,id_caso,link_arquivo,indisponivel_origem) VALUES(1,:e,:c,:r,:i)'), {'e':evento,'c':caso,'r':ref,'i':i==1})
        antes = c.execute(text('SELECT tenant_id,id_evento,link_arquivo,indisponivel_origem FROM arquivosEvento ORDER BY id_evento,link_arquivo')).all()
    command.upgrade(cfg, 'f6a8b0c2d4e6')
    with engine.connect() as c:
        assert c.execute(text('SELECT tenant_id,id_evento,link_arquivo,indisponivel_origem FROM anexos WHERE id_evento IS NOT NULL ORDER BY id_evento,link_arquivo')).all() == antes
        rows = c.execute(text('SELECT nome,tamanho,criado_em,id_criado_por,id_caso FROM anexos WHERE id_evento IS NOT NULL ORDER BY id_evento')).all()
        assert [r.nome for r in rows] == ['nome.pdf','legado-1.pdf','legado-2.pdf']
        assert all(r.tamanho is None and r.id_criado_por is None and r.id_caso is None for r in rows)
        assert all(str(r.criado_em) == '2026-12-09 00:00:00' for r in rows)
    command.downgrade(cfg, M1)
    with engine.connect() as c:
        assert c.execute(text('SELECT tenant_id,id_evento,link_arquivo,indisponivel_origem FROM arquivosEvento ORDER BY id_evento,link_arquivo')).all() == antes
    command.upgrade(cfg, 'f6a8b0c2d4e6')
