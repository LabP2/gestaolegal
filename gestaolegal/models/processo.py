from dataclasses import dataclass
from datetime import date, datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from gestaolegal.models.caso import Caso
    from gestaolegal.models.user import UsuarioResumo


@dataclass
class Processo:
    especie: str
    id_caso: int | None
    status: bool
    id_criado_por: int

    id: int | None = None
    numero: str | None = None
    identificacao: str | None = None
    vara: str | None = None
    link: str | None = None
    probabilidade: str | None = None
    posicao_assistido: str | None = None
    valor_causa_inicial: float | None = None
    valor_causa_atual: float | None = None
    data_distribuicao: date | None = None
    data_transito_em_julgado: date | None = None
    obs: str | None = None
    numero_cnj: str | None = None
    djen_pendente: bool = False
    djen_consultado_em: datetime | None = None
    unidade_id: int | None = None
    caso: "Caso | None" = None
    criado_por: "UsuarioResumo | None" = None


@dataclass
class ParteProcesso:
    """Vínculo de parte com o processo (`processo_partes` + projeção da parte,
    docs/plano-partes-processo.md, §7.1). Vale para processo com e sem caso."""

    id: int  # linha de `processo_partes`
    id_parte: int
    nome: str
    tipo: str  # fisica | juridica | orgao_publico
    id_atendido: int | None = None
    polo: str | None = None  # ativo | passivo | outro
    lado: str | None = None  # representado | adversario | interessado; None = revisão
    sem_triagem: bool = False
    pode_editar: bool = False
    # Link para a ficha só quando o usuário vê a unidade do atendido.
    ficha_visivel: bool = False
    origem: str = "processo"  # mantido na transição; a fase 5 remove


@dataclass
class ProcessoListItem:
    """Linha de `GET /api/processos`."""

    id: int
    especie: str
    status: bool
    unidade_id: int
    id_caso: int | None = None
    numero: str | None = None
    numero_cnj: str | None = None
    identificacao: str | None = None
    vara: str | None = None
    data_distribuicao: date | None = None
    partes: list[str] | None = None
    total_publicacoes: int = 0
    etiquetas: list[dict] | None = None  # [{id, nome, cor}]
