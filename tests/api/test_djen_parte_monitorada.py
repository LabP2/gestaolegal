"""Nome monitorado no DJEN ligado à parte: o vínculo é `id_parte` do monitor
(coluna "Parte" da aba Monitorados); a sugestão na importação usa o vínculo e,
no nome sem vínculo, a variação (`parte_nomes`)."""

# ruff: noqa: F811

from sqlalchemy import insert, update

from gestaolegal.database import session as db
from gestaolegal.database.tables import (
    auditoria_cadastro,
    djen_publicacao_origens,
    parte_nomes,
    partes,
    processo_partes,
)
from gestaolegal.utils.request_context import contexto_tenant, sem_tenant
from gestaolegal.utils.tempo import agora_utc
from gestaolegal.utils.texto import normalizar_chave

from .conftest import TENANT_OUTRO, get_success_data
from .djen_fixtures import item_djen
from .test_djen_api import djen, numero_cnj_novo, transporte  # noqa: F401
from .test_partes_processo import (  # noqa: F401
    _linhas,
    _unico,
    atendido,
    cpf_novo,
    criar_parte,
    papeis,
    processo_sem_caso,
)

BASE = "/api/djen/monitoramentos"


def _variacao(client, h, id_parte, nome):
    r = client.post(f"/api/partes/{id_parte}/nomes", json={"nome": nome}, headers=h)
    assert r.status_code == 201, r.get_json()


def _capturar(client, h, transporte, grafia, id_djen):
    transporte.por_parte[grafia] = [item_djen(id_djen, numero_cnj_novo())]
    r = client.post(BASE + "/buscar", headers=h, json=dict(
        tipo="parte", valor=grafia, tribunais=["TJMG"], de="2026-11-01", ate="2026-11-20"))
    assert r.status_code == 200, r.get_json()


def _item(client, h, id_djen):
    dados = get_success_data(client.get("/api/djen/acervo", headers=h, query_string={"per_page": 100}))
    return next(i for i in dados["items"] if i["id_djen"] == id_djen)


def test_sugere_a_parte_da_grafia_monitorada_com_homonimos_e_estimada(
    client, auth_headers, djen, transporte
):
    orgao = criar_parte(client, auth_headers, tipo="orgao_publico", nome=_unico("Município Fictício"))["parte"]
    grafia = _unico("MUNICIPIO FICTICIO SIGLA").upper()
    _variacao(client, auth_headers, orgao["id"], grafia.title())
    # Outro tenant com a mesma variação: invisível.
    session = db.get_session()
    with contexto_tenant(TENANT_OUTRO):
        outra = session.execute(insert(partes).values(
            tipo="fisica", nome="Parte Outro NPJ", criado_em=agora_utc(), tenant_id=TENANT_OUTRO)).lastrowid
        session.execute(insert(parte_nomes).values(
            id_parte=outra, nome=grafia, nome_normalizado=normalizar_chave(grafia), tenant_id=TENANT_OUTRO))
        session.commit()
    _capturar(client, auth_headers, transporte, grafia, 991001)
    item = _item(client, auth_headers, 991001)
    assert item["partes_sugeridas"] == [
        {"id_parte": orgao["id"], "id_atendido": None, "nome": orgao["nome"], "estimada": False}
    ]
    # Homônimos: as duas partes com a grafia, sem escolher entre elas.
    homonima = criar_parte(client, auth_headers, nome=_unico("Pessoa Fictícia"))["parte"]
    _variacao(client, auth_headers, homonima["id"], grafia)
    item = _item(client, auth_headers, 991001)
    assert {p["id_parte"] for p in item["partes_sugeridas"]} == {orgao["id"], homonima["id"]}
    # Origem deduzida para o acervo antigo: a sugestão vem marcada como estimada.
    with sem_tenant("teste: origem estimada"):
        session.execute(update(djen_publicacao_origens).values(estimada=True))
        session.commit()
    assert all(p["estimada"] for p in _item(client, auth_headers, 991001)["partes_sugeridas"])
    # Grafia sem parte: nenhuma sugestão pela origem.
    _capturar(client, auth_headers, transporte, _unico("NOME SEM PARTE").upper(), 991002)
    assert _item(client, auth_headers, 991002)["partes_sugeridas"] == []


def test_monitorados_mostram_a_parte_e_vincular_troca_e_desvincula(
    client, auth_headers, djen, papeis
):
    grafia = _unico("BANCO FICTICIO SA").upper()
    r = client.post(BASE, headers=auth_headers, json={"tipo": "parte", "valor": grafia, "tribunais": ["TJMG"]})
    assert r.status_code == 201, r.get_json()

    def monitor():
        dados = get_success_data(client.get(BASE, headers=auth_headers, query_string={"tipo": "parte", "per_page": 100}))
        return next(m for m in dados["items"] if m["valor"] == grafia)

    url = f"{BASE}/{monitor()['id']}"
    assert monitor()["parte"] is None
    banco = criar_parte(client, auth_headers, tipo="juridica", nome=_unico("Banco Fictício"))["parte"]
    # O vínculo é o id_parte do monitor: a variação cadastrada depois não liga sozinha.
    _variacao(client, auth_headers, banco["id"], grafia)
    assert monitor()["parte"] is None
    # Vincular é ação de quem gere o DJEN.
    r = client.patch(url, json={"id_parte": banco["id"]}, headers=papeis["estag_direito"]["h"])
    assert r.status_code == 403
    assert client.patch(url, json={"id_parte": banco["id"]}, headers=auth_headers).status_code == 200
    assert monitor()["parte"] == {"id_parte": banco["id"], "nome": banco["nome"], "ativo": True}
    # Editar o nome mantém o vínculo.
    assert client.patch(url, json={"valor": grafia + " NOVO"}, headers=auth_headers).status_code == 200
    grafia += " NOVO"
    assert monitor()["parte"]["id_parte"] == banco["id"]
    # Trocar: atendido ainda sem parte vira parte e fica vinculado.
    pessoa = atendido(client, auth_headers, nome=_unico("Pessoa Vinculada"))
    assert client.patch(url, json={"id_atendido": pessoa["id"]}, headers=auth_headers).status_code == 200
    [parte_pessoa] = _linhas(partes, id_atendido=pessoa["id"])
    assert monitor()["parte"] == {"id_parte": parte_pessoa["id"], "nome": pessoa["nome"], "ativo": True}
    # Desvincular.
    assert client.patch(url, json={"id_parte": None}, headers=auth_headers).status_code == 200
    assert monitor()["parte"] is None and monitor()["ativo"] is True
    for corpo in ({"id_parte": "1"}, {"id_parte": True}, {"id_parte": 10**9}, {"id_atendido": 10**9}):
        assert client.patch(url, json=corpo, headers=auth_headers).status_code == 400, corpo
    # Monitor de OAB não tem parte nem aceita vínculo.
    r = client.post(BASE, headers=auth_headers, json={"tipo": "oab", "valor": "654321/MG"})
    assert r.status_code == 201, r.get_json()
    oabs = get_success_data(client.get(BASE, headers=auth_headers, query_string={"tipo": "oab"}))["items"]
    assert all("parte" not in m for m in oabs)
    oab = next(m for m in oabs if m["valor"] == "654321/MG")
    r = client.patch(f"{BASE}/{oab['id']}", json={"id_parte": banco["id"]}, headers=auth_headers)
    assert r.status_code == 400


def _monitor(client, h, grafia):
    r = client.post(BASE, headers=h, json={"tipo": "parte", "valor": grafia, "tribunais": ["TJMG"]})
    assert r.status_code == 201, r.get_json()
    dados = get_success_data(client.get(BASE, headers=h, query_string={"tipo": "parte", "per_page": 100}))
    return next(m for m in dados["items"] if m["valor"] == " ".join(grafia.split()).upper())


def _monitor_por_id(client, h, id):
    dados = get_success_data(client.get(BASE, headers=h, query_string={"tipo": "parte", "per_page": 100}))
    return next(m for m in dados["items"] if m["id"] == id)


def test_nome_principal_resolve_sem_variacao_com_acento_e_caixa(client, auth_headers, djen, transporte):
    # Parte avulsa e parte ligada a atendido: o nome principal basta.
    orgao = criar_parte(client, auth_headers, tipo="orgao_publico", nome=_unico("Município Fictício"))["parte"]
    pessoa = atendido(client, auth_headers, nome=_unico("José Ação Fictício"))
    url_atendido = f"/api/atendido/{pessoa['id']}/nomes"
    # Atendido ainda sem parte: variação igual ao nome dá 400 e não cria a parte.
    r = client.post(url_atendido, json={"nome": pessoa["nome"].upper()}, headers=auth_headers)
    assert r.status_code == 400, r.get_json()
    assert _linhas(partes, id_atendido=pessoa["id"]) == []
    r = client.post(f"/api/partes/{orgao['id']}/nomes", json={"nome": "  " + orgao["nome"].upper()}, headers=auth_headers)
    assert r.status_code == 400 and _linhas(parte_nomes, id_parte=orgao["id"]) == []
    # O atendido vira parte (por um processo); o monitor sem acento já mostra os dois.
    processo_sem_caso(client, auth_headers, [{"id_atendido": pessoa["id"], "lado": "representado"}])
    [parte_pessoa] = _linhas(partes, id_atendido=pessoa["id"])
    grafia_orgao = "municipio  ficticio " + orgao["nome"].split()[-1]
    # Incluir o nome vincula na hora a única parte com esse nome.
    assert _monitor(client, auth_headers, grafia_orgao)["parte"] == {"id_parte": orgao["id"], "nome": orgao["nome"], "ativo": True}
    assert _monitor(client, auth_headers, normalizar_chave(pessoa["nome"]))["parte"] == {
        "id_parte": parte_pessoa["id"], "nome": pessoa["nome"], "ativo": True
    }
    # E a sugestão da importação pela origem também.
    _capturar(client, auth_headers, transporte, " ".join(grafia_orgao.split()).upper(), 991003)
    assert [p["id_parte"] for p in _item(client, auth_headers, 991003)["partes_sugeridas"]] == [orgao["id"]]


def test_associar_pelos_dois_caminhos_respeita_papel_e_todas(client, auth_headers, djen, papeis):
    adv = criar_parte(client, auth_headers, nome=_unico("Firma Fictícia Associada"))["parte"]
    pessoa = atendido(client, auth_headers)
    caminhos = {
        "parte": f"/api/partes/{adv['id']}/nomes",
        "atendido": f"/api/atendido/{pessoa['id']}/nomes",
    }
    todas = {**auth_headers, "X-Unidade-Id": "todas"}
    for nome, url in caminhos.items():
        grafia = _unico(f"GRAFIA {nome.upper()}")
        antes = (len(_linhas(parte_nomes)), len(_linhas(partes)), len(_linhas(auditoria_cadastro)))
        # Estagiário fora do caso e "Todas as unidades": recusados, nada gravado.
        assert client.post(url, json={"nome": grafia}, headers=papeis["estag_direito"]["h"]).status_code == 403
        r = client.post(url, json={"nome": grafia}, headers=todas)
        assert r.status_code in (400, 403), r.get_json()
        assert (len(_linhas(parte_nomes)), len(_linhas(partes)), len(_linhas(auditoria_cadastro))) == antes
        # Orientador associa, com auditoria.
        r = client.post(url, json={"nome": grafia}, headers=papeis["orient"]["h"])
        assert r.status_code == 201, r.get_json()
        [variacao] = [n for n in _linhas(parte_nomes) if n["nome"] == grafia]
        [registro] = _linhas(auditoria_cadastro, entidade="parte_nome", id_entidade=variacao["id"])
        assert registro["acao"] == "criar" and registro["origem"] == f"tela_{'partes' if nome == 'parte' else 'atendido'}"
        assert registro["id_usuario"] == papeis["orient"]["id"]


def test_parte_com_atendido_de_outra_unidade_fica_fora_da_sugestao_e_da_busca(
    client, auth_headers, auth_headers_nl, djen, transporte
):
    """Sugestão e busca: parte sem atendido ou com atendido da unidade ativa
    ("Todas": as unidades do usuário). O catálogo continua único no tenant."""
    grafia = _unico("GRAFIA ENTRE UNIDADES").upper()
    pessoa_nl = atendido(client, auth_headers_nl, nome=_unico("Atendida Nova Lima"))
    processo_sem_caso(client, auth_headers_nl, [{"id_atendido": pessoa_nl["id"], "lado": "representado"}])
    [parte_nl] = _linhas(partes, id_atendido=pessoa_nl["id"])
    _variacao(client, auth_headers_nl, parte_nl["id"], grafia)
    avulsa = criar_parte(client, auth_headers, nome=_unico("Avulsa Fictícia"))["parte"]
    _variacao(client, auth_headers, avulsa["id"], grafia)
    todas = {**auth_headers, "X-Unidade-Id": "todas"}

    def busca(h):
        return {c["id_parte"] for c in get_success_data(client.get("/api/partes", headers=h, query_string={"q": grafia}))}

    assert busca(auth_headers) == {avulsa["id"]}
    assert busca(auth_headers_nl) == busca(todas) == {avulsa["id"], parte_nl["id"]}

    # Na inclusão em BH, só a avulsa é sugerível: o vínculo automático é com ela.
    monitor = _monitor(client, auth_headers, grafia)
    assert monitor["parte"]["id_parte"] == avulsa["id"]
    # Vincular à parte de Nova Lima a partir de BH: recusado, vínculo intacto.
    url = f"{BASE}/{monitor['id']}"
    for corpo in ({"id_parte": parte_nl["id"]}, {"id_atendido": pessoa_nl["id"]}):
        r = client.patch(url, json=corpo, headers=auth_headers)
        assert r.status_code == 400 and r.json["error"]["details"]["field"] == "id_parte", r.json
    assert _monitor_por_id(client, todas, monitor["id"])["parte"]["id_parte"] == avulsa["id"]

    _capturar(client, auth_headers, transporte, grafia, 991010)
    assert [p["id_parte"] for p in _item(client, auth_headers, 991010)["partes_sugeridas"]] == [avulsa["id"]]

    # Id forjado da parte de Nova Lima: recusado em BH, nada vinculado.
    importar = "/api/djen/busca-parte/importar"
    corpo = {"ids": [991010], "contexto_ids": [], "lado": "representado"}
    r = client.post(importar, headers=auth_headers, json={**corpo, "id_parte": parte_nl["id"]})
    assert r.status_code == 400 and r.json["error"]["details"]["field"] == "id_parte", r.json
    assert len(_linhas(processo_partes, id_parte=parte_nl["id"])) == 1
    r = client.post(importar, headers=auth_headers, json={**corpo, "id_parte": avulsa["id"]})
    assert r.status_code == 200, r.json


def test_documento_acha_parte_de_outra_unidade_que_o_nome_nao_acha(client, auth_headers, auth_headers_nl):
    """Exceção da restrição (plano §3.5): CPF/CNPJ acha em qualquer unidade do
    tenant, para não duplicar a parte; o nome, só nas unidades visíveis."""
    cpf = cpf_novo()
    pessoa_nl = atendido(client, auth_headers_nl, nome=_unico("Pessoa Documento Nova Lima"), cpf=cpf)
    processo_sem_caso(client, auth_headers_nl, [{"id_atendido": pessoa_nl["id"], "lado": "representado"}])
    [parte_nl] = _linhas(partes, id_atendido=pessoa_nl["id"])

    def busca(**q):
        return get_success_data(client.get("/api/partes", headers=auth_headers, query_string=q))

    assert busca(q=pessoa_nl["nome"]) == []
    [candidata] = busca(documento=cpf)
    assert (candidata["id_parte"], candidata["id_atendido"]) == (parte_nl["id"], pessoa_nl["id"])
    assert candidata["nome"] == pessoa_nl["nome"] and candidata["unidade"]


def _parte_do_monitor(client, h, id):
    return _monitor_por_id(client, h, id)["parte"]


def test_sugestao_segue_o_monitor_da_origem_apos_editar_o_nome(client, auth_headers, djen, transporte):
    """A origem guarda o monitor: editar o nome (ou outro monitor passar a usar a
    grafia antiga) não muda a parte sugerida para o que já foi capturado."""
    grafia = _unico("APELIDO SEM VARIACAO").upper()
    parte = criar_parte(client, auth_headers, nome=_unico("Parte Do Apelido"))["parte"]
    monitor = _monitor(client, auth_headers, grafia)
    assert monitor["parte"] is None
    url = f"{BASE}/{monitor['id']}"
    assert client.patch(url, json={"id_parte": parte["id"]}, headers=auth_headers).status_code == 200
    _capturar(client, auth_headers, transporte, grafia, 991020)
    sugeridas = lambda: [p["id_parte"] for p in _item(client, auth_headers, 991020)["partes_sugeridas"]]  # noqa: E731
    assert sugeridas() == [parte["id"]]
    assert client.patch(url, json={"valor": grafia + " NOVO"}, headers=auth_headers).status_code == 200
    assert sugeridas() == [parte["id"]]
    # A grafia antiga reaproveitada por outro monitor, vinculado a outra parte.
    outra = criar_parte(client, auth_headers, nome=_unico("Outra Do Apelido"))["parte"]
    novo = _monitor(client, auth_headers, grafia)
    assert client.patch(f"{BASE}/{novo['id']}", json={"id_parte": outra["id"]}, headers=auth_headers).status_code == 200
    assert sugeridas() == [parte["id"]]
    assert "id_monitor" not in _item(client, auth_headers, 991020)["origens"][0]


def test_parte_inativa_continua_vinculada_e_pode_ser_desvinculada(client, auth_headers, djen):
    parte = criar_parte(client, auth_headers, nome=_unico("Parte Que Inativa"))["parte"]
    monitor = _monitor(client, auth_headers, _unico("NOME DA INATIVA"))
    url = f"{BASE}/{monitor['id']}"
    assert client.patch(url, json={"id_parte": parte["id"]}, headers=auth_headers).status_code == 200
    r = client.put(f"/api/partes/{parte['id']}", headers=auth_headers, json={"ativo": False})
    assert r.status_code == 200, r.get_json()
    assert _parte_do_monitor(client, auth_headers, monitor["id"]) == {
        "id_parte": parte["id"], "nome": parte["nome"], "ativo": False
    }
    # Vincular de novo a uma inativa é recusado; desvincular, não.
    assert client.patch(url, json={"id_parte": parte["id"]}, headers=auth_headers).status_code == 400
    assert client.patch(url, json={"id_parte": None}, headers=auth_headers).status_code == 200
    assert _parte_do_monitor(client, auth_headers, monitor["id"]) is None


def test_parte_de_atendido_de_outra_unidade_aparece_sem_nome(client, auth_headers, auth_headers_nl, djen):
    pessoa_nl = atendido(client, auth_headers_nl, nome=_unico("Atendida Que Muda"))
    monitor = _monitor(client, auth_headers_nl, _unico("NOME DE NOVA LIMA"))
    url = f"{BASE}/{monitor['id']}"
    assert client.patch(url, json={"id_atendido": pessoa_nl["id"]}, headers=auth_headers_nl).status_code == 200
    [parte_nl] = _linhas(partes, id_atendido=pessoa_nl["id"])
    todas = {**auth_headers, "X-Unidade-Id": "todas"}
    assert _parte_do_monitor(client, todas, monitor["id"]) == {
        "id_parte": parte_nl["id"], "nome": pessoa_nl["nome"], "ativo": True
    }
    # Atendido passa para BH: em Nova Lima o vínculo aparece, sem o nome.
    from .conftest import UNIDADE_BH
    from gestaolegal.database.tables import atendidos
    session = db.get_session()
    with sem_tenant("teste: atendido muda de unidade"):
        session.execute(update(atendidos).where(atendidos.c.id == pessoa_nl["id"]).values(unidade_id=UNIDADE_BH))
        session.commit()
    assert _parte_do_monitor(client, auth_headers_nl, monitor["id"]) == {
        "id_parte": parte_nl["id"], "nome": None, "ativo": True
    }
    assert client.patch(url, json={"id_parte": None}, headers=auth_headers_nl).status_code == 200


def test_editar_variacao_nao_leva_monitor_vinculado_a_outra_parte(client, auth_headers, djen):
    grafia = _unico("VARIACAO DISPUTADA").upper()
    a = criar_parte(client, auth_headers, nome=_unico("Parte A Variação"))["parte"]
    b = criar_parte(client, auth_headers, nome=_unico("Parte B Variação"))["parte"]
    _variacao(client, auth_headers, a["id"], grafia)
    monitor = _monitor(client, auth_headers, grafia)
    assert monitor["parte"]["id_parte"] == a["id"]
    nomes_a = f"/api/partes/{a['id']}/nomes"
    [variacao] = get_success_data(client.get(nomes_a, headers=auth_headers))
    assert variacao["monitor"]["id"] == monitor["id"]
    url = f"{BASE}/{monitor['id']}"
    assert client.patch(url, json={"id_parte": b["id"]}, headers=auth_headers).status_code == 200
    # A ficha de A deixa de tratar o monitor de B como seu.
    [variacao] = get_success_data(client.get(nomes_a, headers=auth_headers))
    assert variacao["monitor"] is None
    r = client.put(f"{nomes_a}/{variacao['id']}", json={"nome": grafia + " EDITADA"}, headers=auth_headers)
    assert r.status_code == 200, r.get_json()
    depois = _monitor_por_id(client, auth_headers, monitor["id"])
    assert depois["valor"] == grafia and depois["parte"]["id_parte"] == b["id"]
    # E remover a variação de A não esbarra no monitor de B.
    assert client.delete(f"{nomes_a}/{variacao['id']}", headers=auth_headers).status_code == 200
    assert _monitor_por_id(client, auth_headers, monitor["id"])["valor"] == grafia


def test_sugestao_respeita_os_tribunais_do_monitor(client, auth_headers, djen, transporte):
    """Busca manual sem tribunal pelo nome monitorado só no TRF6: a publicação do
    TRT3 não recebe a parte do vínculo desse monitor; a do TRF6, sim."""
    grafia = _unico("NOME ORIGEM SINTETICA").upper()
    sentinela = criar_parte(client, auth_headers, nome=_unico("Sentinela Sintética Avulsa"))["parte"]
    r = client.post(BASE, headers=auth_headers, json={"tipo": "parte", "valor": grafia, "tribunais": ["TRF6"]})
    assert r.status_code == 201, r.get_json()
    [monitor] = get_success_data(client.get(BASE, headers=auth_headers, query_string={"tipo": "parte", "valor": grafia}))["items"]
    assert client.patch(f"{BASE}/{monitor['id']}", json={"id_parte": sentinela["id"]}, headers=auth_headers).status_code == 200
    transporte.por_parte[grafia] = [
        item_djen(991031, numero_cnj_novo(), tribunal="TRT3"),
        item_djen(991032, numero_cnj_novo(), tribunal="TRF6"),
    ]
    r = client.post(BASE + "/buscar", headers=auth_headers, json=dict(
        tipo="parte", valor=grafia, de="2026-11-01", ate="2026-11-20"))
    assert r.status_code == 200, r.get_json()
    assert _item(client, auth_headers, 991031)["partes_sugeridas"] == []
    assert [p["id_parte"] for p in _item(client, auth_headers, 991032)["partes_sugeridas"]] == [sentinela["id"]]


def test_filtros_da_aba_monitorados(client, auth_headers, djen):
    """Texto (sem acento, caixa nem pontuação do CNJ), situação, "sem parte" e
    "cadastro automático" filtram no servidor; os contadores das abas, não."""
    from gestaolegal.database.tables import djen_monitoramentos

    def pagina(**args):
        return get_success_data(client.get(BASE, headers=auth_headers, query_string=args))

    def valores(**args):
        return sorted(i["valor"] for i in pagina(per_page=100, **args)["items"])

    livre, ligado = _unico("FILTRO JOSE LIVRE"), _unico("FILTRO JOSE LIGADO")
    for grafia in (livre, ligado):
        r = client.post(BASE, headers=auth_headers, json={"tipo": "parte", "valor": grafia, "tribunais": ["TJMG"]})
        assert r.status_code == 201, r.get_json()
    ids = {m["valor"]: m["id"] for m in pagina(tipo="parte", q="filtro jose", per_page=100)["items"]}
    banco = criar_parte(client, auth_headers, tipo="juridica", nome=_unico("Banco Filtro"))["parte"]
    url = f"{BASE}/{ids[ligado]}"
    assert client.patch(url, json={"id_parte": banco["id"]}, headers=auth_headers).status_code == 200
    assert client.patch(url, json={"ativo": False}, headers=auth_headers).status_code == 200

    assert valores(tipo="parte", q="  Filtro  José ") == sorted([livre, ligado])
    assert valores(tipo="parte", q="filtro jose", ativo="true") == [livre]
    assert valores(tipo="parte", q="filtro jose", ativo="false") == [ligado]
    assert valores(tipo="parte", q="filtro jose", sem_parte="1") == [livre]
    # Dígitos no meio de texto não viram busca só por número (nem perdem % e _).
    numerado = _unico("FILTRO EMPRESA 123")
    assert client.post(BASE, headers=auth_headers, json={"tipo": "parte", "valor": numerado, "tribunais": ["TJMG"]}).status_code == 201
    assert valores(tipo="parte", q="filtro empresa 123") == [numerado]
    for q in ("INEXISTENTE 123", "123%_", "100%_"):
        assert valores(tipo="parte", q=q) == [], q

    manual, auto = numero_cnj_novo(), numero_cnj_novo()
    for numero in (manual, auto):
        assert client.post(BASE, headers=auth_headers, json={"tipo": "processo", "valor": numero}).status_code == 201
    session = db.get_session()
    with sem_tenant("teste: monitor de cadastro automático"):
        session.execute(update(djen_monitoramentos).where(djen_monitoramentos.c.valor == auto).values(automatico=True))
        session.commit()
    mascarado = f"{manual[:7]}-{manual[7:9]}.{manual[9:13]}"
    assert valores(tipo="processo", q=mascarado) == [manual]
    assert valores(tipo="processo", q=auto, automatico="1") == [auto]
    assert valores(tipo="processo", q=manual, automatico="1") == []

    for oab in ("987123/MG", "987123/SP"):
        assert client.post(BASE, headers=auth_headers, json={"tipo": "oab", "valor": oab}).status_code == 201
    assert valores(tipo="oab", q="987123/mg") == ["987123/MG"]
    assert valores(tipo="oab", q="987.123") == ["987123/MG", "987123/SP"]
    assert valores(tipo="oab", q="987123/%") == []

    # Os contadores das abas de tipo não mudam com o filtro.
    sem_filtro, filtrada = pagina(tipo="parte"), pagina(tipo="parte", q="filtro jose", sem_parte="1")
    assert filtrada["total"] == 1
    assert (filtrada["totais"], filtrada["ativos"]) == (sem_filtro["totais"], sem_filtro["ativos"])
