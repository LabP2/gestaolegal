"""Treino, avaliação e inferência da sugestão de relevância do DJEN.

docs/plano-djen-sugestao-relevancia.md, seções 3 a 6. SQL fica no
repositório; aqui ficam as regras de rótulo, a avaliação e o worker.
"""

import logging
import platform
import random
from collections import Counter
from datetime import datetime

from gestaolegal.exceptions import ValidationException
from gestaolegal.repositories.djen_sugestao_repository import (
    LIMIAR,
    ORIGENS_HUMANAS,
    ORIGENS_TREINO,
    DjenSugestaoRepository,
    hash_do_texto,
    hash_texto,
)
from gestaolegal.utils.cnj import normalizar_cnj
from gestaolegal.utils.texto import normalizar_chave

logger = logging.getLogger(__name__)

REGRA_VERSAO = 1
N_RETREINO = 100
MINIMOS = dict(exemplos=200, por_classe=50, processos=30, processos_por_classe=5, humanos_por_classe=10)
DOBRAS = 5
FATIA_MAXIMA = 0.10
POUCOS = 20
PARAMETROS = dict(
    ngram_range=[1, 2], max_features=20000, sublinear_tf=True, strip_accents="unicode",
    lowercase=True, max_iter=1000, class_weight="balanced", random_state=42,
    dobras=DOBRAS, limiar=LIMIAR,
)
ETAPAS = 6


def _iso(dados):
    """Datas em ISO para a tela; o jsonify do Flask as mandaria no formato HTTP."""
    return {k: v.isoformat() if isinstance(v, datetime) else v for k, v in dados.items()} if dados else dados


class Insuficiente(Exception):
    def __init__(self, mensagem, contagens=None):
        super().__init__(mensagem)
        self.contagens = contagens or {}


# --- regras de rótulo (puras, testáveis) -------------------------------------


def via_de(origens):
    tipos = {x["tipo"] for x in origens or []}
    if "nome" in tipos and "oab" in tipos:
        return "nome+oab"
    if "nome" in tipos:
        return "nome"
    if "oab" in tipos:
        return "oab"
    if "processo" in tipos:
        return "processo"
    return None


def preparar_exemplos(retrato):
    """Aplica a seção 3.3 do plano ao retrato; devolve (exemplos, excluidos, fatias)."""
    nomes = {normalizar_chave(x["valor"]) for x in retrato["monitores"]}
    excluidos = Counter()
    candidatos = []
    for row in retrato["rotulos"]:
        if row["origem"] not in ORIGENS_TREINO:
            if row["origem"] == "classificacao":
                excluidos["rotulo_tela_antiga"] += 1
            continue
        texto = (row["texto_plano"] or "").strip()
        if not texto:
            excluidos["sem_texto"] += 1
            continue
        grupo = normalizar_cnj(row["numero_processo"])
        if not grupo:
            excluidos["processo_invalido"] += 1
            continue
        origens = retrato["origens"].get(row["id"], [])
        via = via_de(origens)
        exatidao = None
        if via in ("nome", "oab", "nome+oab"):
            exatidao = "exata" if any(not x["estimada"] for x in origens if x["tipo"] in ("nome", "oab")) else "estimada"
        elif via == "processo":
            cita = any(normalizar_chave(d.get("nome")) in nomes for d in row["destinatarios"] or [] if d.get("nome"))
            if not cita:
                excluidos["processo_sem_nome_monitorado"] += 1
                continue
            via = "processo_cita_nome"
        else:
            excluidos["sem_origem"] += 1
            continue
        candidatos.append(dict(
            id=row["id"], texto=texto, grupo=grupo, data=row["data_disponibilizacao"],
            rotulo=row["rotulo"], origem=row["origem"], humana=row["origem"] in ORIGENS_HUMANAS,
            via=via, exatidao=exatidao, hash=hash_texto(texto), rotulado_em=row.get("rotulado_em"),
        ))
    # Texto idêntico em processos diferentes vazaria entre dobras: fica uma vez,
    # a de decisão humana, senão a mais antiga.
    candidatos.sort(key=lambda x: (not x["humana"], x["data"], x["id"]))
    grupo_do_hash = {}
    unicos = []
    for x in candidatos:
        if grupo_do_hash.setdefault(x["hash"], x["grupo"]) != x["grupo"]:
            excluidos["texto_repetido"] += 1
            continue
        unicos.append(x)
    # Um processo não passa de 10% da base final: o teto acompanha o total que
    # sobra a cada corte, e só automáticos saem (humanos ficam sempre).
    total = len(unicos)
    por_grupo = Counter(x["grupo"] for x in unicos)
    humanos = Counter(x["grupo"] for x in unicos if x["humana"])
    maior_antes = max(por_grupo.values(), default=0)
    manter = dict(por_grupo)
    while True:
        teto = max(1, int(sum(manter.values()) * FATIA_MAXIMA))
        novo = {g: min(n, max(teto, humanos[g])) for g, n in por_grupo.items()}
        if novo == manter:
            break
        manter = novo
    sorteio = random.Random(42)
    retirar = set()
    for grupo in sorted(por_grupo):
        sobra = por_grupo[grupo] - manter[grupo]
        if sobra:
            automaticos = sorted(x["id"] for x in unicos if x["grupo"] == grupo and not x["humana"])
            retirar.update(sorteio.sample(automaticos, sobra))
    exemplos = sorted((x for x in unicos if x["id"] not in retirar), key=lambda x: x["id"])
    if retirar:
        excluidos["limite_por_processo"] += len(retirar)
    maior_depois = max(manter.values(), default=0)
    fatias = dict(
        maior_processo_antes=round(maior_antes / total, 3) if total else 0,
        maior_processo_depois=round(maior_depois / len(exemplos), 3) if exemplos else 0,
        # Processos que passam do teto só com decisões de pessoas (não se cortam).
        acima_do_teto_por_humanos=sum(1 for g in manter if manter[g] > teto),
    )
    return exemplos, dict(excluidos), fatias


NOME_OAB = ("nome", "oab", "nome+oab")


def contagens(exemplos):
    classes = Counter(x["rotulo"] for x in exemplos)
    # Os mínimos de decisões de pessoas valem para a população da nota principal.
    humanos = Counter(x["rotulo"] for x in exemplos if x["humana"] and x["via"] in NOME_OAB)
    processos_classe = {k: len({x["grupo"] for x in exemplos if x["rotulo"] == k}) for k in ("relevante", "irrelevante")}
    return dict(
        exemplos=len(exemplos),
        interessa=classes["relevante"], nao_interessa=classes["irrelevante"],
        processos=len({x["grupo"] for x in exemplos}),
        processos_interessa=processos_classe["relevante"], processos_nao_interessa=processos_classe["irrelevante"],
        humanos_interessa=humanos["relevante"], humanos_nao_interessa=humanos["irrelevante"],
    )


def faltas(cont):
    """O que falta para os mínimos, item a item (lista vazia = basta)."""
    itens = [
        ("exemplos", "exemplos elegíveis", cont["exemplos"], MINIMOS["exemplos"]),
        ("interessa", "exemplos de interessa", cont["interessa"], MINIMOS["por_classe"]),
        ("nao_interessa", "exemplos de não interessa", cont["nao_interessa"], MINIMOS["por_classe"]),
        ("processos", "processos distintos", cont["processos"], MINIMOS["processos"]),
        ("processos_interessa", "processos com interessa", cont["processos_interessa"], MINIMOS["processos_por_classe"]),
        ("processos_nao_interessa", "processos com não interessa", cont["processos_nao_interessa"], MINIMOS["processos_por_classe"]),
        ("humanos_interessa", "decisões de pessoas com interessa (por nome ou OAB)", cont["humanos_interessa"], MINIMOS["humanos_por_classe"]),
        ("humanos_nao_interessa", "decisões de pessoas com não interessa (por nome ou OAB)", cont["humanos_nao_interessa"], MINIMOS["humanos_por_classe"]),
    ]
    return [dict(chave=k, descricao=d, atual=a, minimo=mn) for k, d, a, mn in itens if a < mn]


# --- avaliação ---------------------------------------------------------------


def pipeline():
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline

    return Pipeline([
        ("tfidf", TfidfVectorizer(strip_accents="unicode", lowercase=True, ngram_range=(1, 2), max_features=20000, sublinear_tf=True)),
        ("logistica", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)),
    ])


def medidas(itens):
    """Contagens da matriz e frações com denominador; `itens` = (real, previsto)."""
    vp = sum(1 for r, s in itens if r and s)
    fp = sum(1 for r, s in itens if not r and s)
    fn = sum(1 for r, s in itens if r and not s)
    vn = sum(1 for r, s in itens if not r and not s)
    n = vp + fp + fn + vn
    return dict(
        n=n, interessa=vp + fn, nao_interessa=fp + vn, vp=vp, fp=fp, fn=fn, vn=vn,
        precisao=dict(acertos=vp, de=vp + fp), cobertura=dict(acertos=vp, de=vp + fn),
        poucos=min(vp + fp, vp + fn) < POUCOS,
    )


def _grupos_de_medida(exemplos, previsto):
    pares = lambda filtro: [(x["rotulo"] == "relevante", previsto[i]) for i, x in enumerate(exemplos) if filtro(x)]  # noqa: E731
    principal = pares(lambda x: x["humana"] and x["via"] in NOME_OAB)
    prevalencia = dict(interessa=sum(r for r, _ in principal), de=len(principal))
    return dict(
        principal=medidas(principal),
        referencia_sempre_interessa=dict(
            precisao=dict(acertos=prevalencia["interessa"], de=prevalencia["de"]),
            cobertura=dict(acertos=prevalencia["interessa"], de=prevalencia["interessa"]),
        ),
        automatico=medidas(pares(lambda x: not x["humana"] and x["via"] in NOME_OAB)),
        processo_cita_nome=medidas(pares(lambda x: x["via"] == "processo_cita_nome")),
        por_via={v: medidas(pares(lambda x, v=v: x["via"] == v)) for v in ("nome", "oab", "nome+oab", "processo_cita_nome")},
        por_origem={o: medidas(pares(lambda x, o=o: x["origem"] == o)) for o in ORIGENS_TREINO},
        por_exatidao={e: medidas(pares(lambda x, e=e: x["exatidao"] == e)) for e in ("exata", "estimada")},
        todos=medidas(pares(lambda x: True)),
    )


def validacao_cruzada(exemplos):
    """StratifiedGroupKFold por processo; o pipeline inteiro reaprende em cada dobra."""
    import numpy as np
    from sklearn.model_selection import StratifiedGroupKFold, cross_val_predict

    textos = [x["texto"] for x in exemplos]
    y = np.array([int(x["rotulo"] == "relevante") for x in exemplos])
    grupos = [x["grupo"] for x in exemplos]
    cv = StratifiedGroupKFold(n_splits=DOBRAS, shuffle=True, random_state=42)
    dobras = [0] * len(exemplos)
    try:
        for k, (_, teste) in enumerate(cv.split(textos, y, grupos)):
            for i in teste:
                dobras[i] = k
        scores = cross_val_predict(pipeline(), textos, y, groups=grupos, cv=cv, method="predict_proba")[:, 1]
    except ValueError as exc:
        raise Insuficiente(
            "A separação por processo não deixou as duas classes em todas as rodadas. "
            "Mais decisões, de processos diferentes, resolvem isso.", {"detalhe": str(exc)[:200]}
        )
    previsto = [bool(v >= LIMIAR) for v in scores]
    return previsto, dobras


def teste_por_data(exemplos):
    """Retrospectivo: treina antes da data D e testa nos processos novos a partir de D."""
    total = len(exemplos)
    datas = sorted({x["data"] for x in exemplos}, reverse=True)
    acumulado, corte = 0, None
    por_data = Counter(x["data"] for x in exemplos)
    # As datas mais recentes, inteiras, até 20% dos exemplos (nunca acima).
    for d in datas:
        if acumulado + por_data[d] > total * 0.2:
            break
        acumulado += por_data[d]
        corte = d
    if corte is None:
        return dict(
            corte=None, ate=datas[0].isoformat() if datas else None, treino=0, teste=0, retirados_do_teste=0,
            disponivel=False, motivo="A data mais recente sozinha tem mais de 20% dos exemplos; não há como separar um período de teste.",
        )
    treino = [x for x in exemplos if x["data"] < corte]
    grupos_treino = {x["grupo"] for x in treino}
    posteriores = [x for x in exemplos if x["data"] >= corte]
    teste = [x for x in posteriores if x["grupo"] not in grupos_treino]
    info = dict(
        corte=corte.isoformat() if corte else None,
        ate=max((x["data"] for x in exemplos), default=None),
        treino=len(treino), teste=len(teste), retirados_do_teste=len(posteriores) - len(teste),
    )
    info["ate"] = info["ate"].isoformat() if info["ate"] else None
    ct = Counter(x["rotulo"] for x in treino)
    cs = Counter(x["rotulo"] for x in teste)
    if len(treino) < 100 or min(ct["relevante"], ct["irrelevante"]) < 25:
        return dict(info, disponivel=False, motivo=f"Depois do corte, o treino ficou com {len(treino)} exemplos ({ct['relevante']} interessa, {ct['irrelevante']} não interessa); são necessários 100, com 25 de cada.")
    if min(cs["relevante"], cs["irrelevante"]) < 20:
        return dict(info, disponivel=False, motivo=f"Depois de separar os processos, o teste ficou com {cs['relevante']} de interessa e {cs['irrelevante']} de não interessa; são necessários 20 de cada.")
    modelo = pipeline()
    try:
        modelo.fit([x["texto"] for x in treino], [int(x["rotulo"] == "relevante") for x in treino])
    except ValueError:
        return dict(info, disponivel=False, motivo="Textos do período anterior insuficientes para aprender um vocabulário.")
    scores = modelo.predict_proba([x["texto"] for x in teste])[:, 1]
    pares = [(x["rotulo"] == "relevante", bool(v >= LIMIAR)) for x, v in zip(teste, scores)]
    humanos = [par for par, x in zip(pares, teste) if x["humana"]]
    return dict(info, disponivel=True, todos=medidas(pares), humanos=medidas(humanos))


def artefato_de(modelo):
    vet, reg = modelo.named_steps["tfidf"], modelo.named_steps["logistica"]
    return dict(
        algoritmo="tfidf-logistic-v2",
        vocabulario={k: int(v) for k, v in vet.vocabulary_.items()},
        idf=vet.idf_.tolist(), coef=reg.coef_[0].tolist(), intercept=float(reg.intercept_[0]),
    )


def pontuar(artefato, textos):
    """Score do artefato JSON, idêntico ao `predict_proba` do pipeline."""
    import numpy as np
    from scipy.special import expit
    from sklearn.feature_extraction.text import TfidfVectorizer

    vet = TfidfVectorizer(strip_accents="unicode", lowercase=True, ngram_range=(1, 2), sublinear_tf=True, vocabulary=artefato["vocabulario"])
    vet.idf_ = np.array(artefato["idf"])
    return [float(v) for v in expit(vet.transform(textos) @ np.array(artefato["coef"]) + artefato["intercept"])]


def versoes():
    import numpy
    import scipy
    import sklearn

    return dict(python=platform.python_version(), scikit_learn=sklearn.__version__, numpy=numpy.__version__, scipy=scipy.__version__)


# --- serviço -----------------------------------------------------------------


class DjenSugestaoService(DjenSugestaoRepository):
    def situacao(self, unidade):
        """Tudo o que a tela "Sugestão de relevância" mostra. Nunca o manifesto."""
        modelo = self.modelo_ativo(unidade)
        tentativa = self.ultima_tentativa(unidade)
        limite = self.limite_inferior(unidade)
        cont = self.contagens_sql(limite)
        novas = self.decisoes_humanas_desde(unidade, tentativa["corte_historico_id"] if tentativa else 0)
        return dict(
            modelo=_iso(modelo),
            treino_ativo=self._publico(self.treino_ativo(unidade)),
            treinos=[self._publico(x) for x in self.ultimos_treinos(unidade)],
            contagens=cont,
            faltam=faltas(cont),
            minimos=MINIMOS,
            decisoes_novas=novas if tentativa else None,
            n_retreino=N_RETREINO,
            atualizacao=self.progresso(unidade, modelo["id"]) if modelo else None,
        )

    @staticmethod
    def contagens_sql(limite):
        return dict(
            exemplos=limite["exemplos"], interessa=limite["classes"]["relevante"],
            nao_interessa=limite["classes"]["irrelevante"], processos=limite["processos"],
            processos_interessa=limite["processos_classe"]["relevante"],
            processos_nao_interessa=limite["processos_classe"]["irrelevante"],
            humanos_interessa=limite["humanos"]["relevante"], humanos_nao_interessa=limite["humanos"]["irrelevante"],
        )

    @staticmethod
    def _publico(treino):
        if not treino:
            return None
        return _iso({k: v for k, v in dict(treino).items() if k not in ("token", "manifesto", "ativo")})

    def solicitar_manual(self, unidade, usuario):
        tid = self.solicitar(unidade, "manual", usuario)
        return self._publico(self.treino(tid))

    # --- gatilho automático ---

    def avaliar_gatilho(self, unidade):
        """Enfileira treino automático quando cabe (plano, 6.2). Devolve o id ou None."""
        if self.treino_ativo(unidade):
            return None
        if faltas(self.contagens_sql(self.limite_inferior(unidade))):
            return None
        tentativa = self.ultima_tentativa(unidade)
        if tentativa and self.decisoes_humanas_desde(unidade, tentativa["corte_historico_id"]) < N_RETREINO:
            return None
        try:
            return self.solicitar(unidade, "automatico")
        except Exception:  # outro pedido ganhou a corrida: nada a fazer
            self.session.rollback()
            return None

    # --- treino ---

    def executar_treino(self, tid, token):
        if not self.assumir(tid, token):
            return None
        unidade = self.treino(tid)["unidade_id"]
        try:
            return self.treinar(tid, token, unidade)
        except Insuficiente as exc:
            self.finalizar(tid, token, "insuficiente", str(exc), metricas=dict(insuficiente=exc.contagens))
        except ValidationException as exc:
            self.finalizar(tid, token, "erro", str(exc), erro=str(exc)[:500])
        except Exception:
            logger.exception("Falha no treino da sugestão %s", tid)
            self.finalizar(tid, token, "erro", "Falha interna no treino. Tente novamente ou consulte o administrador.", erro="Falha interna")
        return None

    def treinar(self, tid, token, unidade):
        import warnings

        from sklearn.exceptions import ConvergenceWarning

        retrato = self.materializar(unidade)
        anterior = self.modelo_ativo(unidade)
        corte = retrato["corte"]
        self.guardar_retrato(tid, corte)  # commit: fim do retrato, nada é relido
        self.registrar_etapa(tid, token, "Preparar exemplos", 1, f"{len(retrato['rotulos'])} publicações decididas na unidade.")
        exemplos, excluidos, fatias = preparar_exemplos(retrato)
        cont = contagens(exemplos)
        falta = faltas(cont)
        if falta:
            erro = Insuficiente(
                "Exemplos insuficientes: " + "; ".join(f"{f['descricao']}: {f['atual']} de {f['minimo']}" for f in falta) + ".",
                dict(cont, faltam=falta, excluidos=excluidos),
            )
            raise erro
        self.registrar_etapa(tid, token, "Avaliar por processo", 2, f"{cont['exemplos']} exemplos de {cont['processos']} processos, em {DOBRAS} rodadas.")
        with warnings.catch_warnings(record=True) as avisos:
            warnings.simplefilter("always", ConvergenceWarning)
            previsto, dobras = validacao_cruzada(exemplos)
            self.registrar_etapa(tid, token, "Teste por data", 3, "Avaliação por processo concluída.")
            por_data = teste_por_data(exemplos)
            self.registrar_etapa(tid, token, "Treinar modelo final", 4, "Treinando com todos os exemplos.")
            final = pipeline()
            final.fit([x["texto"] for x in exemplos], [int(x["rotulo"] == "relevante") for x in exemplos])
        alertas = sorted({str(a.message)[:200] for a in avisos if issubclass(a.category, ConvergenceWarning)})
        anteriores = self.sugestoes_anteriores(unidade, anterior and anterior["id"], [x["id"] for x in exemplos if x["humana"] and anterior and x["rotulado_em"] and x["rotulado_em"] > anterior["criado_em"]])
        humanos_novos = [x for x in exemplos if x["id"] in anteriores]
        metricas = dict(
            regra_versao=REGRA_VERSAO, algoritmo="TF-IDF + regressão logística", parametros=PARAMETROS,
            contagens=cont, excluidos=excluidos, fatias=fatias,
            origens=dict(Counter(x["origem"] for x in exemplos)),
            vias=dict(Counter(x["via"] for x in exemplos)),
            exatidao=dict(Counter(x["exatidao"] for x in exemplos if x["exatidao"])),
            avaliacao=_grupos_de_medida(exemplos, previsto),
            por_data=por_data,
            concordancia=dict(
                decisoes=len(humanos_novos),
                coincidiram=sum((anteriores[x["id"]] >= LIMIAR) == (x["rotulo"] == "relevante") for x in humanos_novos),
            ),
            avisos=alertas,
        )
        manifesto = dict(
            regra_versao=REGRA_VERSAO, corte_historico_id=corte, versoes=versoes(),
            monitores=[dict(id=x["id"], hash=hash_texto(normalizar_chave(x["valor"]))) for x in retrato["monitores"]],
            exemplos=[
                dict(id=x["id"], rotulo=x["rotulo"], origem=x["origem"], via=x["via"], exatidao=x["exatidao"],
                     grupo=x["grupo"], dobra=dobras[i], hash=x["hash"])
                for i, x in enumerate(exemplos)
            ],
        )
        self.registrar_etapa(tid, token, "Salvar modelo", 5, "Salvando o artefato e as métricas.")
        mid = self.concluir(tid, token, unidade, artefato_de(final), metricas, manifesto, corte)
        return dict(id=mid, metricas=metricas)

    # --- inferência ---

    def processar_previsoes(self, unidade, limite=500):
        modelo = self.modelo_ativo(unidade, com_artefato=True)
        if not modelo:
            return 0
        lote = self.candidatas(unidade, modelo["id"], limite)
        if not lote:
            return 0
        com_texto = [x for x in lote if (x["texto_plano"] or "").strip()]
        scores = dict(zip((x["id"] for x in com_texto), pontuar(modelo["artefato"], [x["texto_plano"] for x in com_texto]))) if com_texto else {}
        self.gravar_sugestoes(
            unidade, modelo["id"],
            [dict(id_publicacao=x["id"], score=scores.get(x["id"]), texto_hash=hash_do_texto(x["texto_plano"])) for x in lote],
        )
        return len(lote)
