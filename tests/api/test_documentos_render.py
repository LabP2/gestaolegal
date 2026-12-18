"""Render em processo filho: limites, política da linguagem dos modelos e DOCX inválido."""

import glob
import io
import os
import subprocess
import tempfile
import threading
import zipfile

import pytest
from docx import Document

from gestaolegal.exceptions import ValidationException
from gestaolegal.services.documentos import filho, render
from scripts.instalar_modelo import ModeloInvalido, validar
from tests.api.conftest import get_success_data
from tests.api.test_documentos_api import (  # noqa: F401
    PROCURACAO, _gerar, _valores, _campos, cenario, docx_modelo, instalar, pasta_modelos,
)


def _docx(corpo: list[str], cabecalho: str = "", rodape: str = "") -> bytes:
    documento = Document()
    for paragrafo in corpo:
        documento.add_paragraph(paragrafo)
    secao = documento.sections[0]
    if cabecalho:
        secao.header.paragraphs[0].text = cabecalho
    if rodape:
        secao.footer.paragraphs[0].text = rodape
    saida = io.BytesIO()
    documento.save(saida)
    return saida.getvalue()


def _xml(conteudo: bytes, parte: str) -> str:
    with zipfile.ZipFile(io.BytesIO(conteudo)) as pacote:
        nomes = [n for n in pacote.namelist() if n.startswith(f"word/{parte}")]
        return "".join(pacote.read(n).decode() for n in nomes)


def _filhos_e_pastas() -> tuple[str, list[str]]:
    vivos = subprocess.run(["pgrep", "-f", render.FILHO], capture_output=True, text=True).stdout.strip()
    return vivos, glob.glob(os.path.join(tempfile.gettempdir(), "gl-modelo-*"))


# DOCX inválido -------------------------------------------------------------------------------

@pytest.mark.parametrize("conteudo", [
    b"isto nao e um zip",
    b"PK\x03\x04 truncado",  # começa como zip e para no meio
    None,  # zip válido, mas OOXML incompleto
])
def test_docx_corrompido_vira_erro_de_validacao(conteudo):
    if conteudo is None:
        saida = io.BytesIO()
        with zipfile.ZipFile(saida, "w") as pacote:
            pacote.writestr("[Content_Types].xml", "<Types/>")
        conteudo = saida.getvalue()
    for chamada in (lambda: render.variaveis(conteudo), lambda: render.renderizar(conteudo, {})):
        with pytest.raises(ValidationException, match="não é um DOCX válido"):
            chamada()


def test_modelo_corrompido_no_volume_responde_400(client, auth_headers, cenario, instalar):
    instalar("procuracao", PROCURACAO)
    with open(os.path.join(pasta_modelos(client.application), "procuracao.docx"), "wb") as arquivo:
        arquivo.write(b"PK\x03\x04 corrompido")
    dono = f"caso:{cenario['caso']}"
    valores = _valores(_campos(client, auth_headers, dono))
    resposta = _gerar(client, auth_headers, dono, valores)
    assert resposta.status_code == 400
    assert resposta.get_json()["error"]["message"] == "O modelo não é um DOCX válido."


def test_modelo_grande_demais_nem_e_lido(monkeypatch):
    monkeypatch.setattr(render, "MODELO_MAX", 100)
    with pytest.raises(ValidationException, match="tamanho máximo"):
        render.variaveis(b"x" * 101)


# Limites do processo filho --------------------------------------------------------------------

def test_prazo_estourado_mata_o_filho_e_limpa(monkeypatch):
    monkeypatch.setattr(render, "PRAZO", 2)
    laco = "{% for i in range(100000) %}{% for j in range(100000) %}{% endfor %}{% endfor %}"
    with pytest.raises(ValidationException, match=r"limite de tempo ao ser preenchido \(2 s\)"):
        render.renderizar(_docx([laco]), {})
    assert _filhos_e_pastas() == ("", [])


def test_cpu_estourada_vira_limite_de_tempo(monkeypatch):
    monkeypatch.setattr(render, "CPU", 1)
    laco = "{% for i in range(100000) %}{% for j in range(100000) %}{% endfor %}{% endfor %}"
    with pytest.raises(ValidationException, match="limite de tempo"):
        render.renderizar(_docx([laco]), {})
    assert _filhos_e_pastas() == ("", [])


def test_memoria_estourada():
    with pytest.raises(ValidationException, match="limite de memória"):
        render.renderizar(_docx(["{{ 'x' * 10000000000 }}"]), {})
    assert _filhos_e_pastas() == ("", [])


def test_saida_grande_demais(monkeypatch):
    monkeypatch.setattr(render, "SAIDA_MAX", 20 * 1024)  # um DOCX vazio já passa disso
    with pytest.raises(ValidationException, match="tamanho máximo"):
        render.renderizar(_docx(["{{ a }}"]), {"a": "b"})
    assert _filhos_e_pastas() == ("", [])


def test_vagas_ocupadas_recusam_sem_esperar_para_sempre(monkeypatch):
    vagas = threading.BoundedSemaphore(1)
    vagas.acquire()
    monkeypatch.setattr(render, "_vagas", vagas)
    monkeypatch.setattr(render, "PRAZO", 0.1)
    with pytest.raises(ValidationException, match="Muitos documentos"):
        render.variaveis(_docx(["{{ a }}"]))


# Política da linguagem e escape ---------------------------------------------------------------

@pytest.mark.parametrize("trecho", [
    "{{ a|safe }}",
    "{% filter safe %}{{ a }}{% endfilter %}",
    "{% autoescape false %}{{ a }}{% endautoescape %}",
    "{{ a|tojson }}",
    "{{ {'x': a}|xmlattr }}",
    "{{ a|forceescape|safe }}",
    "{{ lipsum() }}",
    "{{ namespace(x=a) }}",
])
def test_politica_recusa_o_que_desliga_o_escape(trecho):
    modelo = _docx([trecho])
    with pytest.raises(ValidationException, match="sintaxe|não pôde ser preenchido"):
        render.variaveis(modelo)
        render.renderizar(modelo, {"a": "<w:p>"})


@pytest.mark.parametrize("trecho", ["{{ nome_assistido|safe }}", "{% autoescape false %}{{ nome_assistido }}{% endautoescape %}"])
def test_instalacao_recusa_modelo_que_desliga_o_escape(app, trecho):
    with app.app_context(), pytest.raises(ModeloInvalido):
        validar("procuracao", _docx([*PROCURACAO, trecho]), "procuracao.docx")


def test_escape_em_campos_listas_objetos_cabecalho_e_rodape():
    modelo = _docx(
        ["{{ a }}|{{ a|upper }}|{{ a.upper() }}",
         "{% for d in lista %}{{ d }};{% endfor %}",
         "{% for c in pessoas %}{{ c.nome }} {{ c.oab }};{% endfor %}"],
        cabecalho="Cab {{ a }}", rodape="Rod {{ pessoas[0].nome }}",
    )
    perigoso = "R&D <w:t>x</w:t> \"'"
    saida = render.renderizar(modelo, {"a": perigoso, "lista": [perigoso],
                                       "pessoas": [{"nome": perigoso, "oab": "MG <1>"}]})
    corpo, cabecalho, rodape = _xml(saida, "document"), _xml(saida, "header"), _xml(saida, "footer")
    for xml in (corpo, cabecalho, rodape):
        assert "R&amp;D &lt;w:t&gt;x&lt;/w:t&gt;" in xml
        assert "<w:t>x</w:t>" not in xml
    assert "R&amp;D &lt;W:T&gt;X&lt;/W:T&gt;" in corpo
    assert "MG &lt;1&gt;" in corpo
    texto = "\n".join(p.text for p in Document(io.BytesIO(saida)).paragraphs)
    assert texto.split("\n") == [f"{perigoso}|{perigoso.upper()}|{perigoso.upper()}", f"{perigoso};",
                                 f"{perigoso} MG <1>;"]


def test_xml_final_com_doctype_e_recusado():
    conteudo = _docx(["texto"])
    entrada, saida = zipfile.ZipFile(io.BytesIO(conteudo)), io.BytesIO()
    with zipfile.ZipFile(saida, "w") as pacote:
        for nome in entrada.namelist():
            dados = entrada.read(nome)
            if nome == "word/document.xml":
                dados = dados.replace(b"?>", b'?><!DOCTYPE x [<!ENTITY e "y">]>', 1)
            pacote.writestr(nome, dados)
    with pytest.raises(filho.Erro):
        filho._xml_confere(saida.getvalue())


def test_modelos_comuns_seguem_funcionando(client, auth_headers, cenario, instalar):
    """Métodos de string (`.upper()`) e filtros da lista continuam valendo, como nos DOCX do docsdaj."""
    instalar("procuracao", [*PROCURACAO, "{{ tipo_acao.upper() }}|{{ tipo_acao|title }}|{{ num_acao|default('-') }}"])
    dono = f"caso:{cenario['caso']}"
    valores = {**_valores(_campos(client, auth_headers, dono)), "tipo_acao": "ação & cia", "cidade_assinatura": "X"}
    resposta = _gerar(client, auth_headers, dono, valores)
    assert resposta.status_code == 201, resposta.get_json()
    arquivo = get_success_data(resposta)["arquivo"]
    baixado = client.get(f"/api/caso/{cenario['caso']}/arquivos/{arquivo['id']}/download", headers=auth_headers)
    assert "AÇÃO & CIA|Ação & Cia|" in "\n".join(p.text for p in Document(io.BytesIO(baixado.data)).paragraphs)


# Ciclo de vida do filho ------------------------------------------------------------------------

LACO = "{% for i in range(100000) %}{% for j in range(100000) %}{% endfor %}{% endfor %}"


def _espera(condicao, segundos: float = 10) -> bool:
    import time

    fim = time.monotonic() + segundos
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.1)
    return condicao()


def _filhos_de(pid: int) -> list[int]:
    saida = subprocess.run(["pgrep", "-P", str(pid), "-f", render.FILHO], capture_output=True, text=True).stdout
    return [int(p) for p in saida.split()]


def _vivo(pid: int) -> bool:
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().split(")")[-1].split()[0] != "Z"
    except FileNotFoundError:
        return False


def test_filho_morre_com_o_pai_e_a_pasta_sai_na_faxina(tmp_path):
    """Worker morto à força (OOM, kill -9): o filho vai junto e a pasta fica para a faxina."""
    import sys

    modelo = tmp_path / "laco.docx"
    modelo.write_bytes(_docx([LACO]))
    temporarios = tmp_path / "tmp"
    temporarios.mkdir()
    codigo = ("import sys; from gestaolegal.services.documentos import render; "
              "render.renderizar(open(sys.argv[1], 'rb').read(), {})")
    pai = subprocess.Popen([sys.executable, "-c", codigo, str(modelo)],
                           env={**os.environ, "TMPDIR": str(temporarios)}, cwd=os.getcwd())
    try:
        assert _espera(lambda: _filhos_de(pai.pid)), "o filho não subiu"
        filho_pid = _filhos_de(pai.pid)[0]
        pai.kill()
        pai.wait()
        assert _espera(lambda: not _vivo(filho_pid), 5), "o filho sobreviveu ao pai"
    finally:
        pai.kill()
    sobras = glob.glob(str(temporarios / f"{render.PREFIXO}*"))
    assert len(sobras) == 1  # o pai morreu sem limpar
    assert render.limpar_temporarios(idade=3600, raiz=str(temporarios)) == 0  # recente fica
    assert render.limpar_temporarios(idade=0, raiz=str(temporarios)) == 1
    assert glob.glob(str(temporarios / f"{render.PREFIXO}*")) == []


def test_filho_tem_prazo_proprio_sem_depender_do_pai(tmp_path):
    import base64
    import json
    import signal
    import sys

    entrada = json.dumps({"op": "renderizar", "modelo": base64.b64encode(_docx([LACO])).decode(),
                          "contexto": {}}).encode()
    fim = subprocess.run(
        [sys.executable, "-I", render.FILHO, str(tmp_path), "100", str(render.MEMORIA), str(render.SAIDA_MAX),
         "1", str(os.getpid())],
        input=entrada, capture_output=True, timeout=15,
    )
    assert fim.returncode == -signal.SIGALRM


def test_filho_recusa_subir_se_o_pai_ja_nao_e_o_informado(tmp_path):
    import sys

    fim = subprocess.run(
        [sys.executable, "-I", render.FILHO, str(tmp_path), "5", str(render.MEMORIA), str(render.SAIDA_MAX),
         "5", "1"],  # pid 1 não é o pai deste filho
        input=b"{}", capture_output=True, timeout=15,
    )
    assert fim.returncode == 1 and os.listdir(tmp_path) == []


# XML quebrado pelo template ----------------------------------------------------------------------

def test_xml_quebrado_pelo_template_e_recusado_e_nao_reparado():
    """Um `if` que abre num parágrafo e fecha dentro de uma tabela corta tags pela metade.

    O docxtpl reabriria o corpo com `recover=True` e descartaria o excesso em silêncio.
    """
    documento = Document()
    documento.add_paragraph("Antes {% if falso %}")
    documento.add_table(rows=1, cols=1).cell(0, 0).text = "Dentro {% endif %} depois"
    saida = io.BytesIO()
    documento.save(saida)
    with pytest.raises(ValidationException, match="XML inválido"):
        render.renderizar(saida.getvalue(), {"falso": False})


def test_dtd_no_modelo_e_recusado_na_cadeia_inteira():
    conteudo = _docx(["{{ a }}"])
    entrada, saida = zipfile.ZipFile(io.BytesIO(conteudo)), io.BytesIO()
    with zipfile.ZipFile(saida, "w") as pacote:
        for nome in entrada.namelist():
            dados = entrada.read(nome)
            if nome == "word/document.xml":
                dados = dados.replace(b"?>", b'?><!DOCTYPE x [<!ENTITY e "y">]>', 1)
            pacote.writestr(nome, dados)
    for chamada in (lambda: render.variaveis(saida.getvalue()), lambda: render.renderizar(saida.getvalue(), {"a": "b"})):
        with pytest.raises(ValidationException, match="não é um DOCX válido"):
            chamada()


def test_faxina_se_repete_e_pega_sobra_que_envelheceu(tmp_path, monkeypatch):
    """Sobra recente na primeira geração fica; envelhecida, sai numa geração posterior."""
    import time

    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(render, "_ultima_faxina", None)
    sobra = tmp_path / f"{render.PREFIXO}sobra"
    sobra.mkdir()
    em_uso = tmp_path / f"{render.PREFIXO}em-uso"
    em_uso.mkdir()
    modelo = _docx(["{{ a }}"])

    render.variaveis(modelo)  # primeira geração do processo: faxina roda, mas a sobra é recente
    assert sobra.exists() and em_uso.exists()

    velho = time.time() - 3600
    os.utime(sobra, (velho, velho))
    render.variaveis(modelo)  # dentro do intervalo: não varre de novo
    assert sobra.exists()

    monkeypatch.setattr(render, "_ultima_faxina", time.monotonic() - render.FAXINA_INTERVALO - 1)
    render.variaveis(modelo)  # passado o intervalo: a sobra envelhecida sai, a pasta recente fica
    assert not sobra.exists() and em_uso.exists()
