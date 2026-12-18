from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from gestaolegal.utils.texto_rico import html_descricao

if TYPE_CHECKING:
    from gestaolegal.models.arquivo_caso import ArquivoCaso
    from gestaolegal.models.atendido import Atendido
    from gestaolegal.models.processo import Processo
    from gestaolegal.models.user import UsuarioResumo


# "deferido" é legado, mas a API ainda aceita gravá-lo.
SITUACOES_EM_ANDAMENTO = ("ativo", "deferido", "aguardando_deferimento")
SITUACOES_ENCERRADAS = ("indeferido", "solucionado", "arquivado")
# Abas da lista de casos (parâmetro "grupo" de GET /caso/).
GRUPOS_SITUACAO = {
    "em_aberto": SITUACOES_EM_ANDAMENTO,
    "encerrados": SITUACOES_ENCERRADAS,
}


@dataclass
class Caso:
    id_usuario_responsavel: int
    area_direito: str
    data_criacao: datetime
    id_criado_por: int
    situacao_deferimento: str
    status: bool

    id: int | None = None
    unidade_id: int | None = None
    sub_area: str | None = None
    id_orientador: int | None = None
    id_estagiario: int | None = None
    id_colaborador: int | None = None
    data_modificacao: datetime | None = None
    id_modificado_por: int | None = None
    justif_indeferimento: str | None = None
    descricao: str | None = None
    numero_ultimo_processo: int | None = None
    usuario_responsavel: "UsuarioResumo | None" = None
    clientes: list["Atendido"] | None = None
    orientador: "UsuarioResumo | None" = None
    estagiario: "UsuarioResumo | None" = None
    colaborador: "UsuarioResumo | None" = None
    criado_por: "UsuarioResumo | None" = None
    modificado_por: "UsuarioResumo | None" = None
    processos: list["Processo"] | None = None
    arquivos: list["ArquivoCaso"] | None = None

    def __post_init__(self):
        # Texto antigo vira HTML; o HTML passa de novo pelo filtro.
        self.descricao = html_descricao(self.descricao)
