export interface Anexo {
	id: number;
	id_caso?: number | null;
	id_evento?: number | null;
	id_processo?: number | null;
	id_orientacao?: number | null;
	id_atendido?: number | null;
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
export interface Pasta {
	id: number;
	id_pasta_pai?: number | null;
	id_caso?: number | null;
	id_evento?: number | null;
	id_processo?: number | null;
	id_orientacao?: number | null;
	id_atendido?: number | null;
	nome: string;
	criado_em: string;
	id_criado_por: number | null;
}

export interface NoArvore {
	chave: string;
	tipo: 'grupo' | 'dono';
	dono: { tipo: string; id: number } | null;
	rotulo: string;
	arquivos: number;
	filhos: boolean;
	pode_enviar: boolean;
	pode_gerir?: boolean;
}
export interface Arvore {
	no: string;
	itens: NoArvore[];
	total: number;
	page: number;
	per_page: number;
}

export const ANEXO_PAPEIS_ANEXAM = ['admin', 'orient', 'prof', 'estag_direito', 'colab_ext'];
export const ANEXO_PAPEIS_GEREM = ['admin', 'orient', 'prof'];
