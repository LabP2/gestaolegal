import type { ArquivoCaso } from './caso';

/** Mesmos papéis que anexam arquivo no dono (DocumentoService.PAPEIS_GERAM). */
export const DOCUMENTO_PAPEIS_GERAM = ['admin', 'orient', 'prof', 'estag_direito', 'colab_ext'];

export type DonoDocumento = 'caso' | 'processo' | 'atendido';

/** Tipo com modelo instalado no NPJ (GET /documentos). */
export interface TipoDocumento {
	tipo: string;
	titulo: string;
	descricao: string;
	donos: DonoDocumento[];
}

export type TipoCampoDocumento =
	| 'texto'
	| 'cpf'
	| 'uf'
	| 'data'
	| 'hora'
	| 'cnj'
	| 'cidade'
	| 'numero'
	| 'oab'
	| 'lista'
	| 'colaboradores';

export interface Colaborador {
	nome: string;
	uf_oab: string;
	num_oab: string;
}

export type ValorCampo = string | string[] | Colaborador[];

export interface CampoDocumento {
	nome: string;
	rotulo: string;
	tipo: TipoCampoDocumento;
	obrigatorio: boolean;
	grupo: 'cadastro' | 'preencher';
	/** "do cadastro do atendido" quando o valor veio do banco. */
	origem: string;
	valor: ValorCampo;
	maximo: number;
	sugestoes: string[];
	ajuda: string;
	/** Para `colaboradores`: pessoas do NPJ com OAB, para escolher. */
	opcoes?: Colaborador[];
}

/** GET /<dono>/<id>/documentos/campos */
export interface FormularioDocumento {
	tipo: string;
	titulo: string;
	dono: { tipo: DonoDocumento; id: number };
	atendidos: { id: number; nome: string }[];
	atendido_id: number | null;
	processos: { id: number; numero: string | null; identificacao: string | null }[];
	processo_id: number | null;
	campos: CampoDocumento[];
}

/** POST /<dono>/<id>/documentos/gerar */
export interface DocumentoGerado {
	arquivo: ArquivoCaso;
	dono: { tipo: DonoDocumento; id: number };
	modelo_sha256: string;
}

export const DONO_DOCUMENTO_LABEL: Record<DonoDocumento, string> = {
	caso: 'a partir de um caso',
	processo: 'a partir de um processo',
	atendido: 'a partir de um atendido'
};

/** Prefixo da API do dono (o processo usa o plural). */
export function apiDoDono(tipo: DonoDocumento, id: number): string {
	return `${tipo === 'processo' ? 'processos' : tipo}/${id}`;
}

/** Aba Arquivos da ficha do dono. */
export function arquivosDoDono(tipo: DonoDocumento, id: number): string {
	const ficha = {
		caso: `/casos/${id}`,
		processo: `/processos/${id}`,
		atendido: `/plantao/atendidos-assistidos/${id}`
	}[tipo];
	return `${ficha}?aba=arquivos`;
}

/** `caso:12` -> { tipo, id }; inválido -> null. */
export function lerDono(texto: string | null): { tipo: DonoDocumento; id: number } | null {
	const achado = /^(caso|processo|atendido):([1-9]\d{0,9})$/.exec(texto ?? '');
	return achado ? { tipo: achado[1] as DonoDocumento, id: Number(achado[2]) } : null;
}
