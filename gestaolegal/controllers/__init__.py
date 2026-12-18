from .antivirus_controller import antivirus_controller
from .ambiente_controller import ambiente_controller
from .arquivo_controller import arquivo_controller
from .assistencia_judiciaria_controller import assistencia_judiciaria_controller
from .atendido_controller import atendido_controller as atendido_controller_api
from .auth_controller import auth_controller
from .caso_controller import caso_controller
from .evento_controller import evento_controller
from .djen_controller import djen_controller
from .documento_controller import documento_controller
from .etiqueta_controller import etiqueta_controller
from .fila_atendimento_controller import fila_atendimento_controller
from .notificacao_controller import notificacao_controller
from .orientacao_juridica_controller import (
    orientacao_juridica_controller as orientacao_juridica_controller_api,
)
from .plantao_controller import plantao_controller
from .parte_controller import parte_controller
from .processo_controller import processo_controller
from .plataforma_controller import plataforma_controller
from .presenca_controller import presenca_controller
from .relatorio_controller import relatorio_controller
from .roteiro_controller import roteiro_controller
from .search_controller import search_controller
from .unidade_controller import unidade_controller
from .user_controller import user_controller

routes = [
    (antivirus_controller, "/api/antivirus"),
    (auth_controller, "/api/auth"),
    (ambiente_controller, "/api/ambiente"),
    (user_controller, "/api/user"),
    (atendido_controller_api, "/api/atendido"),
    (caso_controller, "/api/caso"),
    (evento_controller, "/api/evento"),
    (arquivo_controller, "/api/arquivo"),
    (notificacao_controller, "/api/notificacao"),
    (orientacao_juridica_controller_api, "/api/orientacao_juridica"),
    (assistencia_judiciaria_controller, "/api/assistencia_judiciaria"),
    (fila_atendimento_controller, "/api/fila_atendimento"),
    (plantao_controller, "/api/plantao"),
    (presenca_controller, "/api/presenca"),
    (roteiro_controller, "/api/roteiro"),
    (relatorio_controller, "/api/relatorio"),
    (search_controller, "/api/search"),
    (unidade_controller, "/api/unidades"),
    (plataforma_controller, "/api/plataforma"),
    # /api/djen/... e /api/processos/<id>/djen/buscar (docs/plano-djen.md, §5).
    (djen_controller, "/api"),
    # Lista geral e processo sem caso (docs/plano-processos-avulsos.md, §3).
    (processo_controller, "/api/processos"),
    (parte_controller, "/api/partes"),
    (etiqueta_controller, "/api/etiquetas"),
    (documento_controller, "/api/documentos"),
]
