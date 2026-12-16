# ruff: noqa: F811
"""Sugestão de relevância do DJEN (docs/plano-djen-sugestao-relevancia.md).

Dados sintéticos: textos, nomes e números inventados.
"""

import json
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import func, insert, select, update

from gestaolegal.database.session import get_session
from gestaolegal.database.tables import (
    djen_classificacao_historico,
    djen_comunicacoes,
    djen_monitoramentos,
    djen_publicacao_origens,
    djen_publicacoes as publicacoes,
    djen_sugestao_modelos,
    djen_sugestao_treinos,
    djen_sugestoes,
)
from gestaolegal.exceptions import ValidationException
from gestaolegal.repositories.djen_acervo_repository import DjenAcervoRepository
from gestaolegal.repositories.djen_sugestao_repository import hash_texto
from gestaolegal.services import djen_sugestao_service as svc
from gestaolegal.services.djen_sugestao_service import DjenSugestaoService
from gestaolegal.utils.request_context import contexto_tenant
from scripts import processar_djen_modelos as worker

from .conftest import TENANT_DAJ, UNIDADE_BH, UNIDADE_NL, get_success_data
from .test_djen_api import djen  # noqa: F401
from .test_partes_processo import papeis  # noqa: F401

NOME = "Fulana de Tal Ficticia"
POSITIVO = "intimacao audiencia conciliacao assistida prazo contestacao pensao alimenticia"
NEGATIVO = "licitacao pregao fornecedor contrato aditivo empenho tomada precos"


def cnj(n):
    return f"{n:020d}"


class Banco:
    """Atalho para gravar no tenant da DAJ dentro de um contexto de request."""

    def __init__(self, app):
        self.app = app

    def __enter__(self):
        self._ctx = self.app.test_request_context()
        self._ctx.__enter__()
        self._tenant = contexto_tenant(TENANT_DAJ)
        self._tenant.__enter__()
        return get_session()

    def __exit__(self, *exc):
        get_session().commit()
        self._tenant.__exit__(*exc)
        self._ctx.__exit__(*exc)


def publicar(sessao, id_djen, processo, texto, unidade=UNIDADE_BH, data=date(2026, 11, 1), destinatario=NOME,
             via="nome", estimada=False):
    acervo = DjenAcervoRepository()
    pid = acervo.guardar(dict(
        id_djen=id_djen, numero_processo=cnj(processo), data_disponibilizacao=data, texto_plano=texto,
        destinatarios=[{"nome": destinatario, "polo": "A"}], sigla_tribunal="TJMG", capturada_em=datetime.now(),
        ativo=True,
    ))
    acervo.dar_acesso(pid, unidade, "parte")
    if via:
        sessao.execute(insert(djen_publicacao_origens).values(
            id_publicacao=pid, tipo=via, valor=NOME if via == "nome" else ("123456MG" if via == "oab" else cnj(processo)),
            automatica=True, estimada=estimada, registrada_em=datetime.now(), unidade_id=unidade, tenant_id=TENANT_DAJ,
        ))
    return pid


def decidir(sessao, pid, rotulo, origem, unidade=UNIDADE_BH):
    situacao = "vinculada" if rotulo == "relevante" else "descartada"
    sessao.execute(insert(djen_comunicacoes).values(
        id_publicacao=pid, situacao=situacao, unidade_id=unidade, tenant_id=TENANT_DAJ,
    ))
    DjenAcervoRepository().classificar(pid, rotulo, origem, None)


def monitorar(sessao, unidade=UNIDADE_BH):
    sessao.execute(insert(djen_monitoramentos).values(
        tipo="parte", valor=NOME.upper(), tribunais=["TJMG"], criado_em=datetime.now(),
        unidade_id=unidade, tenant_id=TENANT_DAJ,
    ))


def semear_suficiente(app, processos=40, por_processo=6, base=700000):
    """Processos pares interessam, ímpares não; 1 em 6 por OAB automática.

    Datas crescentes por processo: o teste por data tem processos novos das duas classes.
    """
    with Banco(app) as sessao:
        monitorar(sessao)
        for k in range(processos):
            relevante = k % 2 == 0
            for j in range(por_processo):
                i = k * por_processo + j
                texto = f"{POSITIVO if relevante else NEGATIVO} ref{i} lote{k}"
                automatico = relevante and j == 0
                pid = publicar(sessao, base + i, k + 1, texto, data=date(2026, 6, 1) + timedelta(days=k),
                               via="oab" if automatico else "nome")
                origem = "vinculo_automatico" if automatico else ("busca_parte" if relevante else "descarte")
                decidir(sessao, pid, "relevante" if relevante else "irrelevante", origem)


def treinar_api(client, headers):
    r = client.post("/api/djen/sugestao/treinar", headers=headers, json={})
    assert r.status_code == 202, r.json
    return get_success_data(r)


def executar_fila(app):
    """Treina o próximo da fila no próprio processo e pontua até acabar."""
    with Banco(app):
        item = DjenSugestaoService().proximo_na_fila()
        treino = dict(item) if item else None
    if treino:
        worker.executar_item(app, TENANT_DAJ, treino["unidade_id"], treino["id"], treino["token"])
    while worker.executar_item(app, TENANT_DAJ, UNIDADE_BH):
        pass
    return treino


def situacao(client, headers):
    r = client.get("/api/djen/sugestao", headers=headers)
    assert r.status_code == 200, r.json
    return r


def acervo(client, headers, **filtros):
    r = client.get("/api/djen/acervo", headers=headers, query_string={"per_page": 100, **filtros})
    assert r.status_code == 200, r.json
    return get_success_data(r)


def contar(app, tabela):
    with Banco(app) as sessao:
        return sessao.execute(select(func.count()).select_from(tabela).where(tabela.c.tenant_id == TENANT_DAJ)).scalar_one()


# --- regras puras -----------------------------------------------------------


def _linha(i, rotulo="relevante", origem="busca_parte", texto=None, processo=None, destinatario=NOME):
    return dict(
        id=i, texto_plano=texto if texto is not None else f"texto {i}", numero_processo=cnj(processo or i),
        data_disponibilizacao=date(2026, 11, 1), destinatarios=[{"nome": destinatario}],
        rotulo=rotulo, origem=origem, rotulado_em=None,
    )


def test_regras_de_rotulo_e_elegibilidade():
    retrato = dict(
        monitores=[dict(id=1, valor="  fulana DE tal fictícia ")],
        rotulos=[
            _linha(1),  # nome, exata
            _linha(2, origem="classificacao"),  # tela antiga: fora
            _linha(3, texto="   "),  # sem texto
            _linha(4, rotulo="irrelevante", origem="descarte"),  # só processo, cita o nome
            _linha(5, rotulo="relevante", origem="vinculo_manual"),  # só processo, cita o nome
            _linha(6, rotulo="irrelevante", origem="descarte", destinatario="Outra Pessoa"),  # processo sem o nome
            _linha(7, origem="vinculo_automatico"),  # OAB estimada ("contém")
            _linha(8, texto="texto 1", processo=99),  # texto idêntico ao 1 noutro processo
            _linha(9),  # sem origem nenhuma
        ],
        origens={
            1: [dict(tipo="nome", estimada=False)],
            2: [dict(tipo="nome", estimada=False)],
            3: [dict(tipo="nome", estimada=False)],
            4: [dict(tipo="processo", estimada=False)],
            5: [dict(tipo="processo", estimada=False)],
            6: [dict(tipo="processo", estimada=False)],
            7: [dict(tipo="oab", estimada=True)],
            8: [dict(tipo="nome", estimada=False)],
        },
    )
    exemplos, excluidos, _ = svc.preparar_exemplos(retrato)
    por_id = {x["id"]: x for x in exemplos}
    assert set(por_id) == {1, 4, 5, 7}
    assert por_id[4]["via"] == por_id[5]["via"] == "processo_cita_nome"  # simétrico nas duas classes
    assert (por_id[1]["exatidao"], por_id[7]["exatidao"]) == ("exata", "estimada")
    assert (por_id[1]["humana"], por_id[7]["humana"]) == (True, False)
    assert excluidos == dict(rotulo_tela_antiga=1, sem_texto=1, processo_sem_nome_monitorado=1,
                             texto_repetido=1, sem_origem=1)


def test_um_processo_nao_passa_de_dez_por_cento_e_so_perde_automaticos():
    rotulos = [_linha(i, processo=1 + (i % 20)) for i in range(100)]
    # Processo 500: 30 automáticos e 5 humanos.
    rotulos += [_linha(1000 + i, origem="vinculo_automatico", processo=500) for i in range(30)]
    rotulos += [_linha(2000 + i, processo=500) for i in range(5)]
    origens = {x["id"]: [dict(tipo="nome", estimada=False)] for x in rotulos}
    exemplos, excluidos, fatias = svc.preparar_exemplos(dict(monitores=[], rotulos=rotulos, origens=origens))
    do_500 = [x for x in exemplos if x["grupo"] == cnj(500)]
    # O teto vale sobre a base final, não sobre o total antes do corte.
    assert len(do_500) <= svc.FATIA_MAXIMA * len(exemplos)
    assert fatias["maior_processo_depois"] <= svc.FATIA_MAXIMA
    assert sum(x["humana"] for x in do_500) == 5
    assert excluidos["limite_por_processo"] == 35 - len(do_500)
    assert fatias["maior_processo_antes"] > fatias["maior_processo_depois"]
    # Determinístico: mesma entrada, mesma amostra.
    de_novo, _, _ = svc.preparar_exemplos(dict(monitores=[], rotulos=rotulos, origens=origens))
    assert [x["id"] for x in de_novo] == [x["id"] for x in exemplos]


def test_artefato_json_pontua_igual_ao_pipeline():
    textos = [f"{POSITIVO} {i}" for i in range(30)] + [f"{NEGATIVO} {i}" for i in range(30)]
    y = [1] * 30 + [0] * 30
    modelo = svc.pipeline().fit(textos, y)
    artefato = json.loads(json.dumps(svc.artefato_de(modelo)))  # só JSON, nada de pickle
    novos = ["audiencia de conciliacao marcada", "pregao eletronico do fornecedor", "palavra inedita"]
    esperado = modelo.predict_proba(novos)[:, 1]
    assert svc.pontuar(artefato, novos) == pytest.approx(list(esperado), abs=1e-9)
    # Mesma base, mesmo modelo; o vocabulário vem só dos textos de treino.
    assert svc.artefato_de(svc.pipeline().fit(textos, y)) == artefato
    assert "inedita" not in artefato["vocabulario"]


# --- fila, treino e métricas -----------------------------------------------


def test_insuficiente_mostra_o_que_falta_e_nao_reenfileira(app, client, auth_headers, djen):
    with Banco(app) as sessao:
        for i in range(30):
            pid = publicar(sessao, 600000 + i, i + 1, f"{POSITIVO} {i}")
            decidir(sessao, pid, "relevante", "busca_parte")
    faltam = {f["chave"] for f in get_success_data(situacao(client, auth_headers))["faltam"]}
    assert {"exemplos", "nao_interessa", "humanos_nao_interessa"} <= faltam
    treinar_api(client, auth_headers)
    executar_fila(app)
    dados = get_success_data(situacao(client, auth_headers))
    [ultimo] = dados["treinos"]
    assert ultimo["status"] == "insuficiente" and ultimo["etapa"] == "Exemplos insuficientes"
    assert ultimo["metricas"]["insuficiente"]["faltam"]
    assert dados["modelo"] is None and dados["treino_ativo"] is None
    assert contar(app, djen_sugestao_modelos) == 0
    # O gatilho automático não entra em laço depois do insuficiente.
    with Banco(app):
        assert DjenSugestaoService().avaliar_gatilho(UNIDADE_BH) is None


def test_treino_completo_metricas_e_resposta_sem_manifesto(app, client, auth_headers, djen):
    semear_suficiente(app)
    assert get_success_data(situacao(client, auth_headers))["faltam"] == []
    pedido = treinar_api(client, auth_headers)
    assert "token" not in pedido and "manifesto" not in pedido
    # Um treino por unidade: o segundo pedido é recusado.
    r = client.post("/api/djen/sugestao/treinar", headers=auth_headers, json={})
    assert r.status_code == 409, r.json
    executar_fila(app)

    r = situacao(client, auth_headers)
    assert "manifesto" not in r.get_data(as_text=True) and "token" not in r.get_data(as_text=True)
    dados = get_success_data(r)
    assert dados["modelo"] and dados["treino_ativo"] is None
    # Datas em ISO: a tela não lê o formato HTTP do jsonify.
    datetime.fromisoformat(dados["modelo"]["criado_em"])
    for campo in ("solicitado_em", "iniciado_em", "finalizado_em"):
        datetime.fromisoformat(dados["treinos"][0][campo])
    metricas = dados["modelo"]["metricas"]
    cont = metricas["contagens"]
    assert cont["exemplos"] == 240 and cont["processos"] == 40
    avaliacao = metricas["avaliacao"]
    automaticos = 20  # um por processo par
    # Nota principal: só decisões de pessoas, por nome/OAB.
    assert avaliacao["principal"]["n"] == 240 - automaticos
    assert avaliacao["automatico"]["n"] == automaticos
    assert avaliacao["por_origem"]["vinculo_automatico"]["n"] == automaticos
    assert avaliacao["por_via"]["oab"]["n"] == automaticos
    ref = avaliacao["referencia_sempre_interessa"]
    assert ref["precisao"]["de"] == avaliacao["principal"]["n"]
    assert metricas["por_data"]["disponivel"] is True, metricas["por_data"]
    assert metricas["por_data"]["teste"] >= 40
    assert avaliacao["principal"]["precisao"]["acertos"] == avaliacao["principal"]["precisao"]["de"]
    # Manifesto interno: cada exemplo com a dobra; processos não se repartem entre dobras.
    with Banco(app) as sessao:
        manifesto = sessao.execute(select(djen_sugestao_treinos.c.manifesto).where(djen_sugestao_treinos.c.tenant_id == TENANT_DAJ)).scalar_one()
    dobras = {}
    for x in manifesto["exemplos"]:
        dobras.setdefault(x["grupo"], set()).add(x["dobra"])
    assert all(len(v) == 1 for v in dobras.values())
    assert manifesto["versoes"]["scikit_learn"]


def test_inferencia_selo_filtro_ordem_e_texto_alterado(app, client, auth_headers, auth_headers_nl, djen):
    semear_suficiente(app)
    with Banco(app) as sessao:
        boa = publicar(sessao, 1, 9001, f"{POSITIVO} nova", data=date(2026, 12, 1))
        ruim = publicar(sessao, 2, 9002, f"{NEGATIVO} nova", data=date(2026, 12, 2))
        vazia = publicar(sessao, 3, 9003, "", data=date(2026, 12, 3))
        # Decidida em Nova Lima: em BH não recebe sugestão.
        alheia = publicar(sessao, 4, 9004, f"{POSITIVO} alheia", data=date(2026, 12, 4))
        DjenAcervoRepository().dar_acesso(alheia, UNIDADE_NL, "parte")
        decidir(sessao, alheia, "irrelevante", "descarte", unidade=UNIDADE_NL)
    # Sem modelo: filtro e ordem ignorados, item sem selo.
    pagina = acervo(client, auth_headers, sugestao="interessa", ordem="sugestao")
    assert pagina["sugestao"] == {"ativa": False, "atualizando": False}
    assert "sugestao" not in pagina["items"][0]
    assert pagina["total"] == 244

    treinar_api(client, auth_headers)
    executar_fila(app)
    pagina = acervo(client, auth_headers)
    assert pagina["sugestao"] == {"ativa": True, "atualizando": False}
    selo = {x["id"]: x["sugestao"] for x in pagina["items"]}
    assert (selo[boa], selo[ruim], selo[vazia], selo[alheia]) == ("interessa", "nao_interessa", None, None)
    # Decididas nunca recebem sugestão gravada.
    with Banco(app) as sessao:
        pontuadas = set(sessao.execute(select(djen_sugestoes.c.id_publicacao).where(djen_sugestoes.c.tenant_id == TENANT_DAJ)).scalars())
    assert pontuadas == {boa, ruim, vazia}

    ids = lambda **f: [x["id"] for x in acervo(client, auth_headers, **f)["items"]]  # noqa: E731
    assert ids(sugestao="interessa") == [boa]
    assert ids(sugestao="nao_interessa") == [ruim]
    sem = acervo(client, auth_headers, sugestao="sem")
    assert sem["total"] == 244 - 2 and vazia in {x["id"] for x in sem["items"]}
    assert ids(ordem="sugestao")[:2] == [boa, ruim]
    r = client.get("/api/djen/acervo", headers=auth_headers, query_string={"sugestao": "talvez"})
    assert r.status_code == 400
    # Outra unidade, sem modelo próprio: nada de sugestão.
    assert acervo(client, auth_headers_nl)["sugestao"]["ativa"] is False

    # Texto alterado na recaptura: a sugestão some até o worker refazer.
    with Banco(app):
        DjenAcervoRepository().guardar(dict(id_djen=1, numero_processo=cnj(9001), data_disponibilizacao=date(2026, 12, 1), texto_plano=f"{NEGATIVO} trocado"))
    assert {x["id"]: x["sugestao"] for x in acervo(client, auth_headers)["items"]}[boa] is None
    assert acervo(client, auth_headers)["sugestao"]["atualizando"] is True
    executar_fila(app)
    assert {x["id"]: x["sugestao"] for x in acervo(client, auth_headers)["items"]}[boa] == "nao_interessa"

    # Decidir a publicação tira o selo.
    with Banco(app) as sessao:
        decidir(sessao, ruim, "irrelevante", "descarte")
    assert {x["id"]: x["sugestao"] for x in acervo(client, auth_headers)["items"]}[ruim] is None


def test_upsert_nao_rebaixa_sugestao_de_modelo_mais_novo(app, djen):
    with Banco(app) as sessao:
        pid = publicar(sessao, 5, 9005, POSITIVO)
        for mid in (1, 2):
            sessao.execute(insert(djen_sugestao_treinos).values(
                id=mid, token=str(mid), motivo="manual", status="concluido", etapa="Concluído", logs=[],
                solicitado_em=datetime.now(), unidade_id=UNIDADE_BH, tenant_id=TENANT_DAJ))
            sessao.execute(insert(djen_sugestao_modelos).values(
                id=mid, treino_id=mid, criado_em=datetime.now(), artefato={}, metricas={}, unidade_id=UNIDADE_BH, tenant_id=TENANT_DAJ))
    linha = lambda score, texto=POSITIVO: dict(id_publicacao=pid, score=score, texto_hash=hash_texto(texto))  # noqa: E731
    gravada = lambda sessao: sessao.execute(  # noqa: E731
        select(djen_sugestoes.c.modelo_id, djen_sugestoes.c.score, djen_sugestoes.c.texto_hash)
        .where(djen_sugestoes.c.tenant_id == TENANT_DAJ)).one()
    with Banco(app):
        repo = DjenSugestaoService()
        assert repo.gravar_sugestoes(UNIDADE_BH, 2, [linha(0.9)]) == 1
        repo.gravar_sugestoes(UNIDADE_BH, 1, [linha(0.1)])
    with Banco(app) as sessao:
        assert gravada(sessao) == (2, 0.9, hash_texto(POSITIVO))
        # O texto mudou sem passar pela recaptura: o score do texto antigo é
        # recusado, e o mesmo modelo pode regravar sobre o texto novo.
        sessao.execute(update(publicacoes).where(publicacoes.c.id == pid, publicacoes.c.tenant_id == TENANT_DAJ).values(texto_plano=NEGATIVO))
    with Banco(app):
        repo = DjenSugestaoService()
        assert repo.gravar_sugestoes(UNIDADE_BH, 2, [linha(0.7)]) == 0
        assert repo.gravar_sugestoes(UNIDADE_BH, 2, [linha(0.2, NEGATIVO)]) == 1
    with Banco(app) as sessao:
        assert gravada(sessao) == (2, 0.2, hash_texto(NEGATIVO))


def test_recaptura_preserva_a_sugestao_de_publicacao_decidida(app, djen):
    """Texto novo apaga a sugestão só onde a publicação ainda espera decisão."""
    with Banco(app) as sessao:
        pids = [publicar(sessao, 20 + i, 9200 + i, f"{POSITIVO} {i}") for i in range(4)]
        sessao.execute(insert(djen_sugestao_treinos).values(
            id=1, token="1", motivo="manual", status="concluido", etapa="Concluído", logs=[],
            solicitado_em=datetime.now(), unidade_id=UNIDADE_BH, tenant_id=TENANT_DAJ))
        sessao.execute(insert(djen_sugestao_modelos).values(
            id=1, treino_id=1, criado_em=datetime.now(), artefato={}, metricas={}, unidade_id=UNIDADE_BH, tenant_id=TENANT_DAJ))
    with Banco(app):
        DjenSugestaoService().gravar_sugestoes(
            UNIDADE_BH, 1, [dict(id_publicacao=pid, score=0.9, texto_hash=hash_texto(f"{POSITIVO} {i}")) for i, pid in enumerate(pids)])
    with Banco(app) as sessao:
        decidir(sessao, pids[0], "irrelevante", "descarte")
        decidir(sessao, pids[1], "relevante", "busca_parte")
        DjenAcervoRepository().dar_acesso(pids[2], UNIDADE_NL, "parte")
        decidir(sessao, pids[2], "irrelevante", "descarte", unidade=UNIDADE_NL)
    with Banco(app):
        for i in range(4):
            DjenAcervoRepository().guardar(dict(id_djen=20 + i, numero_processo=cnj(9200 + i),
                                                data_disponibilizacao=date(2026, 11, 1), texto_plano=f"{NEGATIVO} {i}"))
    with Banco(app) as sessao:
        restantes = set(sessao.execute(select(djen_sugestoes.c.id_publicacao).where(djen_sugestoes.c.tenant_id == TENANT_DAJ)).scalars())
    assert restantes == set(pids[:3])


def test_minimos_e_teto_na_base_final():
    # 900 automáticos num processo, 100 decisões de pessoas em outros 100.
    rotulos = [_linha(i + 1, processo=i + 1) for i in range(100)]
    rotulos += [_linha(1000 + i, origem="vinculo_automatico", processo=500) for i in range(900)]
    origens = {x["id"]: [dict(tipo="nome", estimada=False)] for x in rotulos}
    exemplos, _, fatias = svc.preparar_exemplos(dict(monitores=[], rotulos=rotulos, origens=origens))
    do_500 = sum(x["grupo"] == cnj(500) for x in exemplos)
    assert do_500 <= svc.FATIA_MAXIMA * len(exemplos)
    assert fatias["maior_processo_depois"] <= svc.FATIA_MAXIMA
    assert sum(x["humana"] for x in exemplos) == 100 and fatias["acima_do_teto_por_humanos"] == 0
    # Só decisões de pessoas acima do teto: ficam todas, e a fatia diz isso.
    rotulos = [_linha(i + 1, origem="vinculo_automatico", processo=i + 1) for i in range(100)]
    rotulos += [_linha(1000 + i, processo=500) for i in range(50)]
    origens = {x["id"]: [dict(tipo="nome", estimada=False)] for x in rotulos}
    exemplos, _, fatias = svc.preparar_exemplos(dict(monitores=[], rotulos=rotulos, origens=origens))
    assert sum(x["grupo"] == cnj(500) for x in exemplos) == 50
    assert fatias["acima_do_teto_por_humanos"] == 1


@pytest.mark.parametrize("por_classe", [0, 9, 10])
def test_minimo_de_pessoas_conta_so_a_populacao_da_nota_principal(por_classe):
    """Decisões de pessoas por processo que cita o nome ficam fora da nota
    principal e, por isso, fora do mínimo de 10 por classe."""
    rotulos, origens, i = [], {}, 0
    for rotulo in ("relevante", "irrelevante"):
        humana = "busca_parte" if rotulo == "relevante" else "descarte"
        for origem, tipo, n in (("vinculo_automatico", "nome", 120), (humana, "processo", 60), (humana, "nome", por_classe)):
            for _ in range(n):
                i += 1
                rotulos.append(_linha(i, rotulo=rotulo, origem=origem, processo=1 + i % 90))
                origens[i] = [dict(tipo=tipo, estimada=False)]
    exemplos, _, _ = svc.preparar_exemplos(dict(monitores=[dict(id=1, valor=NOME)], rotulos=rotulos, origens=origens))
    assert sum(x["via"] == "processo_cita_nome" and x["humana"] for x in exemplos) == 120
    cont = svc.contagens(exemplos)
    assert (cont["humanos_interessa"], cont["humanos_nao_interessa"]) == (por_classe, por_classe)
    faltam = {f["chave"] for f in svc.faltas(cont)}
    assert faltam == (set() if por_classe >= 10 else {"humanos_interessa", "humanos_nao_interessa"})
    previsto = [True] * len(exemplos)
    assert svc._grupos_de_medida(exemplos, previsto)["principal"]["n"] == 2 * por_classe


def test_poucos_olha_o_denominador_e_classe_minoritaria_reprova():
    assert svc.medidas([(True, True)] + [(False, False)] * 100)["poucos"] is True
    assert svc.medidas([(True, True)] * 20 + [(False, True)] * 5 + [(False, False)] * 80)["poucos"] is False
    cont = dict(exemplos=300, interessa=251, nao_interessa=49, processos=40, processos_interessa=35,
                processos_nao_interessa=4, humanos_interessa=30, humanos_nao_interessa=30)
    assert {f["chave"] for f in svc.faltas(cont)} == {"nao_interessa", "processos_nao_interessa"}


def _exemplo(i, rotulo, grupo, texto=None, data=date(2026, 11, 1)):
    return dict(id=i, texto=texto or f"{POSITIVO if rotulo == 'relevante' else NEGATIVO} {i}", rotulo=rotulo,
                grupo=cnj(grupo), data=data, humana=True, via="nome", origem="busca_parte", exatidao="exata")


def test_validacao_por_processo_recusa_distribuicao_ruim_e_aprende_vocabulario_por_dobra(monkeypatch):
    # Todo o interessa num só processo: a rodada que o testa treina sem a classe.
    concentrado = [_exemplo(i, "relevante", 1) for i in range(60)] + [_exemplo(100 + i, "irrelevante", 2 + i % 40) for i in range(160)]
    with pytest.raises(svc.Insuficiente) as erro:
        svc.validacao_cruzada(concentrado)
    assert erro.value.contagens["detalhe"]
    # Cada rodada aprende o vocabulário só com os textos de treino dela.
    from sklearn.feature_extraction.text import TfidfVectorizer

    vistos = []
    original = TfidfVectorizer.fit_transform

    def registrar(self, textos, y=None):
        vistos.append(set(textos))
        return original(self, textos, y)

    monkeypatch.setattr(TfidfVectorizer, "fit_transform", registrar)
    exemplos = [_exemplo(i, "relevante" if (i // 4) % 2 == 0 else "irrelevante", 1 + i // 4, texto=f"{POSITIVO if (i // 4) % 2 == 0 else NEGATIVO} exclusivo{i // 4}") for i in range(240)]
    _, dobras = svc.validacao_cruzada(exemplos)
    assert len(vistos) == svc.DOBRAS
    for k in range(svc.DOBRAS):
        teste = {x["texto"] for x, d in zip(exemplos, dobras) if d == k}
        treino = {x["texto"] for x, d in zip(exemplos, dobras) if d != k}
        assert treino in vistos and not (teste & treino)


def test_teste_por_data_com_datas_empatadas_e_treino_curto():
    empatadas = [_exemplo(i, "relevante" if i % 2 else "irrelevante", 1 + i // 4) for i in range(240)]
    r = svc.teste_por_data(empatadas)
    assert r["disponivel"] is False and r["treino"] == r["teste"] == 0 and "20%" in r["motivo"]
    # Recorte: as datas mais recentes, inteiras, sem passar de 20%.
    datas = [_exemplo(i, "relevante" if i % 2 else "irrelevante", 1 + i, data=date(2026, 6, 1) + timedelta(days=i // 4)) for i in range(266)]
    r = svc.teste_por_data(datas)
    recentes = sum(x["data"] >= date.fromisoformat(r["corte"]) for x in datas)
    assert recentes <= 0.2 * len(datas) and recentes + 4 > 0.2 * len(datas)
    curto = [_exemplo(i, "relevante" if i % 2 else "irrelevante", 1 + i // 4, data=date(2026, 6, 1)) for i in range(50)]
    curto += [_exemplo(1000 + i, "relevante" if i % 2 else "irrelevante", 500 + i // 4, data=date(2026, 7, 1) + timedelta(days=i)) for i in range(30)]
    r = svc.teste_por_data(curto)
    assert r["disponivel"] is False and r["treino"] < 100


def test_fencing_expiracao_e_fila_liberada(app, djen):
    with Banco(app):
        servico = DjenSugestaoService()
        tid = servico.solicitar(UNIDADE_BH, "manual")
        token = servico.treino(tid)["token"]
        assert servico.assumir(tid, "outro-token") is False
        assert servico.assumir(tid, token) is True
        assert servico.assumir(tid, token) is False  # já executando
        with pytest.raises(Exception):
            servico.registrar_etapa(tid, "outro-token", "x", 1, "x")
    with Banco(app) as sessao:
        sessao.execute(update(djen_sugestao_treinos).where(djen_sugestao_treinos.c.tenant_id == TENANT_DAJ).values(iniciado_em=datetime.now() - timedelta(minutes=16)))
    with Banco(app):
        servico = DjenSugestaoService()
        assert servico.expirar() == 1
        treino = servico.treino(tid)
        assert treino["status"] == "erro" and treino["ativo"] is None
        # A execução antiga não escreve mais nada.
        with pytest.raises(Exception):
            servico.registrar_etapa(tid, token, "x", 1, "x")
        assert servico.finalizar(tid, token, "erro", "x") is False
        # Conclusão tardia não publica modelo.
        with pytest.raises(ValidationException):
            servico.concluir(tid, token, UNIDADE_BH, {}, {}, {}, 0)
        assert servico.modelo_ativo(UNIDADE_BH) is None
        # A unidade aceita novo pedido.
        assert servico.solicitar(UNIDADE_BH, "manual") != tid


def test_worker_finaliza_treino_que_estoura_o_tempo(app, client, auth_headers, djen):
    import subprocess

    with Banco(app):
        tid = DjenSugestaoService().solicitar(UNIDADE_BH, "manual")

    def estourar(comando, check, timeout):
        raise subprocess.TimeoutExpired(comando, timeout)

    worker.ciclo(app, executar=estourar)
    [treino] = get_success_data(situacao(client, auth_headers))["treinos"]
    assert treino["id"] == tid and treino["status"] == "erro"
    assert "interrompido" in treino["logs"][-1]["mensagem"]
    with Banco(app):
        assert DjenSugestaoService().treino_ativo(UNIDADE_BH) is None


def test_gatilho_conta_cem_decisoes_distintas(app, djen):
    with Banco(app) as sessao:
        sessao.execute(insert(djen_sugestao_treinos).values(
            token="t", ativo=None, motivo="manual", status="concluido", etapa="Concluído", solicitado_em=datetime.now(),
            corte_historico_id=0, logs=[], unidade_id=UNIDADE_BH, tenant_id=TENANT_DAJ))
        pids = [publicar(sessao, 10 + i, 9100 + i, f"{POSITIVO} {i}") for i in range(svc.N_RETREINO)]
        for pid in pids[:-1]:
            decidir(sessao, pid, "relevante", "busca_parte")
        # A mesma publicação decidida duas vezes conta uma.
        DjenAcervoRepository().classificar(pids[0], "irrelevante", "descarte", None)
    with Banco(app):
        servico = DjenSugestaoService()
        assert servico.decisoes_humanas_desde(UNIDADE_BH, 0) == svc.N_RETREINO - 1
    with Banco(app) as sessao:
        decidir(sessao, pids[-1], "relevante", "busca_parte")
        historico = sessao.execute(select(func.count()).select_from(djen_classificacao_historico).where(djen_classificacao_historico.c.tenant_id == TENANT_DAJ)).scalar_one()
    assert historico == svc.N_RETREINO + 1
    with Banco(app):
        servico = DjenSugestaoService()
        assert servico.decisoes_humanas_desde(UNIDADE_BH, 0) == svc.N_RETREINO
        # Faltam exemplos para os mínimos: o gatilho espera mesmo com 100 decisões.
        assert servico.avaliar_gatilho(UNIDADE_BH) is None


def test_worker_treina_a_fila_e_pontua(app, client, auth_headers, djen, monkeypatch):
    semear_suficiente(app)
    with Banco(app) as sessao:
        nova = publicar(sessao, 6, 9006, f"{POSITIVO} nova")
    chamadas = []

    def executar(comando, check, timeout):
        args = dict(zip(comando[3::2], comando[4::2]))
        chamadas.append((args.get("--treino") is not None, timeout))
        worker.executar_item(app, int(args["--tenant"]), int(args["--unidade"]),
                             int(args["--treino"]) if "--treino" in args else None, args.get("--token"))

    # Sem treino anterior e com os mínimos: o gatilho enfileira e o worker treina.
    worker.ciclo(app, executar=executar)
    assert chamadas == [(True, 600)]
    [treino] = get_success_data(situacao(client, auth_headers))["treinos"]
    assert treino["motivo"] == "automatico" and treino["status"] == "concluido"
    worker.ciclo(app, executar=executar)
    assert chamadas[1:] == [(False, 60)]
    assert {x["id"]: x["sugestao"] for x in acervo(client, auth_headers)["items"]}[nova] == "interessa"
    # Sem decisões novas, nada mais acontece.
    worker.ciclo(app, executar=executar)
    assert len(chamadas) == 2


def test_permissoes_e_unidade(client, auth_headers, papeis, djen):
    for metodo, url in (("get", "/api/djen/sugestao"), ("post", "/api/djen/sugestao/treinar")):
        r = getattr(client, metodo)(url, headers=papeis["estag_direito"]["h"])
        assert r.status_code == 403, r.json
    todas = {**auth_headers, "X-Unidade-Id": "todas"}
    assert client.post("/api/djen/sugestao/treinar", headers=todas, json={}).status_code == 400
    assert client.get("/api/djen/sugestao", headers=papeis["orient"]["h"]).status_code == 200
