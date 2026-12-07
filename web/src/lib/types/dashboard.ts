export const DASHBOARD_PAPEIS = ['admin', 'prof', 'orient'];

export type CargaEstagiario = {
	id_usuario: number;
	nome: string;
	ativos: number;
	aguardando: number;
	total: number;
	/** Usuário ativo e vinculado à unidade. */
	disponivel: boolean;
};

export type QuantidadePorArea = { area_direito: string; quantidade: number };

type Opcao = { id: number; nome: string };

export type Dashboard = {
	totais: { casos: number; orientacoes: number; usuarios_ativos: number };
	carga: CargaEstagiario[];
	/** Nulo quando há filtro de pessoa. */
	sem_estagiario: number | null;
	casos_por_area: QuantidadePorArea[];
	orientacoes_por_area: QuantidadePorArea[];
	opcoes: { orientadores: Opcao[]; estagiarios: Opcao[] };
};

/** Perfil socioeconômico dos atendidos (sexo, raça, renda): `PERFIL_ROLES` na API. */
export const PERFIL_PAPEIS = ['admin', 'prof', 'orient'];

/** `quantidade` nula com `suprimido`: contagem de 1 a 4 escondida na API. */
type Contagem = { quantidade: number | null; suprimido: boolean };

/** `GET /relatorio/indicadores/serie`: períodos sem registro vêm com zero. */
export type Serie = {
	itens: ({ periodo: string } & Contagem)[];
	/** Sempre exato, sem supressão (decisão 5 do plano). */
	total: number;
};

/** `GET /relatorio/indicadores/distribuicao`. `rotulo` vem em unidade e autor. */
export type Distribuicao = {
	itens: ({ chave: string; rotulo?: string } & Contagem)[];
	total: number;
};

export type PapelCarga = 'estagiario' | 'orientador' | 'colaborador';

/** `GET /relatorio/indicadores/carga`. */
export type Carga = {
	itens: CargaEstagiario[];
	/** Casos em andamento sem ninguém no papel; nulo com filtro de pessoa. */
	sem_usuario: number | null;
};
