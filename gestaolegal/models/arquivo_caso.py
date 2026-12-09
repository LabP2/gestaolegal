from dataclasses import dataclass
from datetime import date

from gestaolegal.models.anexo import Anexo, Pasta

ArquivoCaso = Anexo
PastaCaso = Pasta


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
