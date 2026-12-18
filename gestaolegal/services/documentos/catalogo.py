"""Catálogo dos documentos: um registro por tipo, com os campos do modelo.

Cada campo diz a variável do DOCX, o rótulo da tela, o tipo, se é
obrigatório e de onde vem o valor sugerido. `origem` lê do cadastro (grupo
"Dados do cadastro"); sem `origem`, o campo é "A preencher", com `padrao`
opcional (hoje, "RG"...). As funções só leem o `Contexto` já montado pelo
service, sem SQL próprio.

Fica em código nesta etapa. Um modelo instalado só pode pedir variáveis que
o catálogo do tipo dele conhece (`variaveis_do_tipo`): é o que o script de
instalação e a geração conferem.
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Callable

from gestaolegal.models.assistido import Assistido
from gestaolegal.models.atendido import Atendido
from gestaolegal.models.caso import Caso
from gestaolegal.models.endereco import Endereco
from gestaolegal.models.processo import Processo
from gestaolegal.models.user import User
from gestaolegal.services.documentos import formatacao as fmt
from gestaolegal.utils.tempo import hoje_brasilia

TIPOS_CAMPO = ("texto", "cpf", "uf", "data", "hora", "cnj", "cidade", "numero", "lista", "colaboradores")
SIGLAS_IDENTIDADE = ("RG", "CNH", "CTPS", "Passaporte", "RNE", "Carteira funcional")
LISTA_MAX = 10


@dataclass
class Contexto:
    """Registros do dono, lidos uma vez e já filtrados por tenant e unidade."""

    usuario: User
    caso: Caso | None = None
    processo: Processo | None = None
    atendido: Atendido | None = None
    assistido: Assistido | None = None
    endereco: Endereco | None = None
    orientador: User | None = None
    estagiario: User | None = None
    oabs: dict[int, tuple[str, str]] = field(default_factory=dict)  # id_usuario -> (UF, número)
    cidade_unidade: str = ""
    # Última passagem do atendido pela fila da unidade (horário de Brasília).
    chegada: datetime | None = None
    saida: datetime | None = None
    # Pessoas da unidade com OAB, para escolher substabelecidos. Só é lido
    # quando o tipo tem campo `colaboradores`.
    pessoas_com_oab: list[dict[str, str]] = field(default_factory=list)
    hoje: date = field(default_factory=hoje_brasilia)

    def oab(self, usuario: User | None) -> tuple[str, str]:
        if usuario is None or usuario.id is None:
            return "", ""
        return self.oabs.get(usuario.id) or fmt.oab(usuario.oab)


Origem = Callable[[Contexto], Any]


@dataclass(frozen=True)
class Campo:
    nome: str
    rotulo: str
    tipo: str = "texto"
    obrigatorio: bool = True
    origem: Origem | None = None
    descricao_origem: str = ""  # "do cadastro do atendido"
    padrao: Origem | None = None
    maximo: int = 200
    sugestoes: tuple[str, ...] = ()
    ajuda: str = ""
    # Variáveis do DOCX que o campo preenche, quando não é só `nome`.
    variaveis: tuple[str, ...] = ()
    expandir: Callable[[Any], dict[str, Any]] | None = None
    opcoes: Origem | None = None  # escolhas oferecidas na tela (colaboradores)

    @property
    def grupo(self) -> str:
        return "cadastro" if self.origem else "preencher"

    def nomes_no_modelo(self) -> tuple[str, ...]:
        return self.variaveis or (self.nome,)


@dataclass(frozen=True)
class TipoDocumento:
    tipo: str
    titulo: str
    descricao: str
    donos: tuple[str, ...]  # caso, processo, atendido
    campos: tuple[Campo, ...]


# Origens comuns ------------------------------------------------------------

def _nome(c: Contexto):
    return c.atendido.nome if c.atendido else None


def _cpf(c: Contexto):
    return fmt.cpf(c.atendido.cpf) if c.atendido and c.atendido.cpf else None


def _rg(c: Contexto):
    return c.assistido.rg if c.assistido and c.assistido.rg else None


def _uf_endereco(c: Contexto):
    return fmt.uf(c.endereco.estado) if c.endereco else ""


def _cidade_unidade(c: Contexto):
    return c.cidade_unidade


def _hoje(c: Contexto):
    return c.hoje.isoformat()


def _numero_processo(c: Contexto):
    return fmt.cnj(c.processo.numero) if c.processo and c.processo.numero else None


def _identificacao_processo(c: Contexto):
    return (c.processo.identificacao or "")[:200] if c.processo else ""


def _num_caso(c: Contexto):
    return str(c.caso.id) if c.caso else None


def _usuario_nome(qual: str) -> Origem:
    return lambda c: getattr(c, qual).nome if getattr(c, qual) else None


def _usuario_oab(qual: str, parte: int) -> Origem:
    return lambda c: c.oab(getattr(c, qual))[parte] or None


# Blocos de campos reaproveitados entre modelos -------------------------------

DO_ATENDIDO = "do cadastro do atendido"
DA_TRIAGEM = "da triagem do assistido"


def identificacao(
    *, nome_rg: str = "num_rg", nome_cpf: str = "num_cpf", nome_sigla: str = "sigla_identidade",
    uf: bool = True, documento: bool = True,
) -> tuple[Campo, ...]:
    """Nome, CPF e documento de identidade do assistido, com os nomes de cada modelo."""
    campos = [
        Campo("nome_assistido", "Nome do(a) assistido(a)", origem=_nome, descricao_origem=DO_ATENDIDO, maximo=120),
        Campo(nome_cpf, "CPF", "cpf", origem=_cpf, descricao_origem=DO_ATENDIDO),
    ]
    if documento:
        campos.append(Campo(nome_sigla, "Tipo do documento de identidade", padrao=lambda c: "RG",
                            sugestoes=SIGLAS_IDENTIDADE, maximo=30))
    if documento and uf:
        campos.append(Campo("sigla_estado_identidade", "UF de emissão do documento", "uf", padrao=_uf_endereco,
                            ajuda="Sugestão tirada do endereço do atendido."))
    if documento:
        campos.append(Campo(nome_rg, "Número do documento de identidade", origem=_rg,
                            descricao_origem=DA_TRIAGEM, maximo=30))
    return tuple(campos)


def local_e_data(*, cidade: str = "cidade_assinatura", data: str = "data_assinatura") -> tuple[Campo, ...]:
    return (
        Campo(cidade, "Local da assinatura", "cidade", padrao=_cidade_unidade, maximo=100),
        Campo(data, "Data da assinatura", "data", padrao=_hoje),
    )


def _hora(qual: str) -> Origem:
    return lambda c: getattr(c, qual).strftime("%H:%M") if getattr(c, qual) else None


DA_FILA = "da fila de atendimento"
TIPO_ACAO = Campo("tipo_acao", "Tipo da ação", padrao=_identificacao_processo, ajuda="Por exemplo: ação de alimentos.")
NUM_CASO = Campo("num_caso", "Número do caso", "numero", origem=_num_caso, descricao_origem="do caso", maximo=10)

PROCURACAO = TipoDocumento(
    tipo="procuracao",
    titulo="Procuração",
    descricao="Procuração do assistido para o orientador e o estagiário.",
    donos=("caso", "processo"),
    campos=(
        *identificacao(),
        Campo("nome_orientador", "Nome do(a) orientador(a)", origem=_usuario_nome("orientador"),
              descricao_origem="do orientador do caso", maximo=120),
        Campo("uf_oab_orientador", "UF da OAB do(a) orientador(a)", "uf", origem=_usuario_oab("orientador", 0),
              descricao_origem="da OAB do orientador"),
        Campo("num_oab_orientador", "Número da OAB do(a) orientador(a)", "numero",
              origem=_usuario_oab("orientador", 1), descricao_origem="da OAB do orientador", maximo=15),
        Campo("nome_estagiario", "Nome do(a) estagiário(a)", obrigatorio=False, origem=_usuario_nome("estagiario"),
              descricao_origem="do estagiário do caso", maximo=120),
        Campo("uf_oab_estagiario", "UF da OAB do(a) estagiário(a)", "uf", obrigatorio=False,
              origem=_usuario_oab("estagiario", 0), descricao_origem="da OAB do estagiário"),
        Campo("num_oab_estagiario", "Número da OAB do(a) estagiário(a)", "numero", obrigatorio=False,
              origem=_usuario_oab("estagiario", 1), descricao_origem="da OAB do estagiário", maximo=15),
        TIPO_ACAO,
        Campo("num_acao", "Número do processo", "cnj", obrigatorio=False, origem=_numero_processo,
              descricao_origem="do processo", maximo=25,
              ajuda="Sem número, a procuração cita só o tipo da ação."),
        *local_e_data(),
    ),
)

HIPOSSUFICIENCIA = TipoDocumento(
    tipo="declaracao_hipossuficiencia",
    titulo="Declaração de hipossuficiência",
    descricao="Declaração do assistido para pedir a justiça gratuita.",
    donos=("atendido", "caso"),
    campos=(*identificacao(uf=False), *local_e_data(cidade="cidade")),
)

VERACIDADE = TipoDocumento(
    tipo="declaracao_veracidade",
    titulo="Declaração de veracidade e responsabilidade",
    descricao="Declaração de veracidade das informações prestadas pelo assistido.",
    donos=("atendido", "caso", "processo"),
    campos=(*identificacao(), TIPO_ACAO, NUM_CASO, *local_e_data()),
)

CIENCIA_TRABALHISTA = TipoDocumento(
    tipo="declaracao_ciencia_trabalhista",
    titulo="Declaração de ciência e responsabilidade trabalhista",
    descricao="Ciência do assistido sobre custas e honorários na reclamação trabalhista.",
    donos=("atendido", "caso"),
    campos=(
        *identificacao(nome_sigla="doc_identidade_assistido", nome_rg="num_identidade_assistido", uf=False),
        NUM_CASO,
        *local_e_data(),
    ),
)

COMPARECIMENTO = TipoDocumento(
    tipo="declaracao_comparecimento",
    titulo="Declaração de comparecimento",
    descricao="Comprova o comparecimento do atendido, com os horários da fila.",
    donos=("atendido",),
    campos=(
        *identificacao(documento=False),
        Campo("hora_inicial", "Hora de chegada", "hora", origem=_hora("chegada"), descricao_origem=DA_FILA),
        Campo("hora_final", "Hora de saída", "hora", origem=_hora("saida"), descricao_origem=DA_FILA),
        Campo("data_comparecimento", "Dia do comparecimento", "data",
              origem=lambda c: c.chegada.date().isoformat() if c.chegada else None,
              descricao_origem=DA_FILA, padrao=_hoje),
        *local_e_data(cidade="cidade"),
        Campo("nome_colaborador", "Nome de quem assina", origem=_usuario_nome("usuario"),
              descricao_origem="do seu cadastro", maximo=120),
        Campo("uf_oab", "UF da OAB de quem assina", "uf", obrigatorio=False, origem=_usuario_oab("usuario", 0),
              descricao_origem="da sua OAB"),
        Campo("num_oab", "Número da OAB de quem assina", "numero", obrigatorio=False,
              origem=_usuario_oab("usuario", 1), descricao_origem="da sua OAB", maximo=15),
    ),
)

# Documentos com lista ---------------------------------------------------------

ESTADO_CIVIL = {
    "solteiro": "solteiro(a)", "casado": "casado(a)", "divorciado": "divorciado(a)",
    "separado": "separado(a)", "uniao": "em união estável", "viuvo": "viúvo(a)",
}
DO_ENDERECO = "do endereço do atendido"


def _endereco(attr: str) -> Origem:
    return lambda c: getattr(c.endereco, attr) if c.endereco and getattr(c.endereco, attr) else None


def endereco(*, cidade: str) -> tuple[Campo, ...]:
    return (
        Campo("logradouro", "Logradouro", origem=_endereco("logradouro"), descricao_origem=DO_ENDERECO, maximo=100),
        Campo("num_residencial", "Número", origem=_endereco("numero"), descricao_origem=DO_ENDERECO, maximo=8),
        Campo("complemento", "Complemento", obrigatorio=False, origem=_endereco("complemento"),
              descricao_origem=DO_ENDERECO, maximo=100),
        Campo("bairro", "Bairro", origem=_endereco("bairro"), descricao_origem=DO_ENDERECO, maximo=100),
        Campo(cidade, "Cidade", origem=_endereco("cidade"), descricao_origem=DO_ENDERECO, maximo=100),
        Campo("sigla_estado", "UF", "uf", origem=lambda c: _uf_endereco(c) or None, descricao_origem=DO_ENDERECO),
        Campo("cep", "CEP", origem=_endereco("cep"), descricao_origem=DO_ENDERECO, maximo=9),
    )


def _documentos(itens: list[str]) -> dict[str, Any]:
    """`doc_1..doc_10` e `decisao`, `decisao2`..`decisao9` dos modelos do docsdaj.

    `decisao<k>` diz se há documento depois do k-ésimo (os `{%p if %}` aninhados).
    """
    contexto: dict[str, Any] = {f"doc_{i}": "" for i in range(1, LISTA_MAX + 1)}
    contexto.update({f"doc_{i}": item for i, item in enumerate(itens, start=1)})
    for k in range(1, LISTA_MAX):
        contexto["decisao" if k == 1 else f"decisao{k}"] = len(itens) > k
    return contexto


DOCUMENTOS = Campo(
    "documentos", "Documentos", "lista", maximo=200, expandir=_documentos,
    variaveis=(*(f"doc_{i}" for i in range(1, LISTA_MAX + 1)),
               *("decisao" if k == 1 else f"decisao{k}" for k in range(1, LISTA_MAX))),
    ajuda=f"Um documento por linha, até {LISTA_MAX}.",
)


def patrono_e_colaboradores() -> tuple[Campo, ...]:
    return (
        Campo("nome_patrono_atual", "Nome de quem substabelece", origem=_usuario_nome("orientador"),
              descricao_origem="do orientador do caso", maximo=120),
        Campo("patrono_estadooab", "UF da OAB de quem substabelece", "uf", origem=_usuario_oab("orientador", 0),
              descricao_origem="da OAB do orientador"),
        Campo("patrono_numoab", "Número da OAB de quem substabelece", "numero",
              origem=_usuario_oab("orientador", 1), descricao_origem="da OAB do orientador", maximo=15),
        Campo("colaboradores", "Substabelecidos", "colaboradores", opcoes=lambda c: c.pessoas_com_oab,
              ajuda="Escolha entre as pessoas da unidade com OAB ou digite nome e OAB."),
    )


def _num_autos(c: Contexto):
    return _numero_processo(c)


SUBSTABELECIMENTO = TipoDocumento(
    tipo="substabelecimento",
    titulo="Substabelecimento",
    descricao="Substabelecimento com reservas, do orientador para os colaboradores.",
    donos=("processo", "caso"),
    campos=(
        *patrono_e_colaboradores(),
        *identificacao(documento=False),
        TIPO_ACAO,
        Campo("num_autos", "Número do processo", "cnj", origem=_num_autos, descricao_origem="do processo", maximo=25),
        *local_e_data(),
    ),
)

PETICAO_JUNTADA = TipoDocumento(
    tipo="peticao_juntada_substabelecimento",
    titulo="Petição de juntada de substabelecimento",
    descricao="Petição de juntada, seguida do substabelecimento.",
    donos=("processo", "caso"),
    campos=(
        Campo("juizo_competente", "Juízo", origem=lambda c: c.processo.vara if c.processo else None,
              descricao_origem="da vara do processo", maximo=200),
        Campo("num_autos", "Número do processo", "cnj", origem=_num_autos, descricao_origem="do processo", maximo=25),
        *identificacao(documento=False),
        *patrono_e_colaboradores(),
        TIPO_ACAO,
        *local_e_data(cidade="cidade", data="data"),
    ),
)

RECIBO = TipoDocumento(
    tipo="recibo_documentos",
    titulo="Recibo de documentos",
    descricao="Recibo dos documentos entregues pelo atendido.",
    donos=("atendido", "caso"),
    campos=(
        Campo("nome_recebedor", "Quem recebe", origem=_usuario_nome("usuario"), descricao_origem="do seu cadastro",
              maximo=120),
        Campo("num_cpf_recebedor", "CPF de quem recebe", "cpf",
              origem=lambda c: fmt.cpf(c.usuario.cpf) if c.usuario.cpf else None, descricao_origem="do seu cadastro"),
        Campo("num_rg_recebedor", "RG de quem recebe", origem=lambda c: c.usuario.rg or None,
              descricao_origem="do seu cadastro", maximo=30),
        Campo("nome_entregador", "Quem entrega", origem=_nome, descricao_origem=DO_ATENDIDO, maximo=120),
        Campo("num_cpf_entregador", "CPF de quem entrega", "cpf", origem=_cpf, descricao_origem=DO_ATENDIDO),
        Campo("num_rg_entregador", "RG de quem entrega", origem=_rg, descricao_origem=DA_TRIAGEM, maximo=30),
        NUM_CASO,
        DOCUMENTOS,
        *local_e_data(cidade="cidade"),
    ),
)

ISENCAO_CUSTAS = TipoDocumento(
    tipo="pedido_isencao_custas",
    titulo="Pedido de isenção de custas cartorárias",
    descricao="Pedido de isenção de emolumentos ao cartório.",
    donos=("atendido", "caso"),
    campos=(
        Campo("enderecamento_cartorio", "Cartório (endereçamento)", maximo=200,
              ajuda="Por exemplo: Oficial do Cartório de Registro Civil de ..."),
        *identificacao(nome_cpf="num_cpf_assistido", nome_rg="num_rg_assistido"),
        Campo("nacionalidade_assistido", "Nacionalidade", padrao=lambda c: "brasileiro(a)", maximo=40),
        Campo("estado_civil_assistido", "Estado civil",
              origem=lambda c: ESTADO_CIVIL.get(c.atendido.estado_civil or "", c.atendido.estado_civil)
              if c.atendido else None, descricao_origem=DO_ATENDIDO, maximo=40),
        Campo("profissao_assistido", "Profissão", origem=lambda c: c.assistido.profissao if c.assistido else None,
              descricao_origem=DA_TRIAGEM, maximo=80),
        Campo("filiacao_assistido", "Filiação", maximo=200, ajuda="Nome da mãe e do pai."),
        *endereco(cidade="cidade"),
        Campo("telefone_assistido", "Telefone", origem=lambda c: (c.atendido.celular or c.atendido.telefone)
              if c.atendido else None, descricao_origem=DO_ATENDIDO, maximo=18),
        Campo("telefone_assistido2", "Outro telefone", obrigatorio=False,
              origem=lambda c: c.atendido.telefone if c.atendido and c.atendido.celular else None,
              descricao_origem=DO_ATENDIDO, maximo=18),
        Campo("email_assistido", "E-mail", obrigatorio=False, origem=lambda c: c.atendido.email if c.atendido else None,
              descricao_origem=DO_ATENDIDO, maximo=80),
        DOCUMENTOS,
        Campo("data", "Data", "data", padrao=_hoje),
    ),
)

DESARQUIVAMENTO = TipoDocumento(
    tipo="requerimento_desarquivamento",
    titulo="Requerimento de desarquivamento",
    descricao="Pedido de desarquivamento do caso.",
    donos=("caso",),
    campos=(
        *identificacao(),
        *endereco(cidade="cidade_assistido"),
        NUM_CASO,
        Campo("razoes_desarquivamento", "Razões do desarquivamento", maximo=2000),
        Campo("data_arquivamento", "Data do arquivamento", "data"),
        Campo("motivos_arquivamento", "Motivos do arquivamento", maximo=1000),
        Campo("num_acao", "Número do processo", "cnj", obrigatorio=False, origem=_numero_processo,
              descricao_origem="do processo", maximo=25, variaveis=("num_acao", "decisao"),
              expandir=lambda v: {"num_acao": v, "decisao": bool(v)},
              ajuda="Se o caso teve processo."),
        *local_e_data(),
    ),
)

CATALOGO: dict[str, TipoDocumento] = {
    t.tipo: t for t in (
        PROCURACAO, HIPOSSUFICIENCIA, VERACIDADE, CIENCIA_TRABALHISTA, COMPARECIMENTO,
        SUBSTABELECIMENTO, PETICAO_JUNTADA, RECIBO, ISENCAO_CUSTAS, DESARQUIVAMENTO,
    )
}


def variaveis_do_tipo(tipo: TipoDocumento) -> set[str]:
    return {nome for campo in tipo.campos for nome in campo.nomes_no_modelo()}
