/** Unidade de atendimento da DAJ (Belo Horizonte, Nova Lima). */
export type Unidade = {
	id: number;
	nome: string;
	sigla: string;
	cidade?: string | null;
	ativa: boolean;
	criado: string;
};
