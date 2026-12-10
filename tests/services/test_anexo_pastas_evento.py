"""A leitura preserva a hierarquia das pastas do evento e isola seu dono."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from gestaolegal.services.anexo_politicas import POLITICAS_ANEXO
from gestaolegal.services.anexo_service import AnexoService
from gestaolegal.exceptions import NotFoundException


def service(visivel=True):
    servico = AnexoService.__new__(AnexoService)
    servico.politica = POLITICAS_ANEXO['evento']
    servico._dono_visivel = Mock(return_value=visivel)
    servico.arquivo_repository = Mock()
    return servico


def test_listar_evento_preserva_pastas_aninhadas():
    servico = service()
    pastas = [
        SimpleNamespace(id=71, id_evento=8, nome='Provas', id_pasta_pai=None),
        SimpleNamespace(id=72, id_evento=8, nome='Audiência', id_pasta_pai=71),
    ]
    servico.arquivo_repository.pastas_do_dono.return_value = pastas
    assert servico.pastas(8) == pastas
    servico._dono_visivel.assert_called_once_with(8)
    servico.arquivo_repository.pastas_do_dono.assert_called_once_with('id_evento', 8)


def test_evento_invisivel_nao_consulta_pastas():
    servico = service(visivel=False)
    with pytest.raises(NotFoundException):
        servico.pastas(8)
    servico.arquivo_repository.pastas_do_dono.assert_not_called()
