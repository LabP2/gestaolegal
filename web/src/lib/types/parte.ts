/** Catálogo de partes do NPJ (docs/plano-partes-processo.md, §7). */

export type TipoParte = 'fisica' | 'juridica' | 'orgao_publico';

export const TIPO_PARTE_LABEL: Record<TipoParte, string> = {
	fisica: 'Pessoa física',
	juridica: 'Pessoa jurídica',
	orgao_publico: 'Órgão público'
};

/** `GET /api/partes/<id>`. Parte ligada a atendido lê nome e documento dele. */
export interface Parte {
	id: number;
	tipo: TipoParte;
	id_atendido: number | null;
	nome: string;
	/** Só dígitos; nulos para quem não pode editar a parte. */
	cpf: string | null;
	cnpj: string | null;
	obs: string | null;
	sem_triagem: boolean;
	pode_editar: boolean;
	/** O usuário vê a unidade do atendido (pode abrir a ficha). */
	ficha_visivel: boolean;
	nomes?: { id: number; nome: string }[];
}

/** Item de `GET /api/partes?q=`: parte do catálogo ou atendido ainda sem parte. */
export interface ParteCandidata {
	id_parte: number | null;
	id_atendido: number | null;
	nome: string;
	tipo: TipoParte;
	sem_triagem: boolean;
	unidade?: string;
}

/** Aviso de `POST /api/partes/conferir` e `PUT /api/partes/<id>`. */
export interface AvisoParte {
	codigo: 'documento_de_atendido' | 'parte_existente';
	mensagem: string;
	id_atendido?: number;
	nome?: string;
	unidade?: string;
}

/** `POST /api/partes/conferir`: consulta, não grava. */
export interface ParteConferida {
	/** Parte ou atendido dono do documento; nula se ninguém tem o documento. */
	candidata: ParteCandidata | null;
	aviso: AvisoParte | null;
}

/** Parte sem atendido, gravada junto com o processo (`partes[].nova`). */
export interface ParteNovaInput {
	tipo: TipoParte;
	nome: string;
	cpf?: string | null;
	cnpj?: string | null;
	obs?: string | null;
}

/** Corpo de `POST /api/partes/conferir`. */
export interface ParteCreateInput {
	tipo: TipoParte;
	nome: string;
	cpf?: string | null;
	cnpj?: string | null;
	obs?: string | null;
	lado?: string | null;
}

/** Corpo de `PUT /api/partes/<id>`: ausente fica; `null` limpa. */
export type ParteUpdateInput = Partial<Omit<ParteCreateInput, 'lado'>>;

/** Item de `GET /api/partes/<id>/auditoria` (só admin; CPF/CNPJ inteiros). */
export interface AuditoriaParte {
	id: number;
	criado_em: string;
	id_usuario: number | null;
	/** Nome do usuário; nulo na migração e em scripts. */
	autor: string | null;
	unidade_id: number | null;
	entidade: 'parte' | 'atendido' | 'processo_parte' | 'parte_nome';
	id_entidade: number;
	origem: string;
	acao: string;
	antes: Record<string, unknown> | null;
	depois: Record<string, unknown> | null;
}
