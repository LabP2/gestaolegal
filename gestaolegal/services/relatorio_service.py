import logging
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal

from gestaolegal.exceptions import ValidationException
from gestaolegal.utils.texto_rico import descricao_em_texto
from gestaolegal.repositories.relatorio_repository import (
    CORTE_DESCRICAO,
    RelatorioRepository,
)
from gestaolegal.services.relatorio_exportacao import para_pdf, para_xlsx
from gestaolegal.utils.cnj import mascarar_cnj, normalizar_cnj
from gestaolegal.utils.request_context import RequestContext
from gestaolegal.utils.tempo import brasilia_para_utc, utc_para_brasilia

logger = logging.getLogger(__name__)

# --- indicadores (docs/plano-dashboard-inteligencia.md) ---------------------------

# Decreto nº 12.797/2025: R$ 1.621,00 desde 01/01/2026. Atualizar todo ano; a
# ficha não tem data, então as faixas usam sempre o SM vigente.
SALARIO_MINIMO = (2026, Decimal(1621))
# Contagens demográficas de 1 a 4 voltam suprimidas: identificariam a pessoa.
LIMIAR_SUPRESSAO = 5

OUTRA = "outra"
SEM_FICHA = "sem_ficha"
NAO_INFORMADA = "nao_informada"
AUTOR_DESCONHECIDO = "desconhecido"
AREAS = {"ambiental", "administrativo", "civel", "empresarial", "mediacao", "penal", "trabalhista"}
SITUACOES = {"ativo", "aguardando_deferimento", "indeferido", "arquivado", "solucionado"}
SEXOS = {"M", "F", "O"}
RACAS = {"indigena", "preta", "parda", "amarela", "branca", "nao_declarado"}
FAIXAS_RENDA = (
    "ate_meio_sm",
    "meio_a_1_sm",
    "1_a_2_sm",
    "2_a_3_sm",
    "acima_3_sm",
    "sem_renda",
    "nao_informado",
    SEM_FICHA,
)
_LIMITES_RENDA = tuple(zip((Decimal("0.5"), 1, 2, 3), FAIXAS_RENDA))
VALORES_PERFIL = {
    "sexo": SEXOS | {OUTRA, SEM_FICHA},
    "raca": RACAS | {OUTRA, SEM_FICHA},
    "faixa_renda": set(FAIXAS_RENDA),
}
DIMENSOES_PERFIL = set(VALORES_PERFIL)
DIMENSOES = {
    "casos": {"area", "sub_area", "situacao", "unidade"} | DIMENSOES_PERFIL,
    "orientacoes": {"area", "sub_area", "unidade", "autor"} | DIMENSOES_PERFIL,
    "atendidos": {"unidade"} | DIMENSOES_PERFIL,
    "usuarios": {"urole"},
}
METRICAS_SERIE = ("casos", "orientacoes", "atendidos")
# Filtro de pessoa -> coluna do caso. Orientação não tem esses papéis.
FILTROS_PESSOA = {
    "orientador": "id_orientador",
    "estagiario": "id_estagiario",
    "colaborador": "id_colaborador",
}
# Papel da carga -> (coluna do caso, uroles que aparecem com zero caso).
PAPEIS_CARGA = {
    "estagiario": ("id_estagiario", ("estag_direito",)),
    "orientador": ("id_orientador", ("orient", "prof")),
    "colaborador": ("id_colaborador", ("colab_proj", "colab_ext")),
}
_SEM_PERFIL = {"ficha": None, "pj": False}

# --- relação de casos ---------------------------------------------------------

SEPARADOR = "; "
ROTULOS_SITUACAO = {
    "aguardando_deferimento": "Aguardando Deferimento",
    "ativo": "Ativo",
    "deferido": "Ativo",  # valor legado, normalizado para "ativo"
    "indeferido": "Indeferido",
    "arquivado": "Arquivado",
    "solucionado": "Solucionado",
}
# Os casos importados (Minha DAJ e Nova Lima) não têm coluna com o número de
# origem: a importação gravou "Antigo caso #<n> — <sistema>." no começo da
# descrição. Só essa marca, no começo, conta; menção solta no texto não. A
# descrição pode estar em texto simples ou em HTML (editor de texto rico): a
# regex roda sobre o texto puro.
_MARCA_CASO_ORIGINAL = re.compile(r"\s*Antigo caso #(\d+)\s+—\s+([^.\n<>]+)\.")
_INICIO_MARCA = "Antigo caso #"
COLUNAS_RELACAO = {
    "caso": "Nº do caso atual",
    "caso_original": "Nº do caso original",
    "unidade": "Unidade",
    "deferimento": "Deferimento",
    "assistidos": "Assistido(s)",
    "orientadores": "Orientador(es)",
    "estagiarios": "Estagiário(s)",
    "processos": "Processos vinculados",
}


# Largura de cada coluna: caracteres no XLSX, milímetros no PDF (A4 deitado).
_LARGURAS_XLSX = [12, 18, 18, 22, 40, 28, 28, 28]
_LARGURAS_PDF = [14, 24, 22, 22, 60, 38, 38, 63]
FORMATOS = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}


def caso_original(descricao: str | None) -> str:
    """"550 (Minha DAJ)" para "Antigo caso #550 — Minha DAJ. ..."; "" sem a marca."""
    marca = _MARCA_CASO_ORIGINAL.match(descricao_em_texto(descricao))
    return f"{marca[1]} ({marca[2].strip()})" if marca else ""


def sem_tag_cortada(prefixo: str) -> str:
    """Tira a tag que o corte deixou aberta no fim ("<a href=\"https://...").

    Conforme a versão do Python, o HTMLParser devolve essa sobra como texto, e
    ela viraria parte da marca.
    """
    inicio = prefixo.rfind("<")
    return prefixo[:inicio] if inicio > prefixo.rfind(">") else prefixo


def caso_original_do_prefixo(prefixo: str | None) -> str:
    """caso_original de um começo de descrição que pode ter sido cortado."""
    if len(prefixo or "") < CORTE_DESCRICAO:
        return caso_original(prefixo)
    return caso_original(sem_tag_cortada(prefixo))


def marca_pode_estar_alem(prefixo: str | None) -> bool:
    """Se o prefixo cortado, sem marca completa, ainda pode ser o começo de uma.

    O corte é feito no HTML bruto, e a marcação (um link, por exemplo) pode
    empurrar a marca para depois dele. Texto visível que já começa diferente
    descarta a marca sem ler o resto.
    """
    if len(prefixo or "") < CORTE_DESCRICAO or caso_original_do_prefixo(prefixo):
        return False
    visivel = descricao_em_texto(sem_tag_cortada(prefixo))
    return visivel.startswith(_INICIO_MARCA) or _INICIO_MARCA.startswith(visivel)


@dataclass
class Recorte:
    inicio: datetime
    fim: datetime
    data_inicio: date
    data_final: date
    unidade_id: list[int]
    areas: list[str] | None = None
    sub_areas: list[str] | None = None
    pessoas: dict[str, int] = field(default_factory=dict)
    perfil: dict[str, set[str]] = field(default_factory=dict)


def faixa_renda(perfil: dict) -> str | None:
    """Faixa de renda familiar per capita em SM; None para pessoa jurídica."""
    if perfil["pj"]:
        return None
    ficha = perfil["ficha"]
    if ficha is None:
        return SEM_FICHA
    moradores = ficha["qtd_pessoas_moradia"] or 0
    if moradores <= 0:
        return "nao_informado"
    renda = Decimal(ficha["renda_familiar"] or 0)
    if renda <= 0:
        return "sem_renda"
    em_sm = renda / moradores / SALARIO_MINIMO[1]
    for limite, faixa in _LIMITES_RENDA:
        if em_sm <= limite:
            return faixa
    return "acima_3_sm"


def categoria_perfil(dimensao: str, perfil: dict) -> str | None:
    if dimensao == "faixa_renda":
        return faixa_renda(perfil)
    ficha = perfil["ficha"]
    if ficha is None:
        return SEM_FICHA
    valor = ficha[dimensao]
    return valor if valor in (SEXOS if dimensao == "sexo" else RACAS) else OUTRA


def suprimir(quantidades: dict) -> tuple[dict, bool]:
    """Células ocultas (`suprimido` ou `complementar`) e se o total também vai oculto.

    Primária: contagem de 1 a 4. Complementar: com uma só primária (ou primárias
    que só podem ser todas 1 ou todas 4), o total menos as visíveis revelaria o
    valor; esconde-se então a menor célula visível não nula. Sem candidata, o
    total vai oculto.
    """
    ocultas = {k: "suprimido" for k, q in quantidades.items() if 0 < q < LIMIAR_SUPRESSAO}
    soma, n = sum(quantidades[k] for k in ocultas), len(ocultas)
    if n and (n == 1 or soma in (n, n * (LIMIAR_SUPRESSAO - 1))):
        visiveis = [k for k, q in quantidades.items() if k not in ocultas and q > 0]
        if not visiveis:
            return ocultas, True
        ocultas[min(visiveis, key=lambda k: quantidades[k])] = "complementar"
    return ocultas, False


class RelatorioService:
    repository: RelatorioRepository

    def __init__(self):
        self.repository = RelatorioRepository()

    @staticmethod
    def _unidade() -> list[int]:
        # Relatórios são leitura: no modo "todas", somam as unidades do usuário.
        return RequestContext.get_unidades_visiveis()

    @staticmethod
    def _parse_range(data_inicio: str, data_final: str) -> tuple[datetime, datetime]:
        try:
            inicio = datetime.strptime(data_inicio, "%Y-%m-%d")
            # Exclusive upper bound = final date + 1 day, so the whole final day is included.
            fim = datetime.strptime(data_final, "%Y-%m-%d") + timedelta(days=1)
        except (ValueError, TypeError):
            raise ValidationException(
                "Datas inválidas. Use o formato AAAA-MM-DD.", field="data_inicio"
            )
        if fim <= inicio:
            raise ValidationException(
                "A data final deve ser maior ou igual à data inicial.",
                field="data_final",
            )
        # As datas são dias de Brasília; os instantes no banco estão em UTC.
        # Colunas de data pura usam `.date()` destes limites, que não muda.
        return brasilia_para_utc(inicio), brasilia_para_utc(fim)

    @staticmethod
    def _parse_areas(areas: str | None) -> list[str] | None:
        if not areas:
            return None
        parsed = [a for a in areas.split(",") if a and a != "todas"]
        return parsed or None

    def casos_cadastrados(
        self, data_inicio: str, data_final: str, areas: str | None
    ) -> dict:
        inicio, fim = self._parse_range(data_inicio, data_final)
        rows = self.repository.casos_cadastrados_por_area(
            inicio, fim, self._parse_areas(areas), unidade_id=self._unidade()
        )
        return {"items": rows, "total": sum(r["quantidade"] for r in rows)}

    def casos_por_status(
        self, data_inicio: str, data_final: str, areas: str | None
    ) -> dict:
        inicio, fim = self._parse_range(data_inicio, data_final)
        rows = self.repository.casos_por_status(
            inicio, fim, self._parse_areas(areas), unidade_id=self._unidade()
        )
        return {"items": rows, "total": sum(r["quantidade"] for r in rows)}

    def casos_por_orientacao(
        self, data_inicio: str, data_final: str, areas: str | None
    ) -> dict:
        inicio, fim = self._parse_range(data_inicio, data_final)
        rows = self.repository.orientacoes_por_area(
            inicio, fim, self._parse_areas(areas), unidade_id=self._unidade()
        )
        return {"items": rows, "total": sum(r["quantidade"] for r in rows)}

    def casos_relacao(
        self, data_inicio: str, data_final: str, areas: str | None
    ) -> dict:
        """Uma linha por caso, com as colunas de COLUNAS_RELACAO."""
        inicio, fim = self._parse_range(data_inicio, data_final)
        linhas, assistidos, processos = self.repository.casos_relacao(
            inicio, fim, self._parse_areas(areas), unidade_id=self._unidade()
        )
        nomes: dict[int, list[str]] = defaultdict(list)
        for a in assistidos:
            nomes[a["id_caso"]].append(a["nome"])
        numeros: dict[int, list[str]] = defaultdict(list)
        for p in processos:
            if p["numero"]:
                # Número CNJ gravado sem máscara sai com ela; fora do padrão, como digitado.
                numeros[p["id_caso"]].append(mascarar_cnj(normalizar_cnj(p["numero"])) or p["numero"])
        originais = {c["id"]: caso_original_do_prefixo(c["inicio_descricao"]) for c in linhas}
        # Raro: só os casos cuja marca pode ter passado do corte leem a descrição inteira.
        pendentes = [c["id"] for c in linhas if marca_pode_estar_alem(c["inicio_descricao"])]
        for id_caso, descricao in self.repository.descricoes(pendentes):
            originais[id_caso] = caso_original(descricao)
        items = [
            {
                "caso": c["id"],
                "caso_original": originais[c["id"]],
                "unidade": c["unidade"],
                "deferimento": ROTULOS_SITUACAO.get(
                    c["situacao_deferimento"], c["situacao_deferimento"]
                ),
                "assistidos": SEPARADOR.join(nomes[c["id"]]),
                "orientadores": c["orientador"] or "",
                "estagiarios": c["estagiario"] or "",
                "processos": SEPARADOR.join(numeros[c["id"]]),
            }
            for c in linhas
        ]
        return {"items": items, "total": len(items)}

    def exportar_casos_relacao(
        self, formato: str, data_inicio: str, data_final: str, areas: str | None
    ) -> bytes:
        if formato not in FORMATOS:
            raise ValidationException("Formato inválido. Use xlsx ou pdf.", field="formato")
        items = self.casos_relacao(data_inicio, data_final, areas)["items"]
        colunas = list(COLUNAS_RELACAO.values())
        linhas = [[item[chave] for chave in COLUNAS_RELACAO] for item in items]
        if formato == "xlsx":
            return para_xlsx(colunas, linhas, _LARGURAS_XLSX)
        periodo = "Período: {} a {} — {} caso(s)".format(
            *(date.fromisoformat(d).strftime("%d/%m/%Y") for d in (data_inicio, data_final)),
            len(linhas),
        )
        return para_pdf("Relação de casos", periodo, colunas, linhas, _LARGURAS_PDF)

    # --- dashboard --------------------------------------------------------------

    @staticmethod
    def _parse_id(valor: str | None, campo: str) -> int | None:
        if not valor:
            return None
        try:
            return int(valor)
        except ValueError:
            raise ValidationException("Usuário inválido.", field=campo)

    def dashboard(
        self,
        data_inicio: str,
        data_final: str,
        areas: str | None,
        orientador: str | None,
        estagiario: str | None,
    ) -> dict:
        """Carga atual por estagiário e totais do período, na unidade ativa.

        A área corta as contagens. Orientador e estagiário só escolhem quais
        linhas aparecem: a carga de cada uma continua inteira, para que ninguém
        sobrecarregado pareça livre.
        """
        id_orientador = self._parse_id(orientador, "orientador")
        id_estagiario = self._parse_id(estagiario, "estagiario")
        casos_area = self.casos_cadastrados(data_inicio, data_final, areas)
        orientacoes_area = self.casos_por_orientacao(data_inicio, data_final, areas)
        unidade_id = self._unidade()

        em_andamento = self.repository.casos_em_andamento(unidade_id)
        orientadores = {c["id_orientador"] for c in em_andamento} - {None}
        usuarios = self._usuarios_da_carga(unidade_id, em_andamento)
        pessoas = {"id_orientador": id_orientador, "id_estagiario": id_estagiario}
        opcoes: set[int] = set()
        carga, sem_estagiario = self._carga(
            "estagiario",
            self._parse_areas(areas),
            {k: v for k, v in pessoas.items() if v is not None},
            em_andamento,
            usuarios,
            opcoes,
        )
        return {
            "totais": {
                "casos": casos_area["total"],
                "orientacoes": orientacoes_area["total"],
                "usuarios_ativos": sum(
                    1 for u in usuarios if u["status"] and u["vinculado"]
                ),
            },
            "carga": carga,
            "sem_estagiario": sem_estagiario,
            "casos_por_area": casos_area["items"],
            "orientacoes_por_area": orientacoes_area["items"],
            "opcoes": {
                "orientadores": [
                    {"id": u["id"], "nome": u["nome"]}
                    for u in usuarios
                    if u["id"] in orientadores
                ],
                "estagiarios": [
                    {"id": u["id"], "nome": u["nome"]}
                    for u in usuarios
                    if u["id"] in opcoes
                ],
            },
        }

    def _usuarios_da_carga(self, unidade_id: list[int], em_andamento: list[dict]):
        com_caso = {
            c[coluna] for c in em_andamento for coluna, _ in PAPEIS_CARGA.values()
        } - {None}
        return self.repository.usuarios_do_dashboard(unidade_id, com_caso)

    @staticmethod
    def _carga(
        papel: str,
        areas_filtro: list[str] | None,
        pessoas: dict[str, int],
        em_andamento: list[dict],
        usuarios: list[dict],
        linhas_possiveis: set[int],
    ) -> tuple[list[dict], int | None]:
        """Carga atual (casos em andamento) por usuário num papel do caso.

        A área corta as contagens. Os filtros de pessoa só escolhem quais
        linhas aparecem: a carga de cada uma continua inteira, para que ninguém
        sobrecarregado pareça livre. `linhas_possiveis` recebe os ids de todas
        as linhas antes dos filtros de pessoa (as opções do seletor).
        """
        coluna, uroles = PAPEIS_CARGA[papel]
        com_caso = {c[coluna] for c in em_andamento} - {None}
        linhas = {
            u["id"]: {
                "id_usuario": u["id"],
                "nome": u["nome"],
                "ativos": 0,
                "aguardando": 0,
                "total": 0,
                "disponivel": bool(u["status"] and u["vinculado"]),
            }
            for u in usuarios
            if u["id"] in com_caso
            or (u["urole"] in uroles and u["status"] and u["vinculado"])
        }
        linhas_possiveis.update(linhas)
        # Filtro em outra coluna: só quem divide algum caso com aquela pessoa.
        divide_caso: list[set] = [
            {c[coluna] for c in em_andamento if c[outra] == valor}
            for outra, valor in pessoas.items()
            if outra != coluna
        ]
        sem_usuario = 0
        for caso in em_andamento:
            if areas_filtro and caso["area_direito"] not in areas_filtro:
                continue
            if caso[coluna] is None:
                sem_usuario += caso["quantidade"]
                continue
            linha = linhas[caso[coluna]]
            aguardando = caso["situacao_deferimento"] == "aguardando_deferimento"
            linha["aguardando" if aguardando else "ativos"] += caso["quantidade"]
            linha["total"] += caso["quantidade"]

        carga = [
            linha
            for linha in linhas.values()
            if all(linha["id_usuario"] in ids for ids in divide_caso)
            and pessoas.get(coluna, linha["id_usuario"]) == linha["id_usuario"]
        ]
        # A consulta já vem por nome e id; a ordenação estável mantém o desempate.
        carga.sort(key=lambda linha: -linha["total"])
        return carga, None if pessoas else sem_usuario

    # --- indicadores ------------------------------------------------------------

    def _parse_lista(self, valor: str | None, campo: str, validos: set[str]):
        if not valor:
            return None
        itens = {v for v in valor.split(",") if v}
        if not itens <= validos:
            raise ValidationException(f"Valor inválido em {campo}.", field=campo)
        return itens

    def recorte(self, params: dict, metrica: str) -> Recorte:
        """Parâmetros comuns dos indicadores (§4.1 do plano)."""
        data_inicio, data_final = params.get("data_inicio"), params.get("data_final")
        if not data_inicio or not data_final:
            raise ValidationException(
                "Informe data_inicio e data_final.", field="data_inicio"
            )
        inicio, fim = self._parse_range(data_inicio, data_final)
        recorte = Recorte(
            inicio=inicio,
            fim=fim,
            data_inicio=date.fromisoformat(data_inicio),
            data_final=date.fromisoformat(data_final),
            unidade_id=self._unidade(),
            areas=self._parse_areas(params.get("areas")),
            sub_areas=[a for a in (params.get("sub_areas") or "").split(",") if a]
            or None,
        )
        for parametro, coluna in FILTROS_PESSOA.items():
            valor = self._parse_id(params.get(parametro), parametro)
            if valor is None:
                continue
            if metrica not in ("casos", "atendidos"):
                raise ValidationException(
                    f"Filtro de {parametro} só vale para casos.", field=parametro
                )
            recorte.pessoas[coluna] = valor
        for dimensao, validos in VALORES_PERFIL.items():
            valores = self._parse_lista(params.get(dimensao), dimensao, validos)
            if valores:
                if metrica == "usuarios":
                    raise ValidationException(
                        f"Filtro de {dimensao} não vale para usuários.", field=dimensao
                    )
                recorte.perfil[dimensao] = valores
        return recorte

    def _ocorrencias(self, metrica: str, recorte: Recorte, com_perfil: bool):
        """(contado, registro) do recorte, com os vínculos e o perfil das pessoas.

        `contado` é o caso/orientação, ou o atendido na métrica `atendidos`.
        """
        fontes = ["casos", "orientacoes"] if metrica == "atendidos" else [metrica]
        if recorte.pessoas:  # Orientação não tem orientador, estagiário nem colaborador.
            fontes = ["casos"]
        registros: dict[tuple, dict] = {}
        ligados: dict[tuple, set[int]] = defaultdict(set)
        for fonte in fontes:
            for r in self.repository.registros(fonte, recorte):
                registros[(fonte, r["id"])] = r
            if com_perfil or metrica == "atendidos":
                for id_registro, id_atendido in self.repository.vinculos(fonte, recorte):
                    ligados[(fonte, id_registro)].add(id_atendido)
        perfis = (
            self.repository.perfis(set().union(*ligados.values())) if com_perfil else {}
        )

        def perfil(id_atendido: int) -> dict:
            return perfis.get(id_atendido, _SEM_PERFIL)

        def aceita(id_atendido: int) -> bool:
            return all(
                categoria_perfil(d, perfil(id_atendido)) in valores
                for d, valores in recorte.perfil.items()
            )

        if metrica == "atendidos":
            ocorrencias = [
                (a, registros[k])
                for k, atendidos in ligados.items()
                if k in registros
                for a in atendidos
                if aceita(a)
            ]
        else:
            # Filtro de perfil em casos: ao menos um assistido com esse perfil.
            ocorrencias = [
                (k, r)
                for k, r in registros.items()
                if not recorte.perfil or any(aceita(a) for a in ligados[k])
            ]
        return ocorrencias, ligados, perfil

    def serie(self, metrica: str, granularidade: str, recorte: Recorte) -> dict:
        if metrica not in METRICAS_SERIE:
            raise ValidationException("Métrica inválida.", field="metrica")
        if granularidade not in ("mes", "ano"):
            raise ValidationException("Granularidade inválida.", field="granularidade")
        ocorrencias, _, _ = self._ocorrencias(metrica, recorte, bool(recorte.perfil))
        formato = "%Y-%m" if granularidade == "mes" else "%Y"

        grupos: dict[str, set] = defaultdict(set)
        for contado, registro in ocorrencias:
            periodo = utc_para_brasilia(registro["data_criacao"]).strftime(formato)
            grupos[periodo].add(contado)
        # Eixo contínuo: períodos sem registro aparecem com zero.
        periodos = []
        atual = recorte.data_inicio.replace(day=1)
        if granularidade == "ano":
            atual = atual.replace(month=1)
        while atual <= recorte.data_final:
            periodos.append(atual.strftime(formato))
            proximo = atual.month + (1 if granularidade == "mes" else 12)
            atual = atual.replace(
                year=atual.year + (proximo - 1) // 12, month=(proximo - 1) % 12 + 1
            )
        return self._resposta(
            [{"periodo": p} for p in periodos],
            [len(grupos[p]) for p in periodos],
            len({c for c, _ in ocorrencias}),
            bool(recorte.perfil),
        )

    def distribuicao(self, metrica: str, dimensao: str, recorte: Recorte) -> dict:
        if dimensao not in DIMENSOES.get(metrica, ()):
            raise ValidationException(
                "Combinação de métrica e dimensão inválida.", field="dimensao"
            )
        if metrica == "usuarios":
            ativos = [
                u
                for u in self.repository.usuarios_do_dashboard(recorte.unidade_id, set())
                if u["status"] and u["vinculado"]
            ]
            grupos = defaultdict(set)
            for u in ativos:
                grupos[u["urole"]].add(u["id"])
            return self._itens(grupos, {}, dimensao, False)

        de_perfil = dimensao in DIMENSOES_PERFIL
        ocorrencias, ligados, perfil = self._ocorrencias(
            metrica, recorte, de_perfil or bool(recorte.perfil)
        )
        grupos = defaultdict(set)
        if de_perfil:
            # O perfil conta pessoas: um caso com dois assistidos conta os dois.
            pessoas = (
                {c for c, _ in ocorrencias}
                if metrica == "atendidos"
                else set().union(*(ligados[k] for k, _ in ocorrencias))
            )
            for a in pessoas:
                categoria = categoria_perfil(dimensao, perfil(a))
                if categoria is not None:
                    grupos[categoria].add(a)
        else:
            for contado, registro in ocorrencias:
                grupos[self._chave(dimensao, registro)].add(contado)

        rotulos = {}
        if dimensao == "unidade":
            rotulos = {str(k): v for k, v in self.repository.nomes_unidades().items()}
        elif dimensao == "autor":
            ids = {int(k) for k in grupos if k != AUTOR_DESCONHECIDO}
            rotulos = {str(k): v for k, v in self.repository.nomes_usuarios(ids).items()}
        return self._itens(grupos, rotulos, dimensao, de_perfil or bool(recorte.perfil))

    @staticmethod
    def _chave(dimensao: str, registro: dict) -> str:
        if dimensao == "area":
            area = registro["area_direito"]
            return area if area in AREAS else OUTRA
        if dimensao == "sub_area":
            return registro["sub_area"] or NAO_INFORMADA
        if dimensao == "situacao":
            situacao = registro["situacao_deferimento"]
            situacao = "ativo" if situacao == "deferido" else situacao
            return situacao if situacao in SITUACOES else OUTRA
        if dimensao == "unidade":
            return str(registro["unidade_id"])
        # autor
        autor = registro["id_usuario"]
        return AUTOR_DESCONHECIDO if autor is None else str(autor)

    def _itens(self, grupos: dict, rotulos: dict, dimensao: str, suprime: bool):
        quantidades = {k: len(v) for k, v in grupos.items()}
        if dimensao == "faixa_renda":
            chaves = [f for f in FAIXAS_RENDA if f in quantidades]
        else:
            # Suprimidas não se ordenam entre si: a ordem revelaria o valor.
            chaves = sorted(
                quantidades,
                key=lambda k: (
                    0 if suprime and quantidades[k] < LIMIAR_SUPRESSAO else -quantidades[k],
                    k,
                ),
            )
        itens = [
            {"chave": k, **({"rotulo": rotulos[k]} if k in rotulos else {})}
            for k in chaves
        ]
        total = len(set().union(*grupos.values())) if grupos else 0
        return self._resposta(
            itens, [quantidades[k] for k in chaves], total, suprime
        )

    @staticmethod
    def _resposta(itens: list[dict], quantidades: list[int], total: int, suprime: bool):
        ocultas, total_oculto = (
            suprimir(dict(enumerate(quantidades))) if suprime else ({}, False)
        )
        for i, (item, quantidade) in enumerate(zip(itens, quantidades)):
            motivo = ocultas.get(i)
            item["quantidade"] = None if motivo else quantidade
            item["suprimido"] = motivo is not None
            item["complementar"] = motivo == "complementar"
        return {"itens": itens, "total": None if total_oculto else total}

    def carga(
        self, papel: str, areas: str | None, pessoas_params: dict[str, str | None]
    ) -> dict:
        if papel not in PAPEIS_CARGA:
            raise ValidationException("Papel inválido.", field="papel")
        pessoas = {
            FILTROS_PESSOA[p]: v
            for p, valor in pessoas_params.items()
            if (v := self._parse_id(valor, p)) is not None
        }
        unidade_id = self._unidade()
        em_andamento = self.repository.casos_em_andamento(unidade_id)
        usuarios = self._usuarios_da_carga(unidade_id, em_andamento)
        itens, sem_usuario = self._carga(
            papel, self._parse_areas(areas), pessoas, em_andamento, usuarios, set()
        )
        return {"itens": itens, "sem_usuario": sem_usuario}

    # --- horários de chegada e saída -----------------------------------------

    @staticmethod
    def _parse_usuarios(usuarios: str | None) -> list[int] | None:
        """Lista de ids separada por vírgula; vazio ou "todos" = sem filtro."""
        if not usuarios or usuarios == "todos":
            return None
        try:
            ids = [int(u) for u in usuarios.split(",") if u.strip()]
        except ValueError:
            raise ValidationException(
                "Usuários inválidos. Informe ids separados por vírgula.",
                field="usuarios",
            )
        return ids or None

    def horarios(self, data_inicio: str, data_final: str, usuarios: str | None) -> dict:
        """Relatório "Horário de chegada e saída dos usuários" da v2.

        Junta o ponto diário (registro_entrada) e os dias de plantão marcados no
        período, com a situação da conferência de cada linha.
        """
        inicio, fim = self._parse_range(data_inicio, data_final)
        ids = self._parse_usuarios(usuarios)
        unidade_id = self._unidade()

        presencas = [
            {
                "id": p["id"],
                "id_usuario": p["id_usuario"],
                "nome": p["nome"],
                "urole": p["urole"],
                "data": utc_para_brasilia(p["data_entrada"]).date().isoformat(),
                "entrada": utc_para_brasilia(p["data_entrada"]).strftime("%H:%M"),
                "saida": utc_para_brasilia(p["data_saida"]).strftime("%H:%M"),
                "confirmacao": p["confirmacao"],
            }
            for p in self.repository.presencas_no_periodo(
                inicio, fim, ids, unidade_id=unidade_id
            )
        ]
        plantoes = [
            {
                "id": m["id"],
                "id_usuario": m["id_usuario"],
                "nome": m["nome"],
                "urole": m["urole"],
                "data": m["data_marcada"].isoformat(),
                "confirmacao": m["confirmacao"],
            }
            for m in self.repository.plantoes_no_periodo(
                inicio, fim, ids, unidade_id=unidade_id
            )
        ]
        return {
            "presencas": presencas,
            "plantoes": plantoes,
            "total_presencas": len(presencas),
            "total_plantoes": len(plantoes),
        }
