"""Migra referências de eventos para anexos, sem mover os bytes do volume.

Tamanhos são preenchidos depois pelo script na API. eventos.arquivo fica
nesta série; não é mais consultado para leitura ou limpeza de anexos.
"""
from datetime import datetime, time
import sqlalchemy as sa
from alembic import op

revision = "f6a8b0c2d4e6"
down_revision = "e5f7a9b1c3d5"
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    total = conn.execute(sa.text("SELECT COUNT(*) FROM arquivosEvento a LEFT JOIN eventos e ON e.id=a.id_evento AND e.tenant_id=a.tenant_id WHERE e.id IS NULL")).scalar_one()
    if total:
        raise RuntimeError(f"Há {total} anexo(s) sem evento válido; migration recusada")
    rows = conn.execute(sa.text("SELECT a.link_arquivo,a.id_evento,a.tenant_id,a.indisponivel_origem,e.data_evento FROM arquivosEvento a JOIN eventos e ON e.id=a.id_evento AND e.tenant_id=a.tenant_id ORDER BY a.id")).mappings().all()
    for row in rows:
        ref = row['link_arquivo']
        nome = (ref or 'arquivo').rsplit('/', 1)[-1]
        prefixo, separador, resto = nome.partition('_')
        if separador and len(prefixo) == 32 and all(c in '0123456789abcdef' for c in prefixo):
            nome = resto or nome
        nome = nome[:255]
        data = row['data_evento']
        conn.execute(sa.text("INSERT INTO anexos(link_arquivo,nome,tamanho,criado_em,id_criado_por,id_pasta,indisponivel_origem,id_evento,tenant_id) VALUES(:ref,:nome,NULL,:data,NULL,NULL,:indisponivel,:evento,:tenant)"), {
            'ref':ref, 'nome':nome, 'data':datetime.combine(data, time()) if data else None,
            'indisponivel':row['indisponivel_origem'], 'evento':row['id_evento'], 'tenant':row['tenant_id'],
        })
    op.drop_table('arquivosEvento')


def downgrade():
    conn = op.get_bind()
    total = conn.execute(sa.text('SELECT COUNT(*) FROM anexos WHERE id_evento IS NOT NULL AND id_pasta IS NOT NULL')).scalar_one()
    if total:
        raise RuntimeError(f'Há {total} anexo(s) de evento em pasta; downgrade recusado')
    op.create_table('arquivosEvento',
        sa.Column('id',sa.Integer,primary_key=True,autoincrement=True),
        sa.Column('link_arquivo',sa.String(300),nullable=True),
        sa.Column('id_evento',sa.Integer,nullable=True),
        sa.Column('id_caso',sa.Integer,nullable=True),
        sa.Column('indisponivel_origem',sa.Boolean,nullable=False,server_default='0'),
        sa.Column('tenant_id',sa.Integer,nullable=False),
        sa.ForeignKeyConstraint(['tenant_id'],['tenants.id'],name='fk_arquivosEvento_tenant'),
        sa.ForeignKeyConstraint(['tenant_id','id_evento'],['eventos.tenant_id','eventos.id'],name='fkt_arquivosEvento_id_evento',ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['tenant_id','id_caso'],['casos.tenant_id','casos.id'],name='fkt_arquivosEvento_id_caso',ondelete='CASCADE'),
        mysql_charset='utf8mb4',mysql_collate='utf8mb4_0900_ai_ci',
    )
    op.create_index('ix_arquivosEvento_tenant_id','arquivosEvento',['tenant_id'])
    conn.execute(sa.text('INSERT INTO arquivosEvento(link_arquivo,id_evento,id_caso,indisponivel_origem,tenant_id) SELECT a.link_arquivo,a.id_evento,e.id_caso,a.indisponivel_origem,a.tenant_id FROM anexos a JOIN eventos e ON e.id=a.id_evento AND e.tenant_id=a.tenant_id'))
    conn.execute(sa.text('DELETE FROM anexos WHERE id_evento IS NOT NULL'))
