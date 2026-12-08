"""Tela Partes (docs/plano-tela-partes.md, §9): lista do catálogo e processos
da parte. Isolamento por tenant, unidade e papel. Nomes e documentos inventados."""

from gestaolegal.services.parte_service import mascarar

from .conftest import get_success_data
from .test_djen_api import criar_caso, mascara, numero_cnj_novo
from .test_partes_processo import (  # noqa: F401 (fixtures)
    _sem_sobras,
    _unico,
    atendido,
    cnpj_novo,
    cpf_novo,
    criar_parte,
    papeis,
    processo_sem_caso,
)


def lista(client, h, status=200, **params) -> dict:
    r = client.get("/api/partes/lista", query_string=params, headers=h)
    assert r.status_code == status, r.get_json()
    return get_success_data(r) if status == 200 else r.get_json()


def ids(pagina: dict) -> list[int]:
    return [p["id"] for p in pagina["items"]]


def todas(h: dict) -> dict:
    return {**h, "X-Unidade-Id": "todas"}


def test_mascara():
    assert mascarar("12345678901") == "***.456.789-**"
    assert mascarar("12345678000199") == "**.345.678/0001-**"
    assert mascarar(None) is None
    assert mascarar("123") is None


def test_lista_busca_por_nome_variacao_e_documento(client, auth_headers):
    cpf = cpf_novo()
    marca = _unico("Zuleica Listável")
    parte = criar_parte(client, auth_headers, nome=marca, cpf=cpf)["parte"]
    r = client.post(f"/api/partes/{parte['id']}/nomes", json={"nome": "Apelido Quirino Lista"},
                    headers=auth_headers)
    assert r.status_code == 201, r.get_json()

    [item] = lista(client, auth_headers, q=marca)["items"]
    assert item["id"] == parte["id"]
    assert item["documento_mascarado"] == mascarar(cpf)
    assert cpf not in str(item)  # nunca inteiro na lista
    assert item["total_processos"] == 1 and item["total_processos_outras"] == 0
    assert item["lados"] == ["adversario"]
    assert item["id_atendido"] is None
    assert ids(lista(client, auth_headers, q="quirino lista")) == [parte["id"]]
    pontuado = f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"
    assert ids(lista(client, auth_headers, q=pontuado)) == [parte["id"]]


def test_lista_busca_documento_de_parte_ligada(client, auth_headers):
    cpf = cpf_novo()
    a = atendido(client, auth_headers, cpf=cpf)
    proc = processo_sem_caso(client, auth_headers, [{"id_atendido": a["id"], "lado": "representado"}])
    [item] = lista(client, auth_headers, q=cpf)["items"]
    assert item["id"] == proc["partes"][0]["id_parte"]
    assert item["id_atendido"] == a["id"]
    assert item["documento_mascarado"] == mascarar(cpf)
    assert item["lados"] == ["representado"]


def test_filtros_ordem_e_paginacao(client, auth_headers):
    marca = _unico("Filtro Xavantes")
    fisica = criar_parte(client, auth_headers, nome=f"{marca} A")
    juridica = criar_parte(client, auth_headers, tipo="juridica", nome=f"{marca} B", cnpj=cnpj_novo())
    a = atendido(client, auth_headers, nome=f"{marca} C")
    # A física aparece em mais um processo, agora como interessada.
    processo_sem_caso(client, auth_headers, [
        {"id_parte": fisica["parte"]["id"], "lado": "interessado"},
        {"id_atendido": a["id"], "lado": "representado"},
    ])
    id_f, id_j = fisica["parte"]["id"], juridica["parte"]["id"]
    id_a = lista(client, auth_headers, q=f"{marca} C")["items"][0]["id"]

    assert ids(lista(client, auth_headers, q=marca)) == [id_f, id_j, id_a]
    assert ids(lista(client, auth_headers, q=marca, tipo="juridica")) == [id_j]
    assert ids(lista(client, auth_headers, q=marca, vinculo="atendido")) == [id_a]
    assert ids(lista(client, auth_headers, q=marca, vinculo="avulsa")) == [id_f, id_j]
    assert ids(lista(client, auth_headers, q=marca, lado="interessado")) == [id_f]
    assert ids(lista(client, auth_headers, q=marca, lado="representado")) == [id_a]
    por_processos = lista(client, auth_headers, q=marca, ordem="processos")["items"]
    assert por_processos[0]["id"] == id_f and por_processos[0]["total_processos"] == 2
    assert por_processos[0]["lados"] == ["adversario", "interessado"]

    pagina = lista(client, auth_headers, q=marca, per_page=2, page=2)
    assert ids(pagina) == [id_a]
    assert pagina["total"] == 3 and pagina["total_pages"] == 2

    for campo in ("tipo", "lado", "vinculo", "ordem"):
        assert lista(client, auth_headers, 400, **{campo: "xyz"})["error"]["details"]["field"] == campo


def test_orfa_so_para_quem_ve_a_unidade_toda(client, auth_headers, papeis):
    # Variação cadastrada na ficha cria a parte do atendido sem processo.
    a = atendido(client, auth_headers, nome=_unico("Órfã Teodolina"))
    r = client.post(f"/api/atendido/{a['id']}/nomes", json={"nome": _unico("Variação Órfã")},
                    headers=auth_headers)
    assert r.status_code == 201, r.get_json()
    pagina = lista(client, auth_headers, q=a["nome"], sem_processo=1)
    [item] = pagina["items"]
    assert item["total_processos"] == 0
    assert lista(client, papeis["orient"]["h"], q=a["nome"])["total"] == 1
    assert lista(client, papeis["estag_direito"]["h"], q=a["nome"])["total"] == 0


def test_processo_de_outra_unidade_so_conta(client, auth_headers, auth_headers_nl):
    marca = _unico("Unidade Policarpo")
    em_nl = criar_parte(client, auth_headers_nl, nome=marca)
    id_parte = em_nl["parte"]["id"]
    # BH não vê a parte que só tem processo em Nova Lima.
    assert lista(client, auth_headers, q=marca)["total"] == 0
    processos = get_success_data(client.get(f"/api/partes/{id_parte}/processos", headers=auth_headers))
    assert processos == {"processos": [], "outras": 1}

    # Com um processo em BH, aparece; o de NL só conta.
    proc_bh = processo_sem_caso(client, auth_headers, [{"id_parte": id_parte, "lado": "interessado"}])
    [item] = lista(client, auth_headers, q=marca)["items"]
    assert item["total_processos"] == 1 and item["total_processos_outras"] == 1
    assert item["lados"] == ["interessado"]  # o lado do processo de NL não vaza
    processos = get_success_data(client.get(f"/api/partes/{id_parte}/processos", headers=auth_headers))
    assert processos["outras"] == 1
    [vinculo] = processos["processos"]
    assert vinculo["id_processo"] == proc_bh["id"]
    assert vinculo["lado"] == "interessado" and vinculo["unidade"] == "Belo Horizonte"

    # "Todas as unidades" soma as duas unidades do usuário.
    [item] = lista(client, todas(auth_headers), q=marca)["items"]
    assert item["total_processos"] == 2 and item["total_processos_outras"] == 0
    assert item["lados"] == ["adversario", "interessado"]
    processos = get_success_data(client.get(f"/api/partes/{id_parte}/processos",
                                            headers=todas(auth_headers)))
    assert len(processos["processos"]) == 2 and processos["outras"] == 0


def test_estagiario_ve_so_partes_dos_processos_dos_seus_casos(client, auth_headers, papeis):
    estag = papeis["estag_direito"]
    marca = _unico("Estágio Bonifácia")
    sem_caso = criar_parte(client, auth_headers, nome=f"{marca} sem caso")
    no_caso = criar_parte(client, auth_headers, nome=f"{marca} no caso")["parte"]
    assert lista(client, estag["h"], q=marca)["total"] == 0

    caso = criar_caso(client, auth_headers, id_estagiario=estag["id"],
                      id_usuario_responsavel=estag["id"])
    r = client.post(f"/api/caso/{caso}/processos", headers=auth_headers, json={
        "especie": "Ação", "numero": mascara(numero_cnj_novo()),
        "partes": [{"id_parte": no_caso["id"], "lado": "adversario"}]})
    assert r.status_code == 201, r.get_json()

    [item] = lista(client, estag["h"], q=marca)["items"]
    assert item["id"] == no_caso["id"]
    assert item["total_processos"] == 1 and item["total_processos_outras"] == 1
    processos = get_success_data(client.get(f"/api/partes/{no_caso['id']}/processos", headers=estag["h"]))
    assert [p["id_processo"] for p in processos["processos"]] == [get_success_data(r)["id"]]
    assert processos["outras"] == 1
    # Parte fora dos seus casos: nem ficha, nem processos, nem variações (F1 do PR #472).
    id_alheia = sem_caso["parte"]["id"]
    for sufixo in ("", "/processos", "/nomes"):
        r = client.get(f"/api/partes/{id_alheia}{sufixo}", headers=estag["h"])
        assert r.status_code == 403, (sufixo, r.get_json())
    assert client.get(f"/api/partes/{no_caso['id']}", headers=estag["h"]).status_code == 200
    assert client.get(f"/api/partes/{id_alheia}", headers=auth_headers).status_code == 200


def test_outro_tenant_nao_ve_e_papeis_sem_acesso(client, auth_headers, app):
    from .conftest import TENANT_OUTRO, criar_usuario, headers_para

    marca = _unico("Tenant Eulália")
    parte = criar_parte(client, auth_headers, nome=marca)["parte"]
    with app.app_context():
        criar_usuario("orient.lista.outro@gl.com", "senha12345", "orient", "Outro NPJ",
                      tenant_id=TENANT_OUTRO)
    h_outro = headers_para(client, "orient.lista.outro@gl.com", "senha12345", unidade=3)
    try:
        assert lista(client, h_outro, q=marca)["total"] == 0
        assert client.get(f"/api/partes/{parte['id']}/processos", headers=h_outro).status_code == 404
    finally:
        _apagar_usuario("orient.lista.outro@gl.com")
    assert client.get("/api/partes/lista").status_code == 401
    assert client.get("/api/partes/999999/processos", headers=auth_headers).status_code == 404


def _apagar_usuario(email: str) -> None:
    """Não deixa o usuário no outro NPJ: test_tenant_isolamento conta os de lá."""
    from sqlalchemy import select

    from gestaolegal.database import session as db_session_module
    from gestaolegal.database.tables import usuarios, usuarios_unidades
    from gestaolegal.utils.request_context import sem_tenant

    session = db_session_module.get_session()
    try:
        with sem_tenant("teste: limpeza do usuário do outro NPJ"):
            uid = select(usuarios.c.id).where(usuarios.c.email == email)
            session.execute(usuarios_unidades.delete().where(usuarios_unidades.c.usuario_id.in_(uid)))
            session.execute(usuarios.delete().where(usuarios.c.email == email))
            session.commit()
    finally:
        session.close()


def test_colaborador_externo_nao_abre_parte_fora_dos_seus_casos(client, auth_headers, app):
    from .conftest import criar_usuario, headers_para

    with app.app_context():
        criar_usuario("colab.ext.partes@gl.com", "senha12345", "colab_ext", "Colab externo")
    h = headers_para(client, "colab.ext.partes@gl.com", "senha12345")
    parte = criar_parte(client, auth_headers)["parte"]
    for sufixo in ("", "/processos", "/nomes"):
        assert client.get(f"/api/partes/{parte['id']}{sufixo}", headers=h).status_code == 403
