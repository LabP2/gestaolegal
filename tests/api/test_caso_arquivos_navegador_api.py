"""Aba Arquivos como navegador: metadados, tipos aceitos, renomear, zip,
anexos de eventos e Histórico das operações de arquivo.

O isolamento entre NPJs das rotas novas (PATCH, zip, anexos-eventos) está na
varredura de `test_tenant_vazamento.py`; o modo "todas as unidades", em
`test_todas_unidades_varredura.py`.
"""

import io
import zipfile
from io import BytesIO
from typing import Any

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import update

from gestaolegal.database.session import get_session
from gestaolegal.database.tables import arquivos_caso, pastas_caso
from gestaolegal.utils.request_context import sem_tenant
from tests.api.conftest import (
    clean_tables,
    criar_usuario,
    get_success_data,
    headers_para,
)

PAPEIS = ("admin", "orient", "prof", "estag_direito", "colab_ext", "colab_proj")
ANEXAM = {"admin", "orient", "prof", "estag_direito", "colab_ext"}
GEREM = {"admin", "orient", "prof"}
SENHA = "senha-navegador-123"

PDF = b"%PDF-1.4 conteudo"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 16
from tests.office_fixtures import ole_com_streams

DOC = ole_com_streams({"WordDocument": b"Documento sem macros"})


def _zip(**membros: bytes) -> bytes:
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w") as zf:
        for nome, conteudo in membros.items():
            zf.writestr(nome, conteudo)
    return saida.getvalue()


DOCX = _zip(**{"[Content_Types].xml": b"<Types/>", "word/document.xml": b"<w:document/>"})
ODT = _zip(mimetype=b"application/vnd.oasis.opendocument.text", **{"content.xml": b"<x/>"})
ZIP_COMUM = _zip(**{"programa.exe": b"MZ\x90\x00"})
RTF = b"{\\rtf1 texto}"


def _enviar(client, headers, caso_id, conteudo=PDF, nome="Petição inicial.pdf"):
    return client.post(
        f"/api/caso/{caso_id}/arquivos",
        data={"arquivo": (BytesIO(conteudo), nome)},
        headers=headers,
        content_type="multipart/form-data",
    )


def _historico(client, headers, caso_id) -> list[dict[str, Any]]:
    resposta = client.get(f"/api/caso/{caso_id}/historico?per_page=100", headers=headers)
    return get_success_data(resposta)["items"]


@pytest.fixture
def caso_id(client: FlaskClient, auth_headers, sample_caso_data) -> int:
    # SQLite reutiliza ids após a limpeza de casos em outros módulos.
    # Remover também pastas e histórico evita associar sobras a um novo caso.
    clean_tables(arquivos_caso.name, pastas_caso.name, "historicos")
    return get_success_data(
        client.post("/api/caso/", json=sample_caso_data, headers=auth_headers)
    )["id"]


@pytest.fixture(params=PAPEIS)
def papel(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def headers(client: FlaskClient, app: Flask, papel: str) -> dict[str, str]:
    email = f"{papel}@navegador.gl.com"
    with app.app_context():
        criar_usuario(email, SENHA, papel, f"Navegador {papel}")
    return headers_para(client, email, SENHA)


# --- metadados ---------------------------------------------------------------


def test_upload_guarda_nome_com_acento_tamanho_data_e_autor(
    client, auth_headers, caso_id
) -> None:
    resposta = _enviar(client, auth_headers, caso_id)
    assert resposta.status_code == 201
    arquivo = get_success_data(resposta)
    assert arquivo["nome"] == "Petição inicial.pdf"
    assert arquivo["tamanho"] == len(PDF)
    assert arquivo["criado_em"]
    assert arquivo["criado_por"]["id"] == arquivo["id_criado_por"]
    assert set(arquivo["criado_por"]) == {"id", "nome"}

    lista = get_success_data(client.get(f"/api/caso/{caso_id}/arquivos", headers=auth_headers))
    assert lista["arquivos"][0]["nome"] == "Petição inicial.pdf"
    caso = get_success_data(client.get(f"/api/caso/{caso_id}", headers=auth_headers))
    assert caso["arquivos"][0]["nome"] == "Petição inicial.pdf"

    download = client.get(
        f"/api/caso/{caso_id}/arquivos/{arquivo['id']}/download", headers=auth_headers
    )
    assert download.status_code == 200
    assert "Peti%C3%A7%C3%A3o%20inicial.pdf" in download.headers["Content-Disposition"]


def test_nome_do_upload_descarta_caminho_e_controle(client, auth_headers, caso_id) -> None:
    arquivo = get_success_data(
        _enviar(client, auth_headers, caso_id, nome="../pasta/Laudo  final.pdf")
    )
    assert arquivo["nome"] == "Laudo final.pdf"


def test_anexo_anterior_aos_metadados_usa_nome_da_referencia(
    client, auth_headers, caso_id
) -> None:
    arquivo = get_success_data(_enviar(client, auth_headers, caso_id))
    with get_session() as session, sem_tenant("teste: simular anexo legado"):
        session.execute(
            update(arquivos_caso)
            .where(arquivos_caso.c.id == arquivo["id"])
            .values(nome=None, tamanho=None, criado_em=None, id_criado_por=None)
        )
        session.commit()
    item = get_success_data(client.get(f"/api/caso/{caso_id}/arquivos", headers=auth_headers))[
        "arquivos"
    ][0]
    assert item["nome"] == "Peticao_inicial.pdf"
    assert item["tamanho"] is None and item["criado_por"] is None


# --- tipos aceitos -----------------------------------------------------------


@pytest.mark.parametrize(
    ("nome", "conteudo"),
    [
        ("foto.png", PNG),
        ("foto.JPG", JPG),
        ("foto.jpeg", JPG),
        ("antigo.doc", DOC),
        ("peca.docx", DOCX),
        ("peca.odt", ODT),
        ("nota.rtf", RTF),
        ("nota.txt", "Observação".encode()),
        ("lixo-antes.pdf", b"\r\n" + PDF),
    ],
)
def test_aceita_os_tipos_do_anexo_de_evento(client, auth_headers, caso_id, nome, conteudo) -> None:
    assert _enviar(client, auth_headers, caso_id, conteudo, nome).status_code == 201


@pytest.mark.parametrize(
    ("nome", "conteudo", "mensagem"),
    [
        ("script.exe", b"MZ", "Tipo de arquivo não permitido"),
        ("semextensao", PDF, "Tipo de arquivo não permitido"),
        ("pagina.html", b"<html>", "Tipo de arquivo não permitido"),
        ("disfarcado.pdf", b"MZ\x90\x00 executavel", "não corresponde a um .pdf"),
        ("pdf-como-imagem.png", PDF, "não corresponde a um .png"),
        ("binario.txt", b"ab\x00cd", "não corresponde a um .txt"),
        ("html.docx", b"<html>", "não corresponde a um .docx"),
        # ZIP comum renomeado: o cabeçalho PK confere, a estrutura não.
        ("disfarce.docx", ZIP_COMUM, "não corresponde a um .docx"),
        ("disfarce.odt", ZIP_COMUM, "não corresponde a um .odt"),
        ("planilha.odt", _zip(mimetype=b"application/vnd.oasis.opendocument.spreadsheet"),
         "não corresponde a um .odt"),
        ("sem-word.docx", _zip(**{"[Content_Types].xml": b"<Types/>"}), "não corresponde a um .docx"),
        ("cortado.docx", DOCX[:40], "não corresponde a um .docx"),
    ],
)
def test_recusa_tipo_ou_conteudo_que_nao_confere(
    client, auth_headers, caso_id, nome, conteudo, mensagem
) -> None:
    resposta = _enviar(client, auth_headers, caso_id, conteudo, nome)
    assert resposta.status_code == 400
    assert mensagem in resposta.json["error"]["message"]
    lista = get_success_data(client.get(f"/api/caso/{caso_id}/arquivos", headers=auth_headers))
    assert lista["arquivos"] == []


def test_substituir_tambem_confere_o_conteudo(client, auth_headers, caso_id) -> None:
    arquivo = get_success_data(_enviar(client, auth_headers, caso_id))
    resposta = client.put(
        f"/api/caso/{caso_id}/arquivos/{arquivo['id']}",
        data={"arquivo": (BytesIO(b"MZ"), "outro.pdf")},
        headers=auth_headers,
        content_type="multipart/form-data",
    )
    assert resposta.status_code == 400


# --- renomear ----------------------------------------------------------------


def _renomear(client, headers, caso_id, arquivo_id, nome):
    return client.patch(
        f"/api/caso/{caso_id}/arquivos/{arquivo_id}", json={"nome": nome}, headers=headers
    )


def _nome_atual(client, auth_headers, caso_id) -> str:
    return get_success_data(client.get(f"/api/caso/{caso_id}/arquivos", headers=auth_headers))[
        "arquivos"
    ][0]["nome"]


def test_renomear_arquivo_de_outro_autor(client, auth_headers, caso_id, papel, headers) -> None:
    """Enviado pelo admin: renomeiam só os gerentes de anexos."""
    arquivo = get_success_data(_enviar(client, auth_headers, caso_id))
    resposta = _renomear(client, headers, caso_id, arquivo["id"], "Inicial assinada")
    permitido = papel in GEREM
    assert resposta.status_code == (200 if permitido else 403)
    esperado = "Inicial assinada.pdf" if permitido else "Petição inicial.pdf"
    assert _nome_atual(client, auth_headers, caso_id) == esperado


def test_renomear_o_proprio_arquivo(client, auth_headers, caso_id, papel, headers) -> None:
    """Quem enviou renomeia o próprio arquivo, seja qual for o papel que anexa."""
    if papel not in ANEXAM:
        pytest.skip("colab_proj não envia arquivo")
    arquivo = get_success_data(_enviar(client, headers, caso_id))
    resposta = _renomear(client, headers, caso_id, arquivo["id"], "Minha versão.pdf")
    assert resposta.status_code == 200
    assert get_success_data(resposta)["nome"] == "Minha versão.pdf"


def test_autor_que_virou_colab_proj_nao_renomeia(
    client, app: Flask, auth_headers, caso_id
) -> None:
    """colab_proj é só leitura, e isso prevalece sobre ser o autor do arquivo."""
    from sqlalchemy import text

    email = "autor-rebaixado@navegador.gl.com"
    with app.app_context():
        uid = criar_usuario(email, SENHA, "estag_direito", "Autor rebaixado")
    arquivo = get_success_data(_enviar(client, headers_para(client, email, SENHA), caso_id))
    assert arquivo["id_criado_por"] == uid
    with get_session() as session, sem_tenant("teste: mudar o papel do autor"):
        session.execute(text("UPDATE usuarios SET urole = 'colab_proj' WHERE id = :id"), {"id": uid})
        session.commit()
    try:
        resposta = _renomear(client, headers_para(client, email, SENHA), caso_id, arquivo["id"], "Sou o autor")
        assert resposta.status_code == 403
        assert _nome_atual(client, auth_headers, caso_id) == "Petição inicial.pdf"
    finally:
        with get_session() as session, sem_tenant("teste: restaurar o papel do autor"):
            session.execute(text("UPDATE usuarios SET urole = 'estag_direito' WHERE id = :id"), {"id": uid})
            session.commit()


def test_renomear_anexo_sem_autor_so_gerentes(
    client, auth_headers, caso_id, papel, headers
) -> None:
    arquivo = get_success_data(_enviar(client, headers if papel in ANEXAM else auth_headers, caso_id))
    with get_session() as session, sem_tenant("teste: simular anexo legado"):
        session.execute(
            update(arquivos_caso)
            .where(arquivos_caso.c.id == arquivo["id"])
            .values(id_criado_por=None)
        )
        session.commit()
    resposta = _renomear(client, headers, caso_id, arquivo["id"], "Renomeado")
    assert resposta.status_code == (200 if papel in GEREM else 403)


def test_renomear_valida_e_mantem_a_extensao(client, auth_headers, caso_id) -> None:
    arquivo = get_success_data(_enviar(client, auth_headers, caso_id))
    aid = arquivo["id"]
    for invalido in ("", "   ", None, 12, "a/b", "a\\b", "x" * 300, ".pdf", "tab\x07"):
        resposta = _renomear(client, auth_headers, caso_id, aid, invalido)
        assert resposta.status_code == 400, invalido
    assert _nome_atual(client, auth_headers, caso_id) == "Petição inicial.pdf"

    casos = {
        "Contestação": "Contestação.pdf",
        "  Réplica   final.PDF ": "Réplica final.PDF",
        "relatorio.docx": "relatorio.docx.PDF",  # extensão como está agora
    }
    for enviado, esperado in casos.items():
        resposta = _renomear(client, auth_headers, caso_id, aid, enviado)
        assert get_success_data(resposta)["nome"] == esperado

    # O disco não muda: a referência e o conteúdo são os mesmos.
    download = client.get(f"/api/caso/{caso_id}/arquivos/{aid}/download", headers=auth_headers)
    assert download.data == PDF
    assert get_success_data(resposta)["link_arquivo"] == arquivo["link_arquivo"]


def test_renomear_de_outra_unidade_ou_outro_caso_e_404(
    client, auth_headers, auth_headers_nl, caso_id, sample_caso_data
) -> None:
    arquivo = get_success_data(_enviar(client, auth_headers, caso_id))
    assert _renomear(client, auth_headers_nl, caso_id, arquivo["id"], "x").status_code == 404
    outro = get_success_data(
        client.post("/api/caso/", json=sample_caso_data, headers=auth_headers)
    )["id"]
    assert _renomear(client, auth_headers, outro, arquivo["id"], "x").status_code == 404
    assert _nome_atual(client, auth_headers, caso_id) == "Petição inicial.pdf"


# --- histórico ---------------------------------------------------------------


def test_operacoes_de_arquivo_vao_para_o_historico(client, auth_headers, caso_id) -> None:
    arquivo = get_success_data(_enviar(client, auth_headers, caso_id))
    rota = f"/api/caso/{caso_id}/arquivos/{arquivo['id']}"
    _renomear(client, auth_headers, caso_id, arquivo["id"], "Inicial")
    _renomear(client, auth_headers, caso_id, arquivo["id"], "Inicial")  # sem mudança
    client.put(
        rota,
        data={"arquivo": (BytesIO(PDF), "Inicial v2.pdf")},
        headers=auth_headers,
        content_type="multipart/form-data",
    )
    client.delete(rota, headers=auth_headers)

    registros = [
        (h["acao"], h["descricao"])
        for h in _historico(client, auth_headers, caso_id)
        if h["acao"].startswith("arquivo_")
    ]
    assert sorted(registros) == sorted(
        [
            ("arquivo_envio", "Arquivo enviado: Petição inicial.pdf"),
            ("arquivo_renomeado", "Arquivo renomeado: Petição inicial.pdf → Inicial.pdf"),
            ("arquivo_substituicao", "Arquivo substituído: Inicial.pdf → Inicial v2.pdf"),
            ("arquivo_exclusao", "Arquivo excluído: Inicial v2.pdf"),
        ]
    )


def test_operacao_recusada_nao_vai_para_o_historico(client, auth_headers, caso_id) -> None:
    _enviar(client, auth_headers, caso_id, b"MZ", "x.pdf")
    assert not [
        h for h in _historico(client, auth_headers, caso_id) if h["acao"].startswith("arquivo_")
    ]


# --- zip ---------------------------------------------------------------------


def _zip(client, headers, caso_id, ids: str | None = None):
    query = "" if ids is None else f"?ids={ids}"
    return client.get(f"/api/caso/{caso_id}/arquivos/zip{query}", headers=headers)


def test_zip_de_todos_e_da_selecao(client, auth_headers, caso_id, papel, headers) -> None:
    a = get_success_data(_enviar(client, auth_headers, caso_id, PDF, "Procuração.pdf"))
    b = get_success_data(_enviar(client, auth_headers, caso_id, b"%PDF-outra", "Procuração.pdf"))
    c = get_success_data(_enviar(client, auth_headers, caso_id, PNG, "foto.png"))

    # Leitura livre, como o download individual.
    resposta = _zip(client, headers, caso_id)
    assert resposta.status_code == 200
    assert resposta.mimetype == "application/zip"
    assert resposta.headers["Cache-Control"] == "private, no-store"
    assert f"caso-{caso_id}-arquivos.zip" in resposta.headers["Content-Disposition"]
    with zipfile.ZipFile(io.BytesIO(resposta.data)) as zf:
        assert sorted(zf.namelist()) == ["Procuração (2).pdf", "Procuração.pdf", "foto.png"]
        assert zf.read("Procuração.pdf") == PDF
        assert zf.read("Procuração (2).pdf") == b"%PDF-outra"

    resposta = _zip(client, headers, caso_id, f"{c['id']},{a['id']},{c['id']}")
    with zipfile.ZipFile(io.BytesIO(resposta.data)) as zf:
        assert zf.namelist() == ["foto.png", "Procuração.pdf"]
    assert b["id"]


def test_zip_lista_indisponiveis_no_leia_me(client, auth_headers, caso_id) -> None:
    a = get_success_data(_enviar(client, auth_headers, caso_id, PDF, "ok.pdf"))
    b = get_success_data(_enviar(client, auth_headers, caso_id, PDF, "antigo.pdf"))
    with get_session() as session, sem_tenant("teste: simular anexo indisponível"):
        session.execute(
            update(arquivos_caso)
            .where(arquivos_caso.c.id == b["id"])
            .values(indisponivel_origem=True)
        )
        session.commit()
    with zipfile.ZipFile(io.BytesIO(_zip(client, auth_headers, caso_id).data)) as zf:
        assert sorted(zf.namelist()) == ["LEIA-ME.txt", "ok.pdf"]
        assert "- antigo.pdf" in zf.read("LEIA-ME.txt").decode()
    assert a["id"]


@pytest.mark.parametrize("ids", ["", "abc", "1,,x", "-1", "1;2", "99999999999"])
def test_zip_recusa_lista_invalida(client, auth_headers, caso_id, ids) -> None:
    _enviar(client, auth_headers, caso_id)
    assert _zip(client, auth_headers, caso_id, ids).status_code == 400


def test_zip_caso_sem_arquivos_e_400(client, auth_headers, caso_id) -> None:
    assert _zip(client, auth_headers, caso_id).status_code == 400


def test_zip_nao_mistura_casos_nem_unidades(
    client, auth_headers, auth_headers_nl, caso_id, sample_caso_data
) -> None:
    a = get_success_data(_enviar(client, auth_headers, caso_id))
    outro = get_success_data(
        client.post("/api/caso/", json=sample_caso_data, headers=auth_headers)
    )["id"]
    get_success_data(_enviar(client, auth_headers, outro))
    # Id de anexo de outro caso: 404, e nada do outro caso vaza.
    assert _zip(client, auth_headers, outro, str(a["id"])).status_code == 404
    assert _zip(client, auth_headers_nl, caso_id).status_code == 404
    assert _zip(client, auth_headers_nl, caso_id, str(a["id"])).status_code == 404


def test_zip_respeita_o_teto_de_quantidade(client, auth_headers, caso_id, monkeypatch) -> None:
    from gestaolegal.services import caso_service

    monkeypatch.setattr(caso_service, "ZIP_MAX_ARQUIVOS", 1)
    _enviar(client, auth_headers, caso_id)
    _enviar(client, auth_headers, caso_id)
    assert _zip(client, auth_headers, caso_id).status_code == 400


def test_zip_respeita_o_teto_de_bytes(client, auth_headers, caso_id, monkeypatch) -> None:
    from gestaolegal.services import caso_service

    monkeypatch.setattr(caso_service, "ZIP_MAX_BYTES", len(PDF))
    _enviar(client, auth_headers, caso_id)
    _enviar(client, auth_headers, caso_id)
    assert _zip(client, auth_headers, caso_id).status_code == 400


# --- anexos de eventos --------------------------------------------------------


def _evento(client, headers, caso_id, data_evento, arquivos):
    resposta = client.post(
        f"/api/caso/{caso_id}/eventos",
        data={"tipo": "audiencia", "descricao": "Audiência de conciliação",
              "data_evento": data_evento, "arquivos": arquivos},
        headers=headers,
        content_type="multipart/form-data",
    )
    assert resposta.status_code == 201
    return get_success_data(resposta)


def test_anexos_de_eventos_do_caso(
    client, auth_headers, auth_headers_nl, caso_id, papel, headers
) -> None:
    antigo = _evento(client, auth_headers, caso_id, "2026-01-10", [(BytesIO(PDF), "ata.pdf")])
    novo = _evento(
        client, auth_headers, caso_id, "2026-03-10",
        [(BytesIO(PNG), "foto.png"), (BytesIO(PDF), "termo.pdf")],
    )
    apagado = _evento(client, auth_headers, caso_id, "2026-02-10", [(BytesIO(PDF), "x.pdf")])
    assert client.delete(
        f"/api/caso/{caso_id}/eventos/{apagado['id']}", headers=auth_headers
    ).status_code == 200

    resposta = client.get(f"/api/caso/{caso_id}/arvore?no=eventos", headers=headers)
    assert resposta.status_code == 200
    nos = get_success_data(resposta)["itens"]
    assert [(n["dono"]["id"], n["arquivos"]) for n in nos] == [(novo["id"], 2), (antigo["id"], 1)]
    assert nos[0]["rotulo"] == "Audiência de conciliação"
    anexos = []
    for no in nos:
        dono = no["dono"]["id"]
        anexos += get_success_data(client.get(f"/api/evento/{dono}/arquivos", headers=headers))["arquivos"]
    assert [(a["id_evento"], a["nome"]) for a in anexos] == [
        (novo["id"], "foto.png"), (novo["id"], "termo.pdf"), (antigo["id"], "ata.pdf")]
    assert anexos[0]["indisponivel_origem"] is False
    evento = get_success_data(client.get(f"/api/caso/{caso_id}/eventos/{novo['id']}", headers=headers))
    assert evento["tipo"] == "audiencia"
    assert "10 Mar 2026" in evento["data_evento"]
    download = client.get(f"/api/evento/{anexos[2]['id_evento']}/arquivos/{anexos[2]['id']}/download", headers=headers)
    assert download.data == PDF
    assert client.get(f"/api/caso/{caso_id}/arvore", headers=auth_headers_nl).status_code == 404
    assert client.get("/api/caso/999999/arvore", headers=auth_headers).status_code == 404
