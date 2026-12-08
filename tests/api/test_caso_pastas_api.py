"""Pastas da aba Arquivos: um nível só; pasta com arquivo não se exclui."""

from io import BytesIO

from flask.testing import FlaskClient

from tests.api.conftest import get_success_data
from tests.api.test_caso_arquivos_navegador_api import (  # noqa: F401 (fixtures)
    ANEXAM,
    GEREM,
    PDF,
    _enviar,
    _historico,
    caso_id,
    headers,
    papel,
)


def _criar(client: FlaskClient, headers, caso_id, nome="Petições"):
    return client.post(f"/api/caso/{caso_id}/pastas", json={"nome": nome}, headers=headers)


def _pastas(client, headers, caso_id) -> list[dict]:
    return get_success_data(client.get(f"/api/caso/{caso_id}/pastas", headers=headers))["pastas"]


def _mover(client, headers, caso_id, arquivo_id, id_pasta):
    return client.patch(
        f"/api/caso/{caso_id}/arquivos/{arquivo_id}", json={"id_pasta": id_pasta}, headers=headers
    )


def test_criar_renomear_e_excluir_pasta_vazia(client, auth_headers, caso_id) -> None:
    resposta = _criar(client, auth_headers, caso_id, "  Documentos   pessoais ")
    assert resposta.status_code == 201
    pasta = get_success_data(resposta)
    assert pasta["nome"] == "Documentos pessoais"
    assert [p["id"] for p in _pastas(client, auth_headers, caso_id)] == [pasta["id"]]

    rota = f"/api/caso/{caso_id}/pastas/{pasta['id']}"
    renomeada = client.patch(rota, json={"nome": "Provas"}, headers=auth_headers)
    assert get_success_data(renomeada)["nome"] == "Provas"
    assert client.delete(rota, headers=auth_headers).status_code == 200
    assert _pastas(client, auth_headers, caso_id) == []

    acoes = [h["acao"] for h in _historico(client, auth_headers, caso_id)]
    assert {"pasta_criada", "pasta_renomeada", "pasta_excluida"} <= set(acoes)


def test_nome_da_pasta_valida_repetido_e_reservado(client, auth_headers, caso_id) -> None:
    for invalido in ("", "   ", None, 7, "a/b", "a\\b", "x" * 101, "tab\x07"):
        assert _criar(client, auth_headers, caso_id, invalido).status_code == 400, invalido
    # "Eventos" é a pasta virtual dos anexos de eventos.
    assert _criar(client, auth_headers, caso_id, "eventos").status_code == 400
    assert _criar(client, auth_headers, caso_id, "Petições").status_code == 201
    assert _criar(client, auth_headers, caso_id, "PETICOES").status_code == 409
    outra = get_success_data(_criar(client, auth_headers, caso_id, "Provas"))
    resposta = client.patch(
        f"/api/caso/{caso_id}/pastas/{outra['id']}", json={"nome": "petições"}, headers=auth_headers
    )
    assert resposta.status_code == 409
    # Renomear para o próprio nome com outra caixa não colide consigo mesma.
    resposta = client.patch(
        f"/api/caso/{caso_id}/pastas/{outra['id']}", json={"nome": "PROVAS"}, headers=auth_headers
    )
    assert get_success_data(resposta)["nome"] == "PROVAS"


def test_permissoes_da_pasta_por_papel(client, auth_headers, caso_id, papel, headers) -> None:
    """Cria quem anexa; renomeia e exclui quem gerencia anexos."""
    assert _criar(client, headers, caso_id, "Minha").status_code == (
        201 if papel in ANEXAM else 403
    )
    pasta = get_success_data(_criar(client, auth_headers, caso_id, "Do admin"))
    rota = f"/api/caso/{caso_id}/pastas/{pasta['id']}"
    esperado = 200 if papel in GEREM else 403
    assert client.patch(rota, json={"nome": "Outro"}, headers=headers).status_code == esperado
    assert client.delete(rota, headers=headers).status_code == esperado
    # Todos os papéis veem as pastas.
    assert client.get(f"/api/caso/{caso_id}/pastas", headers=headers).status_code == 200


def test_pasta_com_arquivo_nao_se_exclui(client, auth_headers, caso_id) -> None:
    pasta = get_success_data(_criar(client, auth_headers, caso_id))
    arquivo = get_success_data(_enviar(client, auth_headers, caso_id))
    assert get_success_data(_mover(client, auth_headers, caso_id, arquivo["id"], pasta["id"]))[
        "id_pasta"
    ] == pasta["id"]

    rota = f"/api/caso/{caso_id}/pastas/{pasta['id']}"
    resposta = client.delete(rota, headers=auth_headers)
    assert resposta.status_code == 409
    assert resposta.get_json()["error"]["details"] == {"arquivos": 1}
    assert len(_pastas(client, auth_headers, caso_id)) == 1

    # Devolvido à raiz, a pasta fica vazia e sai.
    assert get_success_data(_mover(client, auth_headers, caso_id, arquivo["id"], None))[
        "id_pasta"
    ] is None
    assert client.delete(rota, headers=auth_headers).status_code == 200
    acoes = [h["acao"] for h in _historico(client, auth_headers, caso_id)]
    assert acoes.count("arquivo_movido") == 2


def test_enviar_direto_para_a_pasta(client, auth_headers, caso_id, sample_caso_data) -> None:
    pasta = get_success_data(_criar(client, auth_headers, caso_id))

    def enviar(id_pasta):
        return client.post(
            f"/api/caso/{caso_id}/arquivos",
            data={"arquivo": (BytesIO(PDF), "Inicial.pdf"), "id_pasta": id_pasta},
            headers=auth_headers,
            content_type="multipart/form-data",
        )

    assert get_success_data(enviar(str(pasta["id"])))["id_pasta"] == pasta["id"]
    assert get_success_data(enviar(""))["id_pasta"] is None
    assert enviar("abc").status_code == 400
    outro = get_success_data(client.post("/api/caso/", json=sample_caso_data, headers=auth_headers))
    pasta_outro = get_success_data(_criar(client, auth_headers, outro["id"]))
    assert enviar(str(pasta_outro["id"])).status_code == 404
    assert len(get_success_data(client.get(f"/api/caso/{caso_id}/arquivos", headers=auth_headers))[
        "arquivos"
    ]) == 2


def test_mover_segue_a_regra_de_renomear(client, auth_headers, caso_id, papel, headers) -> None:
    """Arquivo do admin: movem só os gerentes. O próprio arquivo, quem anexa."""
    pasta = get_success_data(_criar(client, auth_headers, caso_id))
    do_admin = get_success_data(_enviar(client, auth_headers, caso_id))
    resposta = _mover(client, headers, caso_id, do_admin["id"], pasta["id"])
    assert resposta.status_code == (200 if papel in GEREM else 403)
    if papel in ANEXAM:
        proprio = get_success_data(_enviar(client, headers, caso_id))
        assert _mover(client, headers, caso_id, proprio["id"], pasta["id"]).status_code == 200


def test_mover_valida_destino(client, auth_headers, caso_id, sample_caso_data) -> None:
    arquivo = get_success_data(_enviar(client, auth_headers, caso_id))
    for invalido in ("1", True, 1.5, [1]):
        assert _mover(client, auth_headers, caso_id, arquivo["id"], invalido).status_code == 400
    outro = get_success_data(client.post("/api/caso/", json=sample_caso_data, headers=auth_headers))
    pasta_outro = get_success_data(_criar(client, auth_headers, outro["id"]))
    assert _mover(client, auth_headers, caso_id, arquivo["id"], pasta_outro["id"]).status_code == 404
    assert _mover(client, auth_headers, caso_id, arquivo["id"], 999999).status_code == 404


def test_pastas_de_outra_unidade_sao_404(client, auth_headers, auth_headers_nl, caso_id) -> None:
    pasta = get_success_data(_criar(client, auth_headers, caso_id))
    rota = f"/api/caso/{caso_id}/pastas"
    assert client.get(rota, headers=auth_headers_nl).status_code == 404
    assert _criar(client, auth_headers_nl, caso_id, "Intrusa").status_code == 404
    assert client.patch(f"{rota}/{pasta['id']}", json={"nome": "x"}, headers=auth_headers_nl).status_code == 404
    assert client.delete(f"{rota}/{pasta['id']}", headers=auth_headers_nl).status_code == 404
    assert len(_pastas(client, auth_headers, caso_id)) == 1


# --- nomes repetidos na mesma pasta ganham "(2)", "(3)"... --------------------


def _nomes(client, headers, caso_id, id_pasta=None) -> list[str]:
    arquivos = get_success_data(client.get(f"/api/caso/{caso_id}/arquivos", headers=headers))[
        "arquivos"
    ]
    return sorted(a["nome"] for a in arquivos if a["id_pasta"] == id_pasta)


def test_envio_com_nome_repetido_numera_na_mesma_pasta(client, auth_headers, caso_id) -> None:
    for nome in ("Lorem.pdf", "Lorem.pdf", "LOREM.pdf"):
        _enviar(client, auth_headers, caso_id, nome=nome)
    assert _nomes(client, auth_headers, caso_id) == ["LOREM (3).pdf", "Lorem (2).pdf", "Lorem.pdf"]

    # Em outra pasta o mesmo nome está livre.
    pasta = get_success_data(_criar(client, auth_headers, caso_id))
    resposta = client.post(
        f"/api/caso/{caso_id}/arquivos",
        data={"arquivo": (BytesIO(PDF), "Lorem.pdf"), "id_pasta": str(pasta["id"])},
        headers=auth_headers,
        content_type="multipart/form-data",
    )
    assert get_success_data(resposta)["nome"] == "Lorem.pdf"


def test_renomear_substituir_e_mover_para_nome_ocupado_numeram(
    client, auth_headers, caso_id
) -> None:
    a = get_success_data(_enviar(client, auth_headers, caso_id, nome="Ata.pdf"))
    b = get_success_data(_enviar(client, auth_headers, caso_id, nome="Laudo.pdf"))
    rota_b = f"/api/caso/{caso_id}/arquivos/{b['id']}"

    renomeado = client.patch(rota_b, json={"nome": "Ata"}, headers=auth_headers)
    assert get_success_data(renomeado)["nome"] == "Ata (2).pdf"
    # Renomear para o próprio nome não colide consigo mesmo.
    mesmo = client.patch(f"/api/caso/{caso_id}/arquivos/{a['id']}", json={"nome": "Ata"}, headers=auth_headers)
    assert get_success_data(mesmo)["nome"] == "Ata.pdf"

    substituido = client.put(
        rota_b,
        data={"arquivo": (BytesIO(PDF), "Ata.pdf")},
        headers=auth_headers,
        content_type="multipart/form-data",
    )
    assert get_success_data(substituido)["nome"] == "Ata (2).pdf"

    # Na pasta já existe "Ata.pdf": quem chega ganha número, quem estava fica.
    pasta = get_success_data(_criar(client, auth_headers, caso_id))
    client.post(
        f"/api/caso/{caso_id}/arquivos",
        data={"arquivo": (BytesIO(PDF), "Ata.pdf"), "id_pasta": str(pasta["id"])},
        headers=auth_headers,
        content_type="multipart/form-data",
    )
    movido = get_success_data(_mover(client, auth_headers, caso_id, a["id"], pasta["id"]))
    assert movido["nome"] == "Ata (2).pdf"
    assert _nomes(client, auth_headers, caso_id, pasta["id"]) == ["Ata (2).pdf", "Ata.pdf"]
    descricoes = [h.get("descricao") or "" for h in _historico(client, auth_headers, caso_id)]
    assert any("(como Ata (2).pdf)" in d for d in descricoes)


def test_numeracao_respeita_o_limite_do_nome(client, auth_headers, caso_id) -> None:
    longo = "x" * 251 + ".pdf"  # 255, o máximo
    _enviar(client, auth_headers, caso_id, nome=longo)
    segundo = get_success_data(_enviar(client, auth_headers, caso_id, nome=longo))["nome"]
    assert len(segundo) == 255 and segundo.endswith(" (2).pdf")
