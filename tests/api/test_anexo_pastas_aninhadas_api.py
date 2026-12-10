"""Contrato da hierarquia: ciclos, profundidade, unicidade e exclusão vazia."""
from tests.api.conftest import get_success_data
from tests.api.test_caso_arquivos_navegador_api import caso_id, _enviar  # noqa: F401


def criar(client, headers, caso, nome, pai=None):
    return client.post(f'/api/caso/{caso}/pastas', headers=headers,
                       json={'nome': nome, 'id_pasta_pai': pai})


def mover(client, headers, caso, pasta, pai):
    return client.patch(f'/api/caso/{caso}/pastas/{pasta}', headers=headers,
                        json={'id_pasta_pai': pai})


def test_ciclo_proprio_e_entre_pastas(client, auth_headers, caso_id):
    a = get_success_data(criar(client, auth_headers, caso_id, 'A'))['id']
    b = get_success_data(criar(client, auth_headers, caso_id, 'B', a))['id']
    assert mover(client, auth_headers, caso_id, a, a).status_code == 400
    assert mover(client, auth_headers, caso_id, a, b).status_code == 400
    assert mover(client, auth_headers, caso_id, b, None).status_code == 200
    assert mover(client, auth_headers, caso_id, a, b).status_code == 200


def test_limite_inclui_descendentes_ao_mover(client, auth_headers, caso_id):
    pai = None
    ids = []
    for nivel in range(5):
        resposta = criar(client, auth_headers, caso_id, f'Nível {nivel}', pai)
        assert resposta.status_code == 201
        pai = get_success_data(resposta)['id']
        ids.append(pai)
    assert criar(client, auth_headers, caso_id, 'Nível 6', pai).status_code == 400
    outro = get_success_data(criar(client, auth_headers, caso_id, 'Outro'))['id']
    assert mover(client, auth_headers, caso_id, ids[0], outro).status_code == 400
    assert mover(client, auth_headers, caso_id, ids[3], outro).status_code == 200


def test_nome_por_pai_e_reserva_apenas_na_raiz(client, auth_headers, caso_id):
    a = get_success_data(criar(client, auth_headers, caso_id, 'A'))['id']
    b = get_success_data(criar(client, auth_headers, caso_id, 'B'))['id']
    filho = get_success_data(criar(client, auth_headers, caso_id, 'Provas', a))['id']
    assert criar(client, auth_headers, caso_id, 'PROVAS', a).status_code == 409
    assert criar(client, auth_headers, caso_id, 'Provas', b).status_code == 201
    assert mover(client, auth_headers, caso_id, filho, b).status_code == 409
    assert criar(client, auth_headers, caso_id, 'Processos').status_code == 400
    assert criar(client, auth_headers, caso_id, 'Eventos', a).status_code == 201
    assert criar(client, auth_headers, caso_id, 'Processos', a).status_code == 201


def test_excluir_recusa_arquivo_em_neto_e_remove_subarvore_vazia(client, auth_headers, caso_id):
    a = get_success_data(criar(client, auth_headers, caso_id, 'A'))['id']
    b = get_success_data(criar(client, auth_headers, caso_id, 'B', a))['id']
    c = get_success_data(criar(client, auth_headers, caso_id, 'C', b))['id']
    arquivo = get_success_data(_enviar(client, auth_headers, caso_id))['id']
    rota_arquivo = f'/api/caso/{caso_id}/arquivos/{arquivo}'
    assert client.patch(rota_arquivo, headers=auth_headers, json={'id_pasta': c}).status_code == 200
    rota = f'/api/caso/{caso_id}/pastas/{a}'
    resposta = client.delete(rota, headers=auth_headers)
    assert resposta.status_code == 409
    assert resposta.get_json()['error']['details'] == {'arquivos': 1}
    assert client.patch(rota_arquivo, headers=auth_headers, json={'id_pasta': None}).status_code == 200
    assert client.delete(rota, headers=auth_headers).status_code == 200
    assert get_success_data(client.get(f'/api/caso/{caso_id}/pastas', headers=auth_headers))['pastas'] == []


def test_pai_invalido_ou_inexistente(client, auth_headers, caso_id):
    for pai in (True, False, 0, -1, '1', [], {}):
        assert criar(client, auth_headers, caso_id, 'Inválida', pai).status_code == 400
    assert criar(client, auth_headers, caso_id, 'Ausente', 999999999).status_code == 404


def test_evento_lista_hierarquia_e_arquivo_da_subpasta(client, auth_headers, caso_id):
    from io import BytesIO

    evento = get_success_data(client.post(
        f'/api/caso/{caso_id}/eventos', headers=auth_headers,
        data={'tipo': 'Documento', 'data_evento': '2026-12-09'},
    ))
    base = f"/api/evento/{evento['id']}"
    pai = get_success_data(client.post(
        f'{base}/pastas', headers=auth_headers, json={'nome': 'Provas'},
    ))
    filho = get_success_data(client.post(
        f'{base}/pastas', headers=auth_headers,
        json={'nome': 'Audiência', 'id_pasta_pai': pai['id']},
    ))
    arquivo = get_success_data(client.post(
        f'{base}/arquivos', headers=auth_headers,
        data={'arquivo': (BytesIO(b'%PDF-prova'), 'prova.pdf'), 'id_pasta': filho['id']},
    ))
    pastas = get_success_data(client.get(f'{base}/pastas', headers=auth_headers))['pastas']
    assert {p['id']: p['id_pasta_pai'] for p in pastas} == {
        pai['id']: None, filho['id']: pai['id'],
    }
    arquivos = get_success_data(client.get(f'{base}/arquivos', headers=auth_headers))['arquivos']
    assert [(a['id'], a['id_pasta']) for a in arquivos] == [(arquivo['id'], filho['id'])]
    nos = get_success_data(client.get(
        f'/api/caso/{caso_id}/arvore?no=eventos', headers=auth_headers,
    ))['itens']
    assert next(n for n in nos if n['dono']['id'] == evento['id'])['arquivos'] == 1
    assert client.get(f"{base}/arquivos/{arquivo['id']}/download", headers=auth_headers).data == b'%PDF-prova'
