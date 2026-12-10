"""Política do dono: acesso, categoria do volume e histórico, sem herança."""
from dataclasses import dataclass
from typing import Callable, Any

from gestaolegal.repositories.caso_repository import CasoRepository
from gestaolegal.repositories.evento_repository import EventoRepository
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


def _evento_visivel(dono_id: int, *, envio: bool = False):
    evento = EventoRepository().find_by_id(dono_id)
    if evento and evento.status and _caso_visivel(evento.id_caso, envio=envio):
        return evento
    return None


def _atendido_visivel(dono_id: int, *, envio: bool = False):
    from gestaolegal.repositories.atendido_repository import AtendidoRepository
    unidades = RequestContext.get_unidade_ativa() if envio else RequestContext.get_unidades_visiveis()
    return AtendidoRepository().find_by_id(dono_id, unidade_id=unidades)


def _orientacao_visivel(dono_id: int, *, envio: bool = False):
    from gestaolegal.repositories.orientacao_juridica_repository import OrientacaoJuridicaRepository
    unidades = RequestContext.get_unidade_ativa() if envio else RequestContext.get_unidades_visiveis()
    return OrientacaoJuridicaRepository().find_by_id(dono_id, unidade_id=unidades)


def _processo_visivel(dono_id: int, *, envio: bool = False):
    from gestaolegal.services.processo_service import ProcessoService
    from gestaolegal.exceptions import NotFoundException
    unidades = RequestContext.get_unidade_ativa() if envio else RequestContext.get_unidades_visiveis()
    try:
        return ProcessoService()._visivel(dono_id, RequestContext.get_current_user(), unidades)
    except NotFoundException:
        return None


def _sem_historico(*args):
    pass


def _criador_evento(dono_id: int, user_id: int) -> bool:
    evento = _evento_visivel(dono_id)
    return evento is not None and evento.id_criado_por == user_id


@dataclass(frozen=True)
class PoliticaAnexo:
    coluna: str
    categoria: str
    rotulo: str
    visivel: Callable[..., Any]
    registrar: Callable[..., None]
    papeis_anexam: tuple[str, ...] = PAPEIS_ANEXAM
    papeis_gerem: tuple[str, ...] = PAPEIS_GEREM_ANEXOS
    autor_pode_excluir: bool = False
    gestor_adicional: Callable[[int, int], bool] = lambda dono_id, user_id: False
    permite_pastas: bool = True


POLITICAS_ANEXO = {
    "atendido": PoliticaAnexo("id_atendido", "atendidos", "Atendido", _atendido_visivel, _sem_historico),
    "orientacao": PoliticaAnexo("id_orientacao", "orientacoes", "Orientação", _orientacao_visivel, _sem_historico),
    "processo": PoliticaAnexo("id_processo", "processos", "Processo", _processo_visivel, _sem_historico),
    "evento": PoliticaAnexo("id_evento", "eventos", "Evento", _evento_visivel, _sem_historico,
                            autor_pode_excluir=True, gestor_adicional=_criador_evento, permite_pastas=False),
    "caso": PoliticaAnexo("id_caso", "casos", "Caso", _caso_visivel, _historico_caso),
}

# Regras confirmadas por Roberto, centralizadas para futuras alterações.
PASTAS_PROFUNDIDADE_MAX = 5
PASTAS_RESERVADAS_RAIZ = {"id_caso": ("Eventos", "Processos")}
