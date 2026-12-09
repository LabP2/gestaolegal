from dataclasses import dataclass
from datetime import date, datetime
from typing import Any


@dataclass
class Anexo:
    link_arquivo: str
    id_caso: int | None = None

    id: int | None = None
    indisponivel_origem: bool = False
    # Nulos nos anexos anteriores aos metadados; o serviço completa `nome`.
    nome: str | None = None
    tamanho: int | None = None
    criado_em: datetime | None = None
    id_criado_por: int | None = None
    criado_por: dict[str, Any] | None = None
    # Nulo = raiz do caso.
    id_pasta: int | None = None
    id_orientacao: int | None = None
    id_processo: int | None = None
    id_evento: int | None = None
    id_atendido: int | None = None


@dataclass
class Pasta:
    id: int
    nome: str
    criado_em: datetime
    id_orientacao: int | None = None
    id_processo: int | None = None
    id_evento: int | None = None
    id_atendido: int | None = None
    id_pasta_pai: int | None = None
    id_caso: int | None = None
    id_criado_por: int | None = None
