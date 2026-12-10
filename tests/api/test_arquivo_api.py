"""Arquivos gerais (módulo "Arquivos" da v2)."""

import os
from io import BytesIO

import pytest
from flask.testing import FlaskClient

from tests.api.conftest import (
    TENANT_DAJ,
    TENANT_OUTRO,
    UNIDADE_OUTRO,
    clean_tables,
    criar_usuario,
    get_success_data,
    headers_para,
)
from tests.office_fixtures import pacote
from tests.api.test_tenant_isolamento import OUTRO_EMAIL, OUTRO_SENHA


@pytest.fixture(autouse=True)
def arquivos_dir(tmp_path, monkeypatch, app):
    """Aponta a raiz privada para um tmpdir; o service resolve tenant e categoria.

    Devolve a pasta `arquivos` do tenant 1 (DAJ), onde os uploads dos testes
    caem: `<raiz>/1/arquivos`.
    """
    monkeypatch.setitem(app.config, "PRIVATE_FILES_ROOT", str(tmp_path))
    destino = tmp_path / str(TENANT_DAJ) / "arquivos"
    destino.mkdir(parents=True)
    with app.app_context():
        clean_tables("arquivos")
    return destino


def caminho_do_arquivo(arquivos_dir, ref: str) -> str:
    """`arquivos.caminho` é referência relativa à categoria, não caminho absoluto."""
    return os.path.join(str(arquivos_dir), ref)


def arquivo_existe(arquivos_dir, ref: str) -> bool:
    return os.path.isfile(caminho_do_arquivo(arquivos_dir, ref))


def _criar(client: FlaskClient, headers: dict[str, str], titulo="Regimento", nome="regimento.docx", conteudo=None, descricao="Descrição do regimento"):
    if conteudo is None:
        conteudo = pacote(**{"[Content_Types].xml": b"<Types/>", "word/document.xml": b"<document/>"})
    data = {"titulo": titulo, "descricao": descricao, "arquivo": (BytesIO(conteudo), nome)}
    return client.post("/api/arquivo/", data=data, headers=headers, content_type="multipart/form-data")


class TestCriar:
    def test_admin_cria(self, client, auth_headers, arquivos_dir):
        response = _criar(client, auth_headers)
        assert response.status_code == 201
        data = get_success_data(response)
        assert data["titulo"] == "Regimento"
        assert data["nome"] == "regimento.docx"
        assert data["descricao"] == "Descrição do regimento"
        assert data["id_criado_por"] is not None
        assert not os.path.isabs(data["caminho"])
        assert str(arquivos_dir) not in data["caminho"]
        assert arquivo_existe(arquivos_dir, data["caminho"])
        assert len(os.listdir(arquivos_dir)) == 1

    def test_professor_cria(self, client, prof_auth_headers):
        assert _criar(client, prof_auth_headers).status_code == 201

    def test_estagiario_nao_cria(self, client, estagiario_auth_headers):
        response = _criar(client, estagiario_auth_headers)
        assert response.status_code == 403
        assert "permissão" in response.get_json()["error"]["message"]

    def test_sem_arquivo(self, client, auth_headers):
        response = client.post("/api/arquivo/", data={"titulo": "X"}, headers=auth_headers, content_type="multipart/form-data")
        assert response.status_code == 400
        assert "adicionar um arquivo" in response.get_json()["error"]["message"]

    def test_sem_titulo(self, client, auth_headers, arquivos_dir):
        response = _criar(client, auth_headers, titulo="  ")
        assert response.status_code == 400
        assert "título" in response.get_json()["error"]["message"]
        assert os.listdir(arquivos_dir) == []

    def test_titulo_longo(self, client, auth_headers):
        response = _criar(client, auth_headers, titulo="a" * 151)
        assert response.status_code == 400

    def test_aceita_tipos_permitidos(self, client, auth_headers):
        assert _criar(client, auth_headers, nome="planilha.xlsx", conteudo=pacote(**{"[Content_Types].xml": b"<Types/>", "xl/workbook.xml": b"<workbook/>"})).status_code == 201
        assert _criar(client, auth_headers, nome="foto.png", conteudo=b"\x89PNG\r\n\x1a\nfoto").status_code == 201


class TestListar:
    def test_lista_paginada_com_busca(self, client, auth_headers, estagiario_auth_headers):
        _criar(client, auth_headers, titulo="Regimento interno")
        _criar(client, auth_headers, titulo="Modelo de petição", descricao="Petição inicial")
        _criar(client, auth_headers, titulo="Calendário")

        data = get_success_data(client.get("/api/arquivo/", headers=estagiario_auth_headers))
        assert data["total"] == 3
        assert data["items"][0]["titulo"] == "Calendário"  # mais recente primeiro
        assert data["items"][0]["criado_por"]

        data = get_success_data(client.get("/api/arquivo/?search=petição", headers=auth_headers))
        assert [i["titulo"] for i in data["items"]] == ["Modelo de petição"]

        data = get_success_data(client.get("/api/arquivo/?per_page=2&page=2", headers=auth_headers))
        assert len(data["items"]) == 1 and data["total_pages"] == 2

    def test_busca_por_id(self, client, auth_headers):
        arquivo_id = get_success_data(_criar(client, auth_headers))["id"]
        data = get_success_data(client.get(f"/api/arquivo/{arquivo_id}", headers=auth_headers))
        assert data["id"] == arquivo_id

    def test_inexistente(self, client, auth_headers):
        assert client.get("/api/arquivo/9999", headers=auth_headers).status_code == 404


class TestEditar:
    def test_edita_so_texto(self, client, auth_headers, arquivos_dir):
        criado = get_success_data(_criar(client, auth_headers))
        response = client.put(
            f"/api/arquivo/{criado['id']}",
            data={"titulo": "Novo título", "descricao": ""},
            headers=auth_headers,
            content_type="multipart/form-data",
        )
        assert response.status_code == 200
        data = get_success_data(response)
        assert data["titulo"] == "Novo título"
        assert data["descricao"] is None
        assert data["caminho"] == criado["caminho"]
        assert len(os.listdir(arquivos_dir)) == 1

    def test_substitui_arquivo(self, client, auth_headers, arquivos_dir):
        criado = get_success_data(_criar(client, auth_headers))
        response = client.put(
            f"/api/arquivo/{criado['id']}",
            data={"titulo": "Regimento", "arquivo": (BytesIO(b"%PDF-1.4 novo"), "regimento_v2.pdf")},
            headers=auth_headers,
            content_type="multipart/form-data",
        )
        assert response.status_code == 200
        data = get_success_data(response)
        assert data["nome"] == "regimento_v2.pdf"
        assert data["caminho"] != criado["caminho"]
        assert not arquivo_existe(arquivos_dir, criado["caminho"])
        assert len(os.listdir(arquivos_dir)) == 1

    def test_colab_externo_edita(self, client, auth_headers, app):
        from tests.api.conftest import criar_usuario, headers_para

        with app.app_context():
            criar_usuario("colabext@gl.com", "senha123!", "colab_ext", "Colab Externo")
        headers = headers_para(client, "colabext@gl.com", "senha123!")
        criado = get_success_data(_criar(client, auth_headers))
        response = client.put(
            f"/api/arquivo/{criado['id']}", data={"titulo": "Editado"}, headers=headers, content_type="multipart/form-data"
        )
        assert response.status_code == 200


class TestExcluir:
    def test_admin_exclui_e_apaga_do_disco(self, client, auth_headers, arquivos_dir):
        criado = get_success_data(_criar(client, auth_headers))
        assert client.delete(f"/api/arquivo/{criado['id']}", headers=auth_headers).status_code == 200
        assert client.get(f"/api/arquivo/{criado['id']}", headers=auth_headers).status_code == 404
        assert os.listdir(arquivos_dir) == []

    def test_colab_externo_nao_exclui(self, client, auth_headers, app):
        from tests.api.conftest import criar_usuario, headers_para

        with app.app_context():
            criar_usuario("colabext2@gl.com", "senha123!", "colab_ext", "Colab Externo")
        headers = headers_para(client, "colabext2@gl.com", "senha123!")
        criado = get_success_data(_criar(client, auth_headers))
        assert client.delete(f"/api/arquivo/{criado['id']}", headers=headers).status_code == 403


class TestDownload:
    def test_download_com_nome_original(self, client, auth_headers, estagiario_auth_headers):
        criado = get_success_data(_criar(client, auth_headers, conteudo=b"abc123", nome="ata reunião.txt"))
        response = client.get(f"/api/arquivo/{criado['id']}/download", headers=estagiario_auth_headers)
        assert response.status_code == 200
        assert response.data == b"abc123"
        assert "reuni" in response.headers["Content-Disposition"]

    def test_download_sem_login(self, client, auth_headers):
        criado = get_success_data(_criar(client, auth_headers))
        assert client.get(f"/api/arquivo/{criado['id']}/download").status_code == 401

    def test_download_marca_resposta_como_privada(self, client, auth_headers):
        criado = get_success_data(_criar(client, auth_headers))
        response = client.get(f"/api/arquivo/{criado['id']}/download", headers=auth_headers)
        assert response.headers["Cache-Control"] == "private, no-store"

    def test_download_de_arquivo_ausente_do_volume(self, client, auth_headers, arquivos_dir):
        criado = get_success_data(_criar(client, auth_headers))
        os.remove(caminho_do_arquivo(arquivos_dir, criado["caminho"]))
        assert client.get(f"/api/arquivo/{criado['id']}/download", headers=auth_headers).status_code == 404

    def test_registro_sem_caminho_nao_monta_caminho_pelo_nome(
        self, client, auth_headers, arquivos_dir, app
    ):
        """Herdado da 2.0: sem `caminho`, é 404 tratado — nunca raiz + `nome`."""
        criado = get_success_data(_criar(client, auth_headers))
        ref = criado["caminho"]
        os.rename(
            caminho_do_arquivo(arquivos_dir, ref),
            caminho_do_arquivo(arquivos_dir, criado["nome"]),
        )
        with app.app_context():
            from gestaolegal.database.session import transaction
            from gestaolegal.repositories.arquivo_repository import ArquivoRepository

            from gestaolegal.utils.request_context import contexto_tenant

            with contexto_tenant(1), transaction():
                ArquivoRepository().update(criado["id"], {"caminho": None})

        response = client.get(f"/api/arquivo/{criado['id']}/download", headers=auth_headers)
        assert response.status_code == 404


class TestTenant:
    """Cada NPJ grava na sua pasta e não alcança a do outro (PR 8)."""

    def test_upload_vai_para_a_pasta_do_tenant_e_nao_vaza(
        self, client, app, auth_headers, arquivos_dir
    ):
        # Mesma conta do outro NPJ de test_tenant_isolamento: o banco da suíte
        # é compartilhado, e uma segunda conta no tenant 2 quebraria a
        # asserção de lá sobre quem existe nesse tenant.
        with app.app_context():
            criar_usuario(
                OUTRO_EMAIL, OUTRO_SENHA, "admin", "Admin Outro NPJ",
                tenant_id=TENANT_OUTRO,
            )
        headers_outro = headers_para(client, OUTRO_EMAIL, OUTRO_SENHA, unidade=UNIDADE_OUTRO)

        do_outro = get_success_data(
            _criar(client, headers_outro, conteudo=b"sigiloso do outro NPJ", nome="outro.txt")
        )
        raiz = arquivos_dir.parent.parent
        pasta_outro = raiz / str(TENANT_OUTRO) / "arquivos"
        assert (pasta_outro / do_outro["caminho"]).read_bytes() == b"sigiloso do outro NPJ"
        assert not (arquivos_dir / do_outro["caminho"]).exists()

        # A DAJ não baixa o arquivo do outro NPJ, nem o vê na lista.
        download = client.get(f"/api/arquivo/{do_outro['id']}/download", headers=auth_headers)
        assert download.status_code == 404
        lista = get_success_data(client.get("/api/arquivo/", headers=auth_headers))
        itens = lista["items"] if isinstance(lista, dict) else lista
        assert do_outro["id"] not in {item["id"] for item in itens}

        # O dono continua baixando normalmente.
        proprio = client.get(f"/api/arquivo/{do_outro['id']}/download", headers=headers_outro)
        assert proprio.status_code == 200
        assert proprio.data == b"sigiloso do outro NPJ"


class TestVolume:
    def test_falha_de_banco_nao_deixa_orfao(self, client, auth_headers, arquivos_dir, monkeypatch):
        from gestaolegal.repositories.arquivo_repository import ArquivoRepository

        def explode(*args, **kwargs):
            raise RuntimeError("banco fora do ar")

        monkeypatch.setattr(ArquivoRepository, "create", explode)
        assert _criar(client, auth_headers).status_code == 500
        assert os.listdir(arquivos_dir) == []


@pytest.mark.parametrize("acao", ["excluir", "substituir"])
def test_arquivo_so_sai_do_disco_depois_do_commit(client, auth_headers, monkeypatch, acao):
    from gestaolegal.database.session import get_session
    from gestaolegal.services.arquivo_service import ArquivoService

    criado = get_success_data(_criar(client, auth_headers))
    url = f"/api/arquivo/{criado['id']}"
    transacao_aberta = []
    original = ArquivoService._remover_do_volume

    def espiar(ref, contexto):
        transacao_aberta.append(get_session().in_transaction())
        return original(ref, contexto)

    monkeypatch.setattr(ArquivoService, "_remover_do_volume", staticmethod(espiar))
    if acao == "excluir":
        r = client.delete(url, headers=auth_headers)
    else:
        r = client.put(
            url,
            data={"titulo": "Regimento", "arquivo": (BytesIO(b"%PDF-1.4 v2"), "v2.pdf")},
            headers=auth_headers,
            content_type="multipart/form-data",
        )
    assert r.status_code == 200
    assert transacao_aberta == [False]


from tests.api.test_anexo_office_api import LIMPOS, ATIVOS
from gestaolegal.services.anexo_service import CONTEUDO_ATIVO


@pytest.mark.parametrize(('ext', 'conteudo'), LIMPOS)
def test_formatos_limpos_na_criacao_e_substituicao(client, auth_headers, ext, conteudo):
    criado = get_success_data(_criar(client, auth_headers, nome='limpo' + ext, conteudo=conteudo))
    resposta = client.put(f"/api/arquivo/{criado['id']}", headers=auth_headers,
        data={'titulo': 'Substituído', 'arquivo': (BytesIO(conteudo), 'novo' + ext)})
    assert resposta.status_code == 200
    download = client.get(f"/api/arquivo/{criado['id']}/download", headers=auth_headers)
    assert download.status_code == 200
    assert download.data == conteudo


RECUSADOS = [('.exe', b'MZ executavel'), ('.zip', pacote(**{'texto.txt': b'texto'})),
             ('.pdf', b'MZ executavel'), ('.xls', b'MZ executavel'),
             ('.xlsx', pacote(**{'texto.txt': b'texto'})), ('.ods', pacote(**{'texto.txt': b'texto'}))]


@pytest.mark.parametrize(('ext', 'conteudo'), RECUSADOS + ATIVOS)
def test_recusa_na_criacao_e_substituicao_preserva_original(client, auth_headers, arquivos_dir, ext, conteudo):
    resposta = _criar(client, auth_headers, nome='recusado' + ext, conteudo=conteudo)
    assert resposta.status_code == 400
    if (ext, conteudo) in ATIVOS:
        assert resposta.json['error']['message'] == CONTEUDO_ATIVO
    assert os.listdir(arquivos_dir) == []
    criado = get_success_data(_criar(client, auth_headers, nome='original.txt', conteudo=b'original'))
    resposta = client.put(f"/api/arquivo/{criado['id']}", headers=auth_headers,
        data={'titulo': 'Não deve mudar', 'arquivo': (BytesIO(conteudo), 'recusado' + ext)})
    assert resposta.status_code == 400
    if (ext, conteudo) in ATIVOS:
        assert resposta.json['error']['message'] == CONTEUDO_ATIVO
    atual = get_success_data(client.get(f"/api/arquivo/{criado['id']}", headers=auth_headers))
    assert atual['titulo'] == criado['titulo']
    assert atual['caminho'] == criado['caminho']
    assert len(os.listdir(arquivos_dir)) == 1
    assert client.get(f"/api/arquivo/{criado['id']}/download", headers=auth_headers).data == b'original'
