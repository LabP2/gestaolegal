import type { UsuarioResumo } from './user';
import type { Atendido } from './atendido';
import type { Processo } from './processo';

export interface Caso {
	id: number;
	/** `GET /api/caso/<id>`: o usuário pode editar os processos deste caso. */
	pode_editar_processos?: boolean;
	unidade_id: number;
	id_usuario_responsavel: number;
	usuario_responsavel: UsuarioResumo;
	area_direito: string;
	sub_area: string | null;
	clientes: Atendido[];
	id_orientador: number | null;
	orientador: UsuarioResumo | null;
	id_estagiario: number | null;
	estagiario: UsuarioResumo | null;
	id_colaborador: number | null;
	colaborador: UsuarioResumo | null;
	data_criacao: string;
	id_criado_por: number;
	criado_por: UsuarioResumo;
	data_modificacao: string | null;
	id_modificado_por: number | null;
	modificado_por: UsuarioResumo | null;
	situacao_deferimento: string;
	justif_indeferimento: string | null;
	status: boolean;
	descricao: string | null;
	numero_ultimo_processo: number | null;
	processos?: Processo[];
	arquivos?: ArquivoCaso[];
}

export interface ListCaso {
	id: number;
	area_direito: string;
	sub_area: string | null;
	situacao_deferimento: string;
	status: boolean;
	descricao: string | null;
	data_criacao: string;
	usuario_responsavel: UsuarioResumo;
	estagiario: UsuarioResumo | null;
	clientes: Atendido[];
}

export interface ArquivoCaso {
	id: number;
	link_arquivo: string;
	indisponivel_origem: boolean;
	/** Nome de exibição, com acentos; nos anexos antigos vem da referência. */
	nome: string;
	/** Nulos nos anexos anteriores aos metadados. */
	tamanho: number | null;
	criado_em: string | null;
	id_criado_por: number | null;
	criado_por: { id: number; nome: string } | null;
	/** Pasta do caso; nulo = raiz. */
	id_pasta?: number | null;
}

/** Pasta do caso (`GET caso/:id/pastas`), até cinco níveis. */
export interface PastaCaso {
	id: number;
	id_pasta_pai?: number | null;
	id_caso: number;
	nome: string;
	criado_em: string;
	id_criado_por: number | null;
}

/** Anexo de evento listado na pasta virtual "Eventos" (`GET caso/:id/anexos-eventos`). */
export interface AnexoEventoDoCaso {
	id: number;
	id_evento: number;
	nome: string;
	indisponivel_origem: boolean;
	evento_tipo: string | null;
	evento_descricao: string | null;
	data_evento: string | null;
}

/** Papéis que anexam arquivos ao caso (mesma regra do backend). */
export const CASO_PAPEIS_ANEXAM = ['admin', 'orient', 'prof', 'estag_direito', 'colab_ext'];
/** Papéis que substituem, excluem e renomeiam qualquer arquivo do caso; quem enviou renomeia o próprio. */
export const CASO_PAPEIS_GEREM_ANEXOS = ['admin', 'orient', 'prof'];
