import type { Anexo as ArquivoCaso } from './anexo.ts';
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

export type { Anexo as ArquivoCaso, Pasta as PastaCaso } from './anexo.ts';

/** Papéis que anexam arquivos ao caso (mesma regra do backend). */
export const CASO_PAPEIS_ANEXAM = ['admin', 'orient', 'prof', 'estag_direito', 'colab_ext'];
/** Papéis que substituem, excluem e renomeiam qualquer arquivo do caso; quem enviou renomeia o próprio. */
export const CASO_PAPEIS_GEREM_ANEXOS = ['admin', 'orient', 'prof'];
