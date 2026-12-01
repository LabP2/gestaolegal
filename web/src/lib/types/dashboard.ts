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
