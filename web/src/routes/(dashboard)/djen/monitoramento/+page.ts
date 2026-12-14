import { api } from '#lib/api-client.ts';
import { error } from '@sveltejs/kit';
import type { PageLoad } from './$types';
import type { PaginaMonitoramentos, LogsMonitoramento, Monitoramento } from '#lib/types/djen.ts';
import { exigirUnidade } from '#lib/stores/unidade.ts';

export type AbaMonitoramento = 'buscar' | 'monitorados' | 'logs';
const TIPOS: Monitoramento['tipo'][] = ['parte', 'oab', 'processo'];

export const load: PageLoad = async ({ fetch, parent, url }) => {
	exigirUnidade(url);
	const { me } = await parent();
	if (!['admin', 'prof', 'orient'].includes(me.urole)) error(403, 'Acesso não permitido');
	const pedida = url.searchParams.get('aba') || 'buscar';
	// Links antigos (?aba=oab|parte|processo) abrem a lista daquele tipo.
	const antigo = TIPOS.find((t) => t === pedida);
	const aba: AbaMonitoramento = antigo
		? 'monitorados'
		: pedida === 'monitorados' || pedida === 'logs'
			? pedida
			: 'buscar';
	const tipo = antigo ?? TIPOS.find((t) => t === url.searchParams.get('tipo')) ?? 'parte';
	const params = new URLSearchParams({ page: url.searchParams.get('page') || '1', tipo });
	const [monitoramentos, logs] = await Promise.all([
		api.get<PaginaMonitoramentos>(`djen/monitoramentos?${params}`, {}, fetch),
		api.get<LogsMonitoramento>('djen/monitoramentos/logs', {}, fetch)
	]);
	return { monitoramentos, logs, aba, tipo };
};
