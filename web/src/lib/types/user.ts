import type { Endereco } from './endereco';
import type { Unidade } from './unidade';

export type User = {
	id: number;
	email: string;
	senha: string;
	urole: string;
	nome: string;
	sexo: string;
	rg: string;
	cpf: string;
	profissao: string;
	estado_civil: string;
	nascimento: string;
	telefone: string | null;
	celular: string;
	oab: string | null;
	obs: string | null;
	data_entrada: string;
	data_saida: string | null;
	criado: string;
	modificado: string | null;
	criadopor: number;
	matricula: string | null;
	modificadopor: number | null;
	bolsista: boolean;
	tipo_bolsa: string | null;
	horario_atendimento: string | null;
	suplente: string | null;
	ferias: string | null;
	status: boolean;
	cert_atuacao_DAJ: string;
	inicio_bolsa: string | null;
	fim_bolsa: string | null;
	endereco_id: number | null;
	chave_recuperacao: boolean | null;

	endereco: Endereco;
	/** Unidades a que o usuário está vinculado; a ativa vem do seletor do cabeçalho. */
	unidades: Unidade[];
};

export type UserOption = Pick<User, 'id' | 'nome' | 'urole'>;

/** Usuário embutido em caso, evento, processo etc.: sem dados pessoais (#477). */
export type UsuarioResumo = Pick<User, 'id' | 'nome' | 'urole' | 'email'>;

/** NPJ (tenant) da conta. Vem do token; o usuário só o vê, não o escolhe. */
export type TenantIdentificacao = {
	nome: string;
	sigla: string;
	/** Instituição do tenant (rótulo "Vínculo com …"); null quando não cadastrada. */
	instituicao: string | null;
	/** DJEN ligado para o NPJ: mostra o menu "DJEN" (docs/plano-djen.md, §3.2). */
	djen_ativo: boolean;
};

/** Resposta de `GET /api/user/me`: o usuário e o NPJ em que ele está. */
export type Me = User & {
	tenant: TenantIdentificacao | null;
};

/** Contato de um responsável do caso (GET /caso/:id/responsaveis/:usuarioId, #324). */
export interface ContatoResponsavel {
	id: number;
	nome: string;
	urole: string;
	email: string;
	telefone: string | null;
	celular: string | null;
	oab: string | null;
	/** Posições que a pessoa ocupa no caso (Orientador, Estagiário...). */
	posicoes: string[];
}
