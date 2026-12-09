"""Formatos Office/ODF: conteúdo limpo, estrutura e bloqueio de conteúdo ativo."""
from io import BytesIO
import pytest
from werkzeug.datastructures import FileStorage
from gestaolegal.services.anexo_service import AnexoService, EXTENSOES_ANEXO, CONTEUDO_ATIVO
from gestaolegal.services.evento_service import EventoService, EXTENSOES_ANEXO_EVENTO
from gestaolegal.exceptions import ValidationException
from tests.office_fixtures import pacote, ole_com_streams
from tests.api.test_caso_arquivos_navegador_api import caso_id, _enviar  # noqa: F401
from tests.api.conftest import get_success_data

OOXML = {'.docx': 'word/', '.xlsx': 'xl/', '.pptx': 'ppt/'}
ODF = {'.odt': b'application/vnd.oasis.opendocument.text',
       '.ods': b'application/vnd.oasis.opendocument.spreadsheet',
       '.odp': b'application/vnd.oasis.opendocument.presentation'}


def limpo(ext, extras=None):
    if ext in OOXML:
        entradas = {'[Content_Types].xml': b'<Types/>', OOXML[ext] + 'document.xml': b'<document/>'}
    else:
        entradas = {'mimetype': ODF[ext], 'content.xml': b'<document/>'}
    entradas.update(extras or {})
    return pacote(**entradas)


LIMPOS = [(ext, limpo(ext)) for ext in (*OOXML, *ODF)] + [
    (ext, ole_com_streams({'WordDocument' if ext == '.doc' else 'Workbook': b'Arquivo limpo'}))
    for ext in ('.doc', '.xls')]


@pytest.mark.parametrize(('ext', 'conteudo'), LIMPOS)
def test_office_limpo_upload_e_download(client, auth_headers, caso_id, ext, conteudo):
    a = get_success_data(_enviar(client, auth_headers, caso_id, conteudo, 'arquivo' + ext))
    download = client.get(f"/api/caso/{caso_id}/arquivos/{a['id']}/download", headers=auth_headers)
    assert download.status_code == 200
    assert download.data == conteudo


@pytest.mark.parametrize(('ext', 'conteudo'), LIMPOS)
def test_evento_usa_mesma_validacao(app, ext, conteudo):
    with app.app_context():
        arquivo = FileStorage(stream=BytesIO(conteudo), filename='arquivo' + ext)
        EventoService._validar_anexo(arquivo)
        assert arquivo.stream.tell() == 0
    assert EXTENSOES_ANEXO_EVENTO == EXTENSOES_ANEXO


INVALIDOS = [
    ('.xls', b'MZ executavel'), ('.xls', bytes.fromhex('D0 CF 11 E0 A1 B1 1A E1')),
    *[(ext, pacote(**{'qualquer.txt': b'texto'})) for ext in (*OOXML, *ODF)],
    ('.xlsx', limpo('.docx')), ('.pptx', limpo('.xlsx')),
    ('.ods', limpo('.odt')), ('.odp', limpo('.ods')),
    ('.xlsx', pacote(**{'xl/workbook.xml': b'<x/>'})),
    ('.pptx', pacote(**{'[Content_Types].xml': b'<Types/>'})),
    *[(ext, limpo('.xlsx')) for ext in ('.zip', '.xlsm', '.docm', '.pptm', '.xlsb', '.xlam')],
]


@pytest.mark.parametrize(('ext', 'conteudo'), INVALIDOS)
def test_office_disfarce_ou_formato_recusado(client, auth_headers, caso_id, ext, conteudo):
    resposta = _enviar(client, auth_headers, caso_id, conteudo, 'arquivo' + ext)
    assert resposta.status_code == 400
    assert get_success_data(client.get(f'/api/caso/{caso_id}/arquivos', headers=auth_headers))['arquivos'] == []


ATIVOS = [
    (ext, limpo(ext, {nome: conteudo}))
    for ext in OOXML
    for nome, conteudo in [
        ('vbaProject.bin', b'macro'), ('custom/nested/VBAPROJECT.BIN', b'macro'),
        (OOXML[ext] + 'embeddings/oleObject1.bin', b'OLE'),
        (OOXML[ext] + 'embeddings/objeto.dat', b'MZ executavel'),
        (OOXML[ext] + 'embeddings/objeto.bin', b'\x7fELF executavel'),
    ]
] + [
    (ext, limpo(ext, {pasta + '/modulo.xml': b'macro'}))
    for ext in ODF for pasta in ('Basic', 'Scripts')
] + [
    (ext, ole_com_streams({'WordDocument': b'limpo', caminho: b'macro'}))
    for ext in ('.doc', '.xls')
    for caminho in ('_VBA_PROJECT', 'Macros/VBA/dir', 'Projeto/_vba_project')
]


@pytest.mark.parametrize(('ext', 'conteudo'), ATIVOS)
def test_conteudo_ativo_recusado_no_caso_e_evento(client, app, auth_headers, caso_id, ext, conteudo):
    resposta = _enviar(client, auth_headers, caso_id, conteudo, 'arquivo' + ext)
    assert resposta.status_code == 400
    assert resposta.json['error']['message'] == CONTEUDO_ATIVO
    assert get_success_data(client.get(f'/api/caso/{caso_id}/arquivos', headers=auth_headers))['arquivos'] == []
    with app.app_context(), pytest.raises(ValidationException, match=CONTEUDO_ATIVO):
        EventoService._validar_anexo(FileStorage(stream=BytesIO(conteudo), filename='arquivo' + ext))


@pytest.mark.parametrize('ext', OOXML)
def test_embutido_inofensivo_nao_e_executavel(client, auth_headers, caso_id, ext):
    conteudo = limpo(ext, {OOXML[ext] + 'embeddings/nota.txt': b'Nota sem executavel'})
    assert _enviar(client, auth_headers, caso_id, conteudo, 'arquivo' + ext).status_code == 201


def test_nome_de_macro_no_texto_ole_nao_e_projeto(client, auth_headers, caso_id):
    conteudo = ole_com_streams({'WordDocument': b'Texto que menciona _VBA_PROJECT e Macros/VBA'})
    assert _enviar(client, auth_headers, caso_id, conteudo, 'arquivo.doc').status_code == 201


def test_substituicao_ativa_preserva_original(client, auth_headers, caso_id):
    original = limpo('.xlsx')
    anexo = get_success_data(_enviar(client, auth_headers, caso_id, original, 'limpo.xlsx'))
    resposta = client.put(f"/api/caso/{caso_id}/arquivos/{anexo['id']}", headers=auth_headers,
        data={'arquivo': (BytesIO(limpo('.xlsx', {'xl/vbaProject.bin': b'macro'})), 'novo.xlsx')})
    assert resposta.status_code == 400
    assert resposta.json['error']['message'] == CONTEUDO_ATIVO
    download = client.get(f"/api/caso/{caso_id}/arquivos/{anexo['id']}/download", headers=auth_headers)
    assert download.data == original
