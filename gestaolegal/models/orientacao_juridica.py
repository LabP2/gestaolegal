from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from gestaolegal.utils.texto_rico import html_descricao

if TYPE_CHECKING:
    from gestaolegal.models.atendido import Atendido
    from gestaolegal.models.user import UsuarioResumo


@dataclass
class OrientacaoJuridica:
    area_direito: str
    sub_area: str | None
    descricao: str
    status: int
    data_criacao: datetime
    id: int | None = None
    id_usuario: int | None = None
    unidade_id: int | None = None

    atendidos: list["Atendido"] | None = None
    usuario: "UsuarioResumo | None" = None

    def __post_init__(self):
        # Texto antigo vira HTML; o HTML passa de novo pelo filtro.
        self.descricao = html_descricao(self.descricao)


@dataclass
class OrientacaoJuridicaDetail:
    id: int
    area_direito: str
    sub_area: str | None
    data_criacao: datetime
    status: bool
    atendidos: list["Atendido"]
    descricao: str
    usuario: "UsuarioResumo | None"


@dataclass
class OrientacaoJuridicaListItem:
    id: int
    area_direito: str
    sub_area: str | None
    descricao: str
    atendidos: list[str]
    usuario: "UsuarioResumo | None"
    data_criacao: datetime
    status: bool
