"""Documentos gerados com docxtpl (procuração): catálogo, formulário e geração.

Os modelos são DOCX neutros montados aqui, sem texto de tenant.
"""

import io
import os
import zipfile

import pytest
from docx import Document
from sqlalchemy import text

from gestaolegal.database.session import get_session
from gestaolegal.utils.request_context import sem_tenant
from tests.api.conftest import (
    TENANT_DAJ,
    TEST_ESTAGIARIO_EMAIL,
    TEST_ESTAGIARIO_PASSWORD,
    TEST_PROF_EMAIL,
    TEST_PROF_PASSWORD,
    clean_tables,
    cpf_novo,
    criar_usuario,
    get_success_data,
    headers_para,
)
from tests.api.test_processos_avulsos import parte, processo_sem_caso
from tests.api.test_tenant_isolamento import headers_outro  # noqa: F401

PROCURACAO = [
    "Outorgante: {{ nome_assistido }}, CPF {{ num_cpf }}, {{ sigla_identidade }} {{ num_rg }}/{{ sigla_estado_identidade }}.",
    "Outorgados: {{ nome_orientador }} (OAB/{{ uf_oab_orientador }} {{ num_oab_orientador }}) e "
    "{{ nome_estagiario }} (OAB/{{ uf_oab_estagiario }} {{ num_oab_estagiario }}-E).",
    "{%p if num_acao %}",
    "Na {{ tipo_acao.upper() }} de nº {{ num_acao }}.",
    "{%p else %}",
    "Na {{ tipo_acao }}.",
    "{%p endif %}",
    "{{ cidade_assinatura }}, {{ data_assinatura }}.",
]


def docx_modelo(paragrafos: list[str]) -> bytes:
    documento = Document()
    for paragrafo in paragrafos:
        documento.add_paragraph(paragrafo)
    saida = io.BytesIO()
    documento.save(saida)
    return saida.getvalue()


def texto_docx(conteudo: bytes) -> str:
    return "\n".join(p.text for p in Document(io.BytesIO(conteudo)).paragraphs)


def pasta_modelos(app, tenant: int = TENANT_DAJ) -> str:
    return os.path.join(app.config["PRIVATE_FILES_ROOT"], str(tenant), "modelos")


@pytest.fixture
def instalar(app):
    """Instala modelos no volume de teste e remove ao final."""
    criados = []

    def _instalar(tipo: str, paragrafos: list[str], tenant: int = TENANT_DAJ) -> None:
        os.makedirs(pasta_modelos(app, tenant), exist_ok=True)
        caminho = os.path.join(pasta_modelos(app, tenant), f"{tipo}.docx")
        with open(caminho, "wb") as arquivo:
            arquivo.write(docx_modelo(paragrafos))
        criados.append(caminho)

    yield _instalar
    for caminho in criados:
        if os.path.exists(caminho):
            os.remove(caminho)


def _sql(sql: str, **params) -> None:
    with get_session() as session, sem_tenant("teste: preparar documentos"):
        session.execute(text(sql), params)
        session.commit()


@pytest.fixture
def cenario(client, app, auth_headers, sample_atendido_data, sample_assistido_data, sample_caso_data):
    """Caso com um assistido, orientador com OAB no DJEN e estagiário com OAB em texto.

    Usa as contas de teste já existentes (o total de usuários pesa em
    test_user_api) e desfaz a OAB no fim. Os nomes começam com Z: a varredura
    do modo "todas" procura os atendidos marcados na primeira página da
    lista, que é ordenada por nome.
    """
    clean_tables("historicos")
    with app.app_context():
        orientador = criar_usuario(TEST_PROF_EMAIL, TEST_PROF_PASSWORD, "prof", "Professor Teste")
        estagiario = criar_usuario(TEST_ESTAGIARIO_EMAIL, TEST_ESTAGIARIO_PASSWORD, "estag_direito",
                                   "Estagiário Teste")
    _sql("UPDATE usuarios SET oab = '123456/MG' WHERE id = :id", id=estagiario)
    _sql(
        "INSERT INTO djen_oabs (tenant_id, unidade_id, numero_oab, uf_oab, id_usuario, ativo, criado_em) "
        "VALUES (1, 1, '98765', 'SP', :id, 1, CURRENT_TIMESTAMP)",
        id=orientador,
    )
    atendido = get_success_data(client.post("/api/atendido/", json={
        **sample_atendido_data, "nome": "Zuleica & <Cia>"}, headers=auth_headers))
    client.post(f"/api/atendido/{atendido['id']}/tornar-assistido", json=sample_assistido_data,
                headers=auth_headers)
    caso = get_success_data(client.post("/api/caso/", json={
        **sample_caso_data, "ids_clientes": [atendido["id"]],
        "id_orientador": orientador, "id_estagiario": estagiario}, headers=auth_headers))
    yield {"caso": caso["id"], "atendido": atendido, "orientador": orientador, "estagiario": estagiario}
    _sql("UPDATE usuarios SET oab = NULL WHERE id = :id", id=estagiario)
    _sql("DELETE FROM djen_oabs WHERE id_usuario = :id AND numero_oab = '98765'", id=orientador)


def _rota(dono: str) -> str:
    tipo, _, id = dono.partition(":")
    return f"/api/{'processos' if tipo == 'processo' else tipo}/{id}/documentos"


def _campos(client, headers, dono, tipo="procuracao", **extra):
    return client.get(f"{_rota(dono)}/campos", headers=headers, query_string={"tipo": tipo, **extra})


def _valores(resposta) -> dict:
    return {c["nome"]: c["valor"] for c in get_success_data(resposta)["campos"]}


def _gerar(client, headers, dono, valores):
    return client.post(f"{_rota(dono)}/gerar", headers=headers,
                       json={"tipo": "procuracao", "valores": valores})


def test_lista_so_tipos_com_modelo_no_tenant(client, auth_headers, instalar):
    assert get_success_data(client.get("/api/documentos", headers=auth_headers))["documentos"] == []
    instalar("procuracao", PROCURACAO, tenant=2)  # modelo de outro tenant não aparece
    assert get_success_data(client.get("/api/documentos", headers=auth_headers))["documentos"] == []
    instalar("procuracao", PROCURACAO)
    tipos = get_success_data(client.get("/api/documentos", headers=auth_headers))["documentos"]
    assert [t["tipo"] for t in tipos] == ["procuracao"]
    assert tipos[0]["donos"] == ["caso", "processo"]


def test_sem_modelo_instalado_responde_404(client, auth_headers, cenario):
    assert _campos(client, auth_headers, f"caso:{cenario['caso']}").status_code == 404
    assert _gerar(client, auth_headers, f"caso:{cenario['caso']}", {}).status_code == 404


def test_campos_pre_preenchidos_do_caso(client, auth_headers, cenario, instalar):
    instalar("procuracao", PROCURACAO)
    resposta = _campos(client, auth_headers, f"caso:{cenario['caso']}")
    assert resposta.status_code == 200
    dados = get_success_data(resposta)
    assert dados["atendido_id"] == cenario["atendido"]["id"]
    assert dados["processos"] == [] and dados["processo_id"] is None
    valores = _valores(resposta)
    assert valores["nome_assistido"] == "Zuleica & <Cia>"
    assert valores["num_cpf"] == cenario["atendido"]["cpf"]
    assert valores["num_rg"] == "12.345.678"
    assert valores["sigla_identidade"] == "RG"
    assert valores["sigla_estado_identidade"] == "MG"  # do endereço
    assert (valores["nome_orientador"], valores["uf_oab_orientador"], valores["num_oab_orientador"]) == (
        "Professor Teste", "SP", "98.765")  # djen_oabs vence usuarios.oab
    assert (valores["uf_oab_estagiario"], valores["num_oab_estagiario"]) == ("MG", "123.456")
    assert valores["num_acao"] == "" and valores["tipo_acao"] == ""
    grupos = {c["nome"]: (c["grupo"], c["origem"]) for c in dados["campos"]}
    assert grupos["nome_assistido"] == ("cadastro", "do cadastro do atendido")
    assert grupos["tipo_acao"] == ("preencher", "")


def test_campos_com_processo_do_caso(client, auth_headers, cenario, instalar):
    instalar("procuracao", PROCURACAO)
    processo = get_success_data(client.post(
        f"/api/caso/{cenario['caso']}/processos", headers=auth_headers,
        json={"especie": "Ação", "numero": "00012345620268130024", "identificacao": "Ação de alimentos",
              "status": True}))
    valores = _valores(_campos(client, auth_headers, f"caso:{cenario['caso']}"))
    assert valores["num_acao"] == "0001234-56.2026.8.13.0024"
    assert valores["tipo_acao"] == "Ação de alimentos"
    sem = _valores(_campos(client, auth_headers, f"caso:{cenario['caso']}", processo=0))
    assert sem["num_acao"] == ""
    assert _campos(client, auth_headers, f"caso:{cenario['caso']}", processo=processo["id"] + 999).status_code == 400
    # A partir do próprio processo: o outorgante vem do caso.
    pelo_processo = _valores(_campos(client, auth_headers, f"processo:{processo['id']}"))
    assert pelo_processo["nome_assistido"] == "Zuleica & <Cia>"
    assert pelo_processo["num_acao"] == "0001234-56.2026.8.13.0024"


def test_escopo_unidade_papel_e_dono(client, app, auth_headers, auth_headers_nl, cenario, instalar):
    instalar("procuracao", PROCURACAO)
    dono = f"caso:{cenario['caso']}"
    assert _campos(client, auth_headers_nl, dono).status_code == 404
    assert _gerar(client, auth_headers_nl, dono, {}).status_code == 404
    assert _campos(client, auth_headers, "caso:99999999").status_code == 404
    assert _campos(client, auth_headers, f"atendido:{cenario['atendido']['id']}").status_code == 404
    assert _campos(client, auth_headers, dono, tipo="inexistente").status_code == 404
    with app.app_context():  # mesma conta de test_caso_arquivos_navegador_api
        criar_usuario("colab_proj@navegador.gl.com", "senha-navegador-123", "colab_proj", "Navegador colab_proj")
    colab_proj = headers_para(client, "colab_proj@navegador.gl.com", "senha-navegador-123")
    assert _campos(client, colab_proj, dono).status_code == 403
    assert _gerar(client, colab_proj, dono, {}).status_code == 403
    assert _campos(client, auth_headers, f"caso:{cenario['caso']}", atendido=999999).status_code == 400


def test_gerar_anexa_ao_caso_com_historico_e_escape(client, auth_headers, cenario, instalar):
    instalar("procuracao", PROCURACAO)
    dono = f"caso:{cenario['caso']}"
    valores = {**_valores(_campos(client, auth_headers, dono)),
               "tipo_acao": "ação de alimentos <urgente> & cia", "num_acao": "00012345620268130024",
               "cidade_assinatura": "Cidade Exemplo", "data_assinatura": "2026-12-18",
               "campo_estranho": "{{ 7*7 }}"}
    resposta = _gerar(client, auth_headers, dono, valores)
    assert resposta.status_code == 201, resposta.get_json()
    dados = get_success_data(resposta)
    arquivo = dados["arquivo"]
    assert arquivo["id_caso"] == cenario["caso"] and arquivo["nome"].startswith("Procuração ")
    assert arquivo["nome"].endswith(".docx")

    baixado = client.get(f"/api/caso/{cenario['caso']}/arquivos/{arquivo['id']}/download", headers=auth_headers)
    assert baixado.status_code == 200
    conteudo = texto_docx(baixado.data)
    assert "Outorgante: Zuleica & <Cia>, CPF" in conteudo
    assert "Na AÇÃO DE ALIMENTOS <URGENTE> & CIA de nº 0001234-56.2026.8.13.0024." in conteudo
    assert "Cidade Exemplo, 18 de dezembro de 2026." in conteudo
    assert "OAB/SP 98.765" in conteudo
    xml = zipfile.ZipFile(io.BytesIO(baixado.data)).read("word/document.xml").decode()
    assert "Zuleica &amp; &lt;Cia&gt;" in xml
    assert dados["modelo_sha256"] in Document(io.BytesIO(baixado.data)).core_properties.comments

    historico = get_success_data(client.get(f"/api/caso/{cenario['caso']}/historico?per_page=50",
                                            headers=auth_headers))["items"]
    acoes = {h["acao"]: h["descricao"] for h in historico}
    assert "arquivo_envio" in acoes
    assert acoes["documento_gerado"] == f"Documento gerado: Procuração (modelo {dados['modelo_sha256'][:12]})"


def test_gerar_sem_numero_usa_o_outro_ramo(client, auth_headers, cenario, instalar):
    instalar("procuracao", PROCURACAO)
    dono = f"caso:{cenario['caso']}"
    valores = {**_valores(_campos(client, auth_headers, dono)), "tipo_acao": "ação de despejo",
               "cidade_assinatura": "Cidade Exemplo"}
    arquivo = get_success_data(_gerar(client, auth_headers, dono, valores))["arquivo"]
    baixado = client.get(f"/api/caso/{cenario['caso']}/arquivos/{arquivo['id']}/download", headers=auth_headers)
    conteudo = texto_docx(baixado.data)
    assert "Na ação de despejo." in conteudo and "de nº" not in conteudo


@pytest.mark.parametrize(("campo", "valor", "trecho"), [
    ("nome_assistido", "", "obrigatório"),
    ("num_cpf", "111.111.111-12", "CPF inválido"),
    ("sigla_estado_identidade", "XX", "UF inválida"),
    ("data_assinatura", "2026-13-40", "data inválida"),
    ("tipo_acao", "x" * 201, "no máximo 200"),
    ("nome_orientador", ["lista"], "valor inválido"),
])
def test_validacao_no_servidor(client, auth_headers, cenario, instalar, campo, valor, trecho):
    instalar("procuracao", PROCURACAO)
    dono = f"caso:{cenario['caso']}"
    valores = {**_valores(_campos(client, auth_headers, dono)), "tipo_acao": "ação", "cidade_assinatura": "X",
               campo: valor}
    resposta = _gerar(client, auth_headers, dono, valores)
    assert resposta.status_code == 400
    assert trecho in resposta.get_json()["error"]["message"]


def test_modelo_com_variavel_fora_do_catalogo(client, auth_headers, cenario, instalar):
    instalar("procuracao", [*PROCURACAO, "{{ renda_familiar }} {{ atendido.cpf }}"])
    dono = f"caso:{cenario['caso']}"
    valores = {**_valores(_campos(client, auth_headers, dono)), "tipo_acao": "ação", "cidade_assinatura": "X"}
    resposta = _gerar(client, auth_headers, dono, valores)
    assert resposta.status_code == 400
    assert "atendido, renda_familiar" in resposta.get_json()["error"]["message"]


@pytest.mark.parametrize("malicioso", [
    "{{ ''.__class__.__mro__[1].__subclasses__() }}",
    "{{ cidade_assinatura.__class__.__init__.__globals__ }}",
    "{% for i in range(10**9) %}x{% endfor %}",
])
def test_modelo_malicioso_barrado_pelo_sandbox(client, auth_headers, cenario, instalar, malicioso):
    instalar("procuracao", [*PROCURACAO, malicioso])
    dono = f"caso:{cenario['caso']}"
    valores = {**_valores(_campos(client, auth_headers, dono)), "tipo_acao": "ação", "cidade_assinatura": "X"}
    antes = len(get_success_data(client.get(f"/api/caso/{cenario['caso']}/arquivos", headers=auth_headers))["arquivos"])
    resposta = _gerar(client, auth_headers, dono, valores)
    assert resposta.status_code == 400
    assert "não pôde ser preenchido" in resposta.get_json()["error"]["message"]
    depois = get_success_data(client.get(f"/api/caso/{cenario['caso']}/arquivos", headers=auth_headers))["arquivos"]
    assert len(depois) == antes


def test_gerar_em_processo_sem_caso_nao_escreve_historico(client, auth_headers, cenario, instalar):
    instalar("procuracao", PROCURACAO)
    representado = parte(client, auth_headers, "Zeca Avulso")
    processo = processo_sem_caso(client, auth_headers, [representado["id"]])
    dono = f"processo:{processo['id']}"
    campos = get_success_data(_campos(client, auth_headers, dono))
    assert campos["atendidos"] == [{"id": representado["id"], "nome": "Zeca Avulso"}]
    valores = _valores(_campos(client, auth_headers, dono))
    assert valores["nome_assistido"] == "Zeca Avulso" and valores["num_rg"] == ""
    valores = {**valores, "num_cpf": cpf_novo(), "sigla_estado_identidade": "MG", "num_rg": "MG-1",
               "nome_orientador": "Orientadora", "uf_oab_orientador": "MG", "num_oab_orientador": "1",
               "tipo_acao": "ação", "cidade_assinatura": "X"}
    resposta = _gerar(client, auth_headers, dono, valores)
    assert resposta.status_code == 201, resposta.get_json()
    assert get_success_data(resposta)["arquivo"]["id_processo"] == processo["id"]


def test_outro_npj_com_modelo_nao_ve_o_caso(client, cenario, instalar, headers_outro):
    instalar("procuracao", PROCURACAO)
    instalar("procuracao", PROCURACAO, tenant=2)
    dono = f"caso:{cenario['caso']}"
    assert _campos(client, headers_outro, dono).status_code == 404
    assert _gerar(client, headers_outro, dono, {}).status_code == 404
    assert _campos(client, headers_outro, f"atendido:{cenario['atendido']['id']}").status_code == 404
