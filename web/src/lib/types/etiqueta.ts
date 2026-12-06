/** Etiqueta de processo: catálogo do NPJ (`GET /api/etiquetas`). */
export interface Etiqueta {
	id: number;
	nome: string;
	cor: CorEtiqueta | null;
}

export interface EtiquetaComUso extends Etiqueta {
	total_processos: number;
}

/** Mesma lista de `CORES_ETIQUETA` em gestaolegal/services/etiqueta_service.py. */
export const CORES_ETIQUETA = [
	'cinza',
	'vermelho',
	'laranja',
	'amarelo',
	'verde',
	'azul',
	'roxo',
	'rosa'
] as const;
export type CorEtiqueta = (typeof CORES_ETIQUETA)[number];

export const COR_ETIQUETA_CLASSE: Record<CorEtiqueta, string> = {
	cinza: 'bg-slate-100 text-slate-800 border-slate-300 dark:bg-slate-800 dark:text-slate-100',
	vermelho: 'bg-red-100 text-red-800 border-red-300 dark:bg-red-900 dark:text-red-100',
	laranja:
		'bg-orange-100 text-orange-800 border-orange-300 dark:bg-orange-900 dark:text-orange-100',
	amarelo:
		'bg-yellow-100 text-yellow-900 border-yellow-300 dark:bg-yellow-900 dark:text-yellow-100',
	verde: 'bg-green-100 text-green-800 border-green-300 dark:bg-green-900 dark:text-green-100',
	azul: 'bg-blue-100 text-blue-800 border-blue-300 dark:bg-blue-900 dark:text-blue-100',
	roxo: 'bg-purple-100 text-purple-800 border-purple-300 dark:bg-purple-900 dark:text-purple-100',
	rosa: 'bg-pink-100 text-pink-800 border-pink-300 dark:bg-pink-900 dark:text-pink-100'
};

/** Criam, renomeiam, apagam e unem etiquetas. Os demais só aplicam as existentes. */
export const ETIQUETA_PAPEIS_GEREM = ['admin', 'prof', 'orient'];

/** Mesma chave do backend (`normalizar_chave`): sem acento, sem caixa, espaços colapsados. */
export function chaveEtiqueta(texto: string): string {
	return texto
		.normalize('NFKD')
		.replace(/[̀-ͯ]/g, '')
		.toLocaleLowerCase()
		.split(/\s+/)
		.filter(Boolean)
		.join(' ');
}
