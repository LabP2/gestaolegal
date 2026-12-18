"""Documentos gerados com docxtpl (procuração): catálogo, formulário e geração.

Os modelos são DOCX neutros montados aqui, sem texto de tenant.
"""

import io
import json
import os
import zipfile

import pytest
from docx import Document
from sqlalchemy import text

from gestaolegal.database.session import get_session
from gestaolegal.exceptions import ValidationException
from gestaolegal.services.documentos.catalogo import CATALOGO, variaveis_do_tipo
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
    return _valores_de(get_success_data(resposta))


def _valores_de(dados: dict) -> dict:
    return {c["nome"]: c["valor"] for c in dados["campos"]}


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
    # Sem caso não há histórico, mas a geração fica na auditoria do processo.
    assert [r["depois"]["tipo"] for r in _auditoria_de_documentos("processo", processo["id"])] == ["procuracao"]


def test_outro_npj_com_modelo_nao_ve_o_caso(client, cenario, instalar, headers_outro):
    instalar("procuracao", PROCURACAO)
    instalar("procuracao", PROCURACAO, tenant=2)
    dono = f"caso:{cenario['caso']}"
    assert _campos(client, headers_outro, dono).status_code == 404
    assert _gerar(client, headers_outro, dono, {}).status_code == 404
    assert _campos(client, headers_outro, f"atendido:{cenario['atendido']['id']}").status_code == 404


# --- Todos os tipos do catálogo ---------------------------------------------------

def _valor_valido(campo: dict):
    return {
        "cpf": cpf_novo(), "uf": "MG", "data": "2026-12-18", "hora": "09:30",
        "lista": ["Documento A", "Documento B"],
        "colaboradores": [{"nome": "Pessoa & Filhos", "uf_oab": "MG", "num_oab": "123"}],
    }.get(campo["tipo"], "Texto & <livre>")


@pytest.mark.parametrize("tipo", sorted(CATALOGO))
def test_cada_tipo_gera_com_modelo_que_usa_todas_as_variaveis(client, auth_headers, cenario, instalar, tipo):
    """O modelo neutro pede todas as variáveis do tipo: catálogo e render batem."""
    tipo_doc = CATALOGO[tipo]
    instalar(tipo, [f"{{{{ {v} }}}}" for v in sorted(variaveis_do_tipo(tipo_doc)) if v != "colaboradores"]
             + (["{% for c in colaboradores %}{{ c.nome }} {{ c.uf_oab }} {{ c.num_oab }}{% endfor %}"]
                if "colaboradores" in variaveis_do_tipo(tipo_doc) else []))
    for dono_tipo in tipo_doc.donos:
        if dono_tipo == "processo":
            processo = get_success_data(client.post(f"/api/caso/{cenario['caso']}/processos", headers=auth_headers,
                                                    json={"especie": "Ação", "status": True}))
            dono = f"processo:{processo['id']}"
        else:
            dono = f"{dono_tipo}:{cenario['caso'] if dono_tipo == 'caso' else cenario['atendido']['id']}"
        resposta = client.get(f"{_rota(dono)}/campos", headers=auth_headers, query_string={"tipo": tipo})
        assert resposta.status_code == 200, resposta.get_json()
        campos = get_success_data(resposta)["campos"]
        # CPF sempre novo: o das contas de teste não é válido.
        valores = {c["nome"]: c["valor"] if c["valor"] not in ("", []) and c["tipo"] != "cpf" else _valor_valido(c)
                   for c in campos}
        gerado = client.post(f"{_rota(dono)}/gerar", headers=auth_headers, json={"tipo": tipo, "valores": valores})
        assert gerado.status_code == 201, (dono, gerado.get_json())
        arquivo = get_success_data(gerado)["arquivo"]
        assert arquivo["nome"].startswith(tipo_doc.titulo)
        baixado = client.get(f"{_rota(dono).removesuffix('/documentos')}/arquivos/{arquivo['id']}/download",
                             headers=auth_headers)
        assert "Texto & <livre>" in texto_docx(baixado.data)  # o local da assinatura, ao menos
    # Um tipo não sai de dono que não está no catálogo dele.
    fora = {"caso", "processo", "atendido"} - set(tipo_doc.donos)
    for dono_tipo in fora:
        alvo = f"{dono_tipo}:{cenario['caso'] if dono_tipo == 'caso' else cenario['atendido']['id']}"
        if dono_tipo != "processo":
            assert client.get(f"{_rota(alvo)}/campos", headers=auth_headers,
                              query_string={"tipo": tipo}).status_code == 404


def test_comparecimento_traz_horarios_da_fila_e_quem_assina(client, auth_headers, cenario, instalar):
    instalar("declaracao_comparecimento", ["{{ hora_inicial }} às {{ hora_final }} do dia {{ data_comparecimento }}"])
    _sql(
        "INSERT INTO fila_atendimentos (tenant_id, unidade_id, psicologia, prioridade, data_criacao, senha, status, "
        "id_atendido, data_saida) VALUES (1, 1, 0, 0, '2026-12-10 12:05:00', 'Z001', 1, :id, '2026-12-10 13:40:00')",
        id=cenario["atendido"]["id"],
    )
    resposta = client.get(f"/api/atendido/{cenario['atendido']['id']}/documentos/campos", headers=auth_headers,
                          query_string={"tipo": "declaracao_comparecimento"})
    valores = _valores(resposta)
    # A fila grava em UTC; a declaração usa o horário de Brasília.
    assert (valores["hora_inicial"], valores["hora_final"], valores["data_comparecimento"]) == (
        "09:05", "10:40", "2026-12-10")
    eu = get_success_data(client.get("/api/user/me", headers=auth_headers))
    assert valores["nome_colaborador"] == eu["nome"]
    valores = {**valores, "cidade": "Cidade Exemplo", "hora_final": "25:00"}
    erro = client.post(f"/api/atendido/{cenario['atendido']['id']}/documentos/gerar", headers=auth_headers,
                       json={"tipo": "declaracao_comparecimento", "valores": valores})
    assert erro.status_code == 400 and "hora inválida" in erro.get_json()["error"]["message"]


def test_veracidade_pelo_atendido_sugere_o_unico_caso(client, auth_headers, cenario, instalar):
    instalar("declaracao_veracidade", ["{{ num_caso }}"])
    valores = _valores(client.get(f"/api/atendido/{cenario['atendido']['id']}/documentos/campos",
                                  headers=auth_headers, query_string={"tipo": "declaracao_veracidade"}))
    assert valores["num_caso"] == str(cenario["caso"])
    assert valores["sigla_estado_identidade"] == "MG"


def test_recibo_expande_a_lista_de_documentos(client, auth_headers, cenario, instalar):
    instalar("recibo_documentos", [
        "{{ doc_1 }}", "{%p if decisao %}", "{{ doc_2 }}", "{%p if decisao2 %}", "{{ doc_3 }}", "{%p endif %}",
        "{%p endif %}", "Fim {{ num_caso }}"])
    dono = f"caso:{cenario['caso']}"
    resposta = client.get(f"{_rota(dono)}/campos", headers=auth_headers, query_string={"tipo": "recibo_documentos"})
    valores = _valores(resposta)
    assert valores["documentos"] == [] and valores["nome_entregador"] == "Zuleica & <Cia>"
    valores = {**valores, "num_cpf_recebedor": cpf_novo(), "num_rg_recebedor": "1", "cidade": "X",
               "documentos": ["RG & CPF", "  ", "Comprovante <luz>"]}
    gerado = client.post(f"{_rota(dono)}/gerar", headers=auth_headers,
                         json={"tipo": "recibo_documentos", "valores": valores})
    assert gerado.status_code == 201, gerado.get_json()
    arquivo = get_success_data(gerado)["arquivo"]
    texto = texto_docx(client.get(f"/api/caso/{cenario['caso']}/arquivos/{arquivo['id']}/download",
                                  headers=auth_headers).data)
    assert texto.split("\n") == ["RG & CPF", "Comprovante <luz>", f"Fim {cenario['caso']}"]
    valores["documentos"] = [f"Doc {i}" for i in range(11)]
    excesso = client.post(f"{_rota(dono)}/gerar", headers=auth_headers,
                          json={"tipo": "recibo_documentos", "valores": valores})
    assert excesso.status_code == 400 and "até 10 itens" in excesso.get_json()["error"]["message"]


def test_substabelecimento_oferece_pessoas_com_oab_e_aceita_colaboradores(client, auth_headers, cenario, instalar):
    instalar("substabelecimento", [
        "{{ nome_patrono_atual }} OAB {{ patrono_estadooab.upper() }}{{ patrono_numoab }}",
        "{% for colaborador in colaboradores %}{{ colaborador.nome.upper() }} ({{ colaborador.uf_oab }} "
        "{{ colaborador.num_oab }}); {% endfor %}",
        "{{ num_autos }} {{ tipo_acao }} {{ nome_assistido }} {{ num_cpf }} {{ cidade_assinatura }}",
    ])
    dono = f"caso:{cenario['caso']}"
    dados = get_success_data(client.get(f"{_rota(dono)}/campos", headers=auth_headers,
                                        query_string={"tipo": "substabelecimento"}))
    colaboradores = next(c for c in dados["campos"] if c["nome"] == "colaboradores")
    assert {"nome": "Professor Teste", "uf_oab": "SP", "num_oab": "98.765"} in colaboradores["opcoes"]
    valores = {**_valores_de(dados), "tipo_acao": "ação", "cidade_assinatura": "X", "num_autos": "123",
               "colaboradores": [{"nome": "Ana & Bia", "uf_oab": "mg", "num_oab": "1.234"},
                                 {"nome": "", "uf_oab": "", "num_oab": ""}]}
    gerado = client.post(f"{_rota(dono)}/gerar", headers=auth_headers,
                         json={"tipo": "substabelecimento", "valores": valores})
    assert gerado.status_code == 201, gerado.get_json()
    arquivo = get_success_data(gerado)["arquivo"]
    texto = texto_docx(client.get(f"/api/caso/{cenario['caso']}/arquivos/{arquivo['id']}/download",
                                  headers=auth_headers).data)
    assert "Professor Teste OAB SP98.765" in texto and "ANA & BIA (MG 1.234); " in texto
    # Número digitado só com dígitos sai com a mesma máscara do cadastro; `oab` junta "UF número".
    valores["colaboradores"] = [{"nome": "Caio", "uf_oab": "sp", "num_oab": "345678"},
                                {"nome": "Dora", "uf_oab": "", "num_oab": "12345-E"}]
    valores["patrono_numoab"] = "98765"
    instalar("substabelecimento", [
        "{{ patrono_numoab }}", "{% for colaborador in colaboradores %}{{ colaborador.oab }}|{% endfor %}"])
    gerado = client.post(f"{_rota(dono)}/gerar", headers=auth_headers,
                         json={"tipo": "substabelecimento", "valores": valores})
    assert gerado.status_code == 201, gerado.get_json()
    arquivo = get_success_data(gerado)["arquivo"]
    texto = texto_docx(client.get(f"/api/caso/{cenario['caso']}/arquivos/{arquivo['id']}/download",
                                  headers=auth_headers).data)
    assert texto.split("\n") == ["98.765", "SP 345.678|12345-E|"]
    valores["colaboradores"] = [{"nome": "X", "uf_oab": "ZZ", "num_oab": "1"}]
    erro = client.post(f"{_rota(dono)}/gerar", headers=auth_headers, json={"tipo": "substabelecimento", "valores": valores})
    assert erro.status_code == 400 and "UF da OAB inválida" in erro.get_json()["error"]["message"]
    valores["colaboradores"] = []
    erro = client.post(f"{_rota(dono)}/gerar", headers=auth_headers, json={"tipo": "substabelecimento", "valores": valores})
    assert erro.status_code == 400 and "obrigatório" in erro.get_json()["error"]["message"]


def test_desarquivamento_marca_decisao_pelo_numero_do_processo(client, auth_headers, cenario, instalar):
    instalar("requerimento_desarquivamento", [
        "{%p if complemento %}", "Com complemento {{ complemento }}", "{%p else %}", "Sem complemento", "{%p endif %}",
        "{%p if decisao %}", "Ação {{ num_acao }}", "{%p endif %}", "Arquivado em {{ data_arquivamento }}"])
    dono = f"caso:{cenario['caso']}"
    valores = {**_valores(client.get(f"{_rota(dono)}/campos", headers=auth_headers,
                                     query_string={"tipo": "requerimento_desarquivamento"})),
               "razoes_desarquivamento": "Novos fatos", "data_arquivamento": "2025-03-01",
               "motivos_arquivamento": "Sem contato", "cidade_assinatura": "X", "complemento": ""}
    assert valores["logradouro"] == "Rua Teste" and valores["sigla_estado"] == "MG"
    gerado = client.post(f"{_rota(dono)}/gerar", headers=auth_headers,
                         json={"tipo": "requerimento_desarquivamento", "valores": valores})
    assert gerado.status_code == 201, gerado.get_json()
    arquivo = get_success_data(gerado)["arquivo"]
    texto = texto_docx(client.get(f"/api/caso/{cenario['caso']}/arquivos/{arquivo['id']}/download",
                                  headers=auth_headers).data)
    assert texto.split("\n") == ["Sem complemento", "Arquivado em 1 de março de 2025"]


def test_local_da_assinatura_vem_da_cidade_da_unidade(client, auth_headers, cenario, instalar):
    instalar("procuracao", PROCURACAO)
    dono = f"caso:{cenario['caso']}"
    assert _valores(_campos(client, auth_headers, dono))["cidade_assinatura"] == ""
    _sql("UPDATE unidades SET cidade = 'Cidade da Unidade' WHERE id = 1")
    try:
        valores = _valores(_campos(client, auth_headers, dono))
        assert valores["cidade_assinatura"] == "Cidade da Unidade"
    finally:
        _sql("UPDATE unidades SET cidade = NULL WHERE id = 1")


def _auditoria_de_documentos(entidade: str, id_entidade: int) -> list[dict]:
    with get_session() as session, sem_tenant("teste: ler auditoria"):
        linhas = session.execute(text(
            "SELECT id_usuario, unidade_id, id_parte, acao, depois FROM auditoria_cadastro "
            "WHERE entidade = :e AND id_entidade = :i AND origem = 'documento' ORDER BY id"),
            {"e": entidade, "i": id_entidade}).mappings().all()
    return [{**l, "depois": json.loads(l["depois"]) if isinstance(l["depois"], str) else l["depois"]}
            for l in linhas]


def test_gerar_pela_ficha_do_atendido_registra_no_caso_e_na_auditoria(client, auth_headers, cenario, instalar):
    instalar("declaracao_veracidade", ["{{ nome_assistido }}"])
    atendido = cenario["atendido"]["id"]
    rota = f"/api/atendido/{atendido}/documentos"
    valores = _valores(client.get(f"{rota}/campos", headers=auth_headers,
                                  query_string={"tipo": "declaracao_veracidade"}))
    valores = {**valores, "cidade_assinatura": "X", "tipo_acao": "ação", "num_cpf": valores["num_cpf"] or cpf_novo(),
               "num_rg": valores["num_rg"] or "1", "sigla_identidade": valores["sigla_identidade"] or "SSP",
               "sigla_estado_identidade": "MG"}
    gerado = client.post(f"{rota}/gerar", headers=auth_headers,
                         json={"tipo": "declaracao_veracidade", "valores": valores})
    assert gerado.status_code == 201, gerado.get_json()
    dados = get_success_data(gerado)
    sha = dados["modelo_sha256"]

    historico = get_success_data(client.get(f"/api/caso/{cenario['caso']}/historico?per_page=50",
                                            headers=auth_headers))["items"]
    descricoes = [h["descricao"] for h in historico if h["acao"] == "documento_gerado"]
    assert descricoes == [
        f"Documento gerado pela ficha do atendido #{atendido}: Declaração de veracidade e responsabilidade (modelo {sha[:12]})"]

    auditoria = _auditoria_de_documentos("atendido", atendido)
    assert len(auditoria) == 1
    registro = auditoria[0]
    assert registro["acao"] == "documento_gerado" and registro["id_parte"] is None
    assert registro["unidade_id"] == 1 and registro["id_usuario"]
    assert registro["depois"] == {"tipo": "declaracao_veracidade", "arquivo_id": dados["arquivo"]["id"],
                                  "modelo_sha256": sha}



def test_atendido_de_outra_unidade_ligado_ao_caso_nao_entra(
    client, auth_headers, auth_headers_nl, cenario, instalar, sample_atendido_data
):
    """Dono visível, mas um dos atendidos do caso tem a ficha em outra unidade."""
    instalar("procuracao", PROCURACAO)
    de_fora = get_success_data(client.post("/api/atendido/", json={
        **sample_atendido_data, "nome": "Zé de Outra Unidade"}, headers=auth_headers_nl))
    _sql("INSERT INTO casos_atendidos (id_caso, id_atendido, tenant_id) VALUES (:c, :a, 1)",
         c=cenario["caso"], a=de_fora["id"])
    processo = get_success_data(client.post(
        f"/api/caso/{cenario['caso']}/processos", headers=auth_headers,
        json={"especie": "Ação", "identificacao": "Ação", "status": True}))
    for dono in (f"caso:{cenario['caso']}", f"processo:{processo['id']}"):
        dados = get_success_data(_campos(client, auth_headers, dono))
        assert [a["nome"] for a in dados["atendidos"]] == ["Zuleica & <Cia>"], dono
        assert _valores_de(dados)["nome_assistido"] == "Zuleica & <Cia>"
        escolhido = _campos(client, auth_headers, dono, atendido=de_fora["id"])
        assert escolhido.status_code == 400, dono
        assert "Zé de Outra Unidade" not in escolhido.get_data(as_text=True)
    # Sem sobra para as varreduras de unidade, que contam os atendidos da NL.
    _sql("DELETE FROM casos_atendidos WHERE id_atendido = :a", a=de_fora["id"])
    assert client.delete(f"/api/atendido/{de_fora['id']}", headers=auth_headers_nl).status_code == 200


def _arquivos_no_volume(app) -> set[str]:
    pasta = os.path.join(app.config["PRIVATE_FILES_ROOT"], "1", "casos")
    return set(os.listdir(pasta)) if os.path.isdir(pasta) else set()


@pytest.mark.parametrize("falha", ["registro", "commit"])
def test_falha_depois_do_upload_nao_deixa_anexo_nem_arquivo(
    client, app, auth_headers, cenario, instalar, monkeypatch, caplog, falha
):
    from sqlalchemy.orm import Session

    from gestaolegal.services import documento_service

    instalar("procuracao", PROCURACAO)
    dono = f"caso:{cenario['caso']}"
    valores = {**_valores(_campos(client, auth_headers, dono)), "tipo_acao": "ação", "cidade_assinatura": "X"}
    rota_arquivos = f"/api/caso/{cenario['caso']}/arquivos"
    antes_banco = get_success_data(client.get(rota_arquivos, headers=auth_headers))["arquivos"]
    antes_volume = _arquivos_no_volume(app)

    if falha == "registro":
        def quebra(*_a, **_k):
            raise ValidationException("falha simulada no registro")
        monkeypatch.setattr(documento_service.PartesRepository, "auditar", quebra)
    else:
        commit = Session.commit
        def quebra_commit(self):
            if self.info.get("ja_falhou"):
                return commit(self)
            self.info["ja_falhou"] = True
            raise RuntimeError("falha simulada no commit")
        monkeypatch.setattr(Session, "commit", quebra_commit)

    with caplog.at_level("INFO"):
        resposta = _gerar(client, auth_headers, dono, valores)
    monkeypatch.undo()
    assert resposta.status_code in (400, 500)
    assert get_success_data(client.get(rota_arquivos, headers=auth_headers))["arquivos"] == antes_banco
    assert _arquivos_no_volume(app) == antes_volume
    assert "Documento procuracao gerado" in caplog.text and "desfeito" in caplog.text


def test_oab_do_djen_so_da_unidade_ativa(client, auth_headers, cenario, instalar):
    """OAB monitorada em outra unidade não vira sugestão: fica a do cadastro do usuário."""
    instalar("procuracao", PROCURACAO)
    _sql("INSERT INTO djen_oabs (tenant_id, unidade_id, numero_oab, uf_oab, id_usuario, ativo, criado_em) "
         "VALUES (1, 2, '55555', 'RJ', :id, 1, CURRENT_TIMESTAMP)", id=cenario["estagiario"])
    try:
        valores = _valores(_campos(client, auth_headers, f"caso:{cenario['caso']}"))
        assert (valores["uf_oab_estagiario"], valores["num_oab_estagiario"]) == ("MG", "123.456")
        assert (valores["uf_oab_orientador"], valores["num_oab_orientador"]) == ("SP", "98.765")
    finally:
        _sql("DELETE FROM djen_oabs WHERE numero_oab = '55555'")
