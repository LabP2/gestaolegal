from dataclasses import dataclass
from datetime import date, datetime
from typing import Any


@dataclass
class ArquivoCaso:
    id_caso: int
    link_arquivo: str

    id: int | None = None
    indisponivel_origem: bool = False
    # Nulos nos anexos anteriores aos metadados; o serviço completa `nome`.
    nome: str | None = None
    tamanho: int | None = None
    criado_em: datetime | None = None
    id_criado_por: int | None = None
    criado_por: dict[str, Any] | None = None


@dataclass
class AnexoEventoDoCaso:
    """Anexo de evento listado na pasta virtual "Eventos" do caso."""

    id: int
    id_evento: int
    nome: str
    indisponivel_origem: bool
    evento_tipo: str | None
    evento_descricao: str | None
    data_evento: date | None
