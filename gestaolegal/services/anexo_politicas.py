"""Política do dono: acesso, categoria do volume e histórico, sem herança."""
from dataclasses import dataclass
from typing import Callable, Any

from gestaolegal.repositories.caso_repository import CasoRepository
from gestaolegal.services.historico_service import HistoricoService
from gestaolegal.utils.request_context import RequestContext

PAPEIS_ANEXAM = ("admin", "orient", "prof", "estag_direito", "colab_ext")
PAPEIS_GEREM_ANEXOS = ("admin", "orient", "prof")


def _caso_visivel(dono_id: int, *, envio: bool = False):
    unidades = (RequestContext.get_unidade_ativa() if envio
                else RequestContext.get_unidades_visiveis())
    return CasoRepository().find_by_id(dono_id, unidade_id=unidades)


def _historico_caso(*args):
    HistoricoService().registrar(*args)


@dataclass(frozen=True)
class PoliticaAnexo:
    coluna: str
    categoria: str
    rotulo: str
    visivel: Callable[..., Any]
    registrar: Callable[..., None]
    papeis_anexam: tuple[str, ...] = PAPEIS_ANEXAM
    papeis_gerem: tuple[str, ...] = PAPEIS_GEREM_ANEXOS


POLITICAS_ANEXO = {
    "caso": PoliticaAnexo("id_caso", "casos", "Caso", _caso_visivel, _historico_caso),
}
