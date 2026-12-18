"""scripts/instalar_modelo.py: valida, confere o catálogo, passa no antivírus e copia."""

import os

import pytest

from gestaolegal.services.clamav_client import ScanResult
from scripts.instalar_modelo import ModeloInvalido, _tenant_id, instalar
from tests.api.conftest import TENANT_DAJ, TENANT_OUTRO, get_success_data
from tests.api.test_documentos_api import PROCURACAO, docx_modelo, pasta_modelos


@pytest.fixture
def arquivo(tmp_path):
    def _arquivo(paragrafos=PROCURACAO, nome="modelo.docx", conteudo=None):
        caminho = tmp_path / nome
        caminho.write_bytes(conteudo if conteudo is not None else docx_modelo(paragrafos))
        return str(caminho)
    return _arquivo


@pytest.fixture
def limpar(app):
    yield
    for tenant in (TENANT_DAJ, TENANT_OUTRO):
        pasta = pasta_modelos(app, tenant)
        for nome in os.listdir(pasta) if os.path.isdir(pasta) else []:
            os.remove(os.path.join(pasta, nome))


def test_instala_no_tenant_e_aparece_na_lista(app, client, auth_headers, arquivo, limpar):
    with app.app_context():
        sha = instalar(TENANT_DAJ, "procuracao", arquivo())
    destino = os.path.join(pasta_modelos(app), "procuracao.docx")
    assert os.path.isfile(destino) and len(sha) == 64
    assert not os.path.exists(os.path.join(pasta_modelos(app, TENANT_OUTRO), "procuracao.docx"))
    tipos = get_success_data(client.get("/api/documentos", headers=auth_headers))["documentos"]
    assert [t["tipo"] for t in tipos] == ["procuracao"]


def test_nova_versao_guarda_a_anterior(app, arquivo, limpar):
    with app.app_context():
        # O mesmo arquivo duas vezes: gerar de novo mudaria a data gravada no DOCX.
        original = arquivo()
        primeira = instalar(TENANT_DAJ, "procuracao", original)
        instalar(TENANT_DAJ, "procuracao", original)  # mesma versão: nada a guardar
        segunda = instalar(TENANT_DAJ, "procuracao", arquivo([*PROCURACAO, "Versão 2"], nome="v2.docx"))
    assert primeira != segunda
    assert set(os.listdir(pasta_modelos(app))) == {
        "procuracao.docx", f"procuracao.{primeira[:12]}.anterior.docx"}


def test_so_validar_nao_grava(app, arquivo, limpar):
    with app.app_context():
        instalar(TENANT_DAJ, "procuracao", arquivo(), so_validar=True)
    assert not os.path.exists(os.path.join(pasta_modelos(app), "procuracao.docx"))


@pytest.mark.parametrize(("argumentos", "trecho"), [
    ({"paragrafos": [*PROCURACAO, "{{ renda_familiar }}"]}, "renda_familiar"),
    ({"paragrafos": [*PROCURACAO, "{{ ''.__class__.__mro__ }}"]}, "não pôde ser preenchido"),
    ({"paragrafos": ["{% if %}"]}, "erro de sintaxe"),
    ({"conteudo": b"%PDF-1.4 nada", "nome": "falso.docx"}, "não corresponde"),
    ({"nome": "modelo.doc"}, ".docx"),
])
def test_recusa_modelo_invalido(app, arquivo, limpar, argumentos, trecho):
    with app.app_context(), pytest.raises(ModeloInvalido, match=trecho):
        instalar(TENANT_DAJ, "procuracao", arquivo(**argumentos))
    assert not os.path.exists(os.path.join(pasta_modelos(app), "procuracao.docx"))


def test_recusa_tipo_desconhecido(app, arquivo, limpar):
    with app.app_context(), pytest.raises(ModeloInvalido, match="Tipo desconhecido"):
        instalar(TENANT_DAJ, "inexistente", arquivo())


@pytest.mark.parametrize("resultado", ["detectado", "indisponivel"])
def test_antivirus_barra_a_instalacao(app, arquivo, limpar, antivirus_simulado, resultado):
    antivirus_simulado.scan.return_value = ScanResult(resultado)
    with app.app_context(), pytest.raises(ModeloInvalido, match="verificação de segurança"):
        instalar(TENANT_DAJ, "procuracao", arquivo())
    assert antivirus_simulado.scan.called
    assert not os.path.exists(os.path.join(pasta_modelos(app), "procuracao.docx"))


def test_tenant_pelo_slug(app):
    with app.app_context():
        assert _tenant_id("daj-ufmg") == TENANT_DAJ
        with pytest.raises(ModeloInvalido, match="não encontrado"):
            _tenant_id("nao-existe")
