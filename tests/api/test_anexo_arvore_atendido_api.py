"""Paginação, consultas limitadas e filtros antes de contar documentos pessoais."""
import pytest
from sqlalchemy import event, insert, select, update, delete
from gestaolegal.database.session import get_session
from gestaolegal.database.tables import (anexos, atendidos, casos, casos_atendidos,
    orientacao_juridica, atendido_xOrientacaoJuridica, processos, processo_partes, partes)
from gestaolegal.utils.request_context import sem_tenant
from gestaolegal.utils.tempo import agora_utc
from tests.api.conftest import get_success_data, UNIDADE_NL
from tests.api.test_caso_arquivos_navegador_api import papel, headers  # noqa: F401


@pytest.fixture
def acervo(client, app, auth_headers, sample_caso_data):
    pessoa = get_success_data(client.post('/api/atendido/simplificado', headers=auth_headers,
        json={'nome': 'Pessoa Árvore'}))['id']
    caso = get_success_data(client.post('/api/caso/', headers=auth_headers,
        json={**sample_caso_data, 'ids_clientes': [pessoa]}))['id']
    with app.app_context(), sem_tenant('teste: acervo da árvore'):
        session = get_session()
        c = session.execute(select(casos).where(casos.c.id == caso)).mappings().one()
        tenant, unidade, uid = c['tenant_id'], c['unidade_id'], c['id_criado_por']
        parte = session.execute(select(partes.c.id).where(partes.c.id_atendido == pessoa)).scalar()
        if parte is None:
            parte = session.execute(insert(partes).values(tenant_id=tenant, tipo='fisica',
                id_atendido=pessoa, criado_em=agora_utc())).lastrowid
        ids, orientacoes = [], []
        for i in range(207):
            id = session.execute(insert(processos).values(tenant_id=tenant, unidade_id=unidade,
                especie='Ação', identificacao=f'Avulso {i}', status=True, id_criado_por=uid)).lastrowid
            ids.append(id)
            session.execute(insert(processo_partes).values(tenant_id=tenant, id_processo=id, id_parte=parte,
                lado='representado' if i < 205 else None if i == 205 else 'adversario'))
            session.execute(insert(anexos).values(tenant_id=tenant, id_processo=id, nome=f'{i}.pdf',
                link_arquivo=f'{i}.pdf', indisponivel_origem=True))
        parte_pendente = session.execute(insert(partes).values(tenant_id=tenant, tipo='fisica',
            nome='Parte pendente', criado_em=agora_utc())).lastrowid
        session.execute(insert(processo_partes).values(tenant_id=tenant, id_processo=ids[0],
            id_parte=parte_pendente, lado=None))
        for status in (1, 0):
            id = session.execute(insert(orientacao_juridica).values(tenant_id=tenant, unidade_id=unidade,
                area_direito='civel', descricao='Orientação', status=status, id_usuario=uid)).lastrowid
            orientacoes.append(id)
            session.execute(insert(atendido_xOrientacaoJuridica).values(tenant_id=tenant,
                id_atendido=pessoa, id_orientacaoJuridica=id))
            session.execute(insert(anexos).values(tenant_id=tenant, id_orientacao=id, nome='orientacao.pdf',
                link_arquivo='orientacao.pdf', indisponivel_origem=True))
        session.commit()
    yield {'atendido': pessoa, 'caso': caso, 'processos': ids, 'orientacoes': orientacoes}
    with app.app_context(), sem_tenant('teste: remover acervo da árvore'):
        session = get_session()
        session.execute(delete(anexos).where(anexos.c.id_processo.in_(ids) | anexos.c.id_orientacao.in_(orientacoes)))
        session.execute(delete(processo_partes).where(processo_partes.c.id_processo.in_(ids)))
        session.execute(delete(processos).where(processos.c.id.in_(ids)))
        session.execute(delete(partes).where(partes.c.id == parte_pendente))
        session.execute(delete(atendido_xOrientacaoJuridica).where(atendido_xOrientacaoJuridica.c.id_orientacaoJuridica.in_(orientacoes)))
        session.execute(delete(orientacao_juridica).where(orientacao_juridica.c.id.in_(orientacoes)))
        session.commit()


def arvore(client, h, acervo, no='', **query):
    resposta = client.get(f"/api/atendido/{acervo['atendido']}/arvore", headers=h,
        query_string={'no': no, **query})
    assert resposta.status_code == 200, resposta.get_json()
    return get_success_data(resposta)


def test_paginacao_e_lado_nulo(client, auth_headers, acervo):
    raiz = arvore(client, auth_headers, acervo)
    assert [n['rotulo'] for n in raiz['itens']] == ['Documentos pessoais', 'Orientações', 'Casos', 'Processos sem caso']
    assert raiz['itens'][3]['arquivos'] == 205
    ids = []
    for page in range(1, 6):
        dados = arvore(client, auth_headers, acervo, 'avulsos', page=page)
        assert dados['total'] == 205
        assert len(dados['itens']) == (50 if page < 5 else 5)
        ids += [n['dono']['id'] for n in dados['itens']]
    assert len(set(ids)) == 205
    assert acervo['processos'][0] in ids  # outro vínculo com lado nulo não bloqueia o representado
    assert not set(acervo['processos'][-2:]) & set(ids)
    assert arvore(client, auth_headers, acervo, 'avulsos', page=6)['total'] == 205
    assert arvore(client, auth_headers, acervo, 'avulsos', page=6)['itens'] == []


def test_consultas_nao_crescem_por_item(client, app, auth_headers, acervo):
    with app.app_context():
        engine = get_session().get_bind()
    contagens = []
    def contar(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith('SELECT'):
            contagens.append(statement)
    event.listen(engine, 'before_cursor_execute', contar)
    try:
        arvore(client, auth_headers, acervo, 'avulsos', per_page=1)
        poucas = len(contagens)
        contagens.clear()
        arvore(client, auth_headers, acervo, 'avulsos', per_page=100)
        assert len(contagens) == poucas
        assert poucas < 20
    finally:
        event.remove(engine, 'before_cursor_execute', contar)


def test_permissoes_inativas_unidade_e_caso_vinculado(client, app, auth_headers, auth_headers_nl, acervo, papel, headers):
    root = arvore(client, headers, acervo)
    avulsos = arvore(client, headers, acervo, 'avulsos')
    participante = papel in ('estag_direito', 'colab_ext')
    assert avulsos['total'] == (0 if participante else 205)
    grupos = [n for n in root['itens'] if n['chave'] == 'avulsos']
    assert bool(grupos) == (not participante)
    if grupos:
        assert grupos[0]['arquivos'] == 205
    assert root['itens'][0]['pode_enviar'] == (papel != 'colab_proj')
    orientacoes = arvore(client, headers, acervo, 'orientacoes')
    assert [n['dono']['id'] for n in orientacoes['itens']] == [acervo['orientacoes'][0]]
    assert root['itens'][1]['arquivos'] == 1
    nos_caso = arvore(client, headers, acervo, f"caso:{acervo['caso']}")
    assert nos_caso['total'] == 1
    assert [n['rotulo'] for n in nos_caso['itens']] == ['Eventos']
    with app.app_context(), sem_tenant('teste: processo visível no caso'):
        session = get_session()
        session.execute(update(processos).where(processos.c.id == acervo['processos'][0])
                        .values(id_caso=acervo['caso']))
        # A presença do grupo depende de processos visíveis, não de anexos.
        session.execute(delete(anexos).where(anexos.c.id_processo == acervo['processos'][0]))
        session.commit()
    nos_caso = arvore(client, headers, acervo, f"caso:{acervo['caso']}")
    assert nos_caso['total'] == (1 if participante else 2)
    assert ('Processos' in [n['rotulo'] for n in nos_caso['itens']]) == (not participante)
    if not participante:
        assert next(n for n in nos_caso['itens'] if n['rotulo'] == 'Processos')['arquivos'] == 0
    assert client.get(f"/api/atendido/{acervo['atendido']}/arvore?no=caso:999999", headers=auth_headers).status_code == 404
    assert client.get(f"/api/atendido/{acervo['atendido']}/arvore", headers=auth_headers_nl).status_code == 404
    with app.app_context(), sem_tenant('teste: caso de outra unidade'):
        session = get_session()
        session.execute(update(casos).where(casos.c.id == acervo['caso']).values(unidade_id=UNIDADE_NL))
        session.commit()
    assert arvore(client, headers, acervo, 'casos')['total'] == 0
    assert client.get(f"/api/atendido/{acervo['atendido']}/arvore?no=caso:{acervo['caso']}", headers=headers).status_code == 404


def test_avulsos_visiveis_sem_arquivos_aparecem_mas_sem_processos_nao(client, app, auth_headers, acervo):
    with app.app_context(), sem_tenant('teste: avulsos sem arquivos'):
        session = get_session()
        session.execute(delete(anexos).where(anexos.c.id_processo.in_(acervo['processos'])))
        session.commit()
    grupos = [n for n in arvore(client, auth_headers, acervo)['itens'] if n['chave'] == 'avulsos']
    assert len(grupos) == 1
    assert grupos[0]['arquivos'] == 0
    with app.app_context(), sem_tenant('teste: nenhum avulso visível'):
        session = get_session()
        # Vincular os processos ao caso deixa o conjunto de avulsos vazio.
        session.execute(update(processos).where(processos.c.id.in_(acervo['processos'])).values(id_caso=acervo['caso']))
        session.commit()
    assert not any(n['chave'] == 'avulsos' for n in arvore(client, auth_headers, acervo)['itens'])
