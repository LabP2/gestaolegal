import { api } from '#lib/api-client.ts';
import { error } from '@sveltejs/kit';
import type { PageLoad } from './$types';
import type { PaginaMonitoramentos, LogsMonitoramento, Monitoramento } from '#lib/types/djen.ts';
import { get } from 'svelte/store';
import { exigirUnidade, TODAS, unidadeAtiva } from '#lib/stores/unidade.ts';

export type AbaMonitoramento = 'buscar' | 'monitorados' | 'logs';
const TIPOS: Monitoramento['tipo'][] = ['parte', 'oab', 'processo'];

export const load: PageLoad = async ({ fetch, parent, url }) => {
	const { me } = await parent();
	if (!['admin', 'prof', 'orient'].includes(me.urole)) error(403, 'Acesso não permitido');
	// Em "Todas as unidades" só a lista de monitorados e os logs fazem sentido.
	const todas = get(unidadeAtiva) === TODAS;
	const pedida = url.searchParams.get('aba') || (todas ? 'monitorados' : 'buscar');
	// Links antigos (?aba=oab|parte|processo) abrem a lista daquele tipo.
	const antigo = TIPOS.find((t) => t === pedida);
	const aba: AbaMonitoramento = antigo
		? 'monitorados'
		: pedida === 'monitorados' || pedida === 'logs'
			? pedida
			: 'buscar';
	if (aba === 'buscar') exigirUnidade(url);
	const tipo = antigo ?? TIPOS.find((t) => t === url.searchParams.get('tipo')) ?? 'parte';
	const params = new URLSearchParams({ page: url.searchParams.get('page') || '1', tipo });
	// Filtros da aba Monitorados; trocar de tipo os limpa (urlCom na página).
	for (const chave of ['q', 'ativo', 'sem_parte', 'automatico', 'per_page']) {
		const v = url.searchParams.get(chave);
		if (v) params.set(chave, v);
	}
	const [monitoramentos, logs] = await Promise.all([
		api.get<PaginaMonitoramentos>(`djen/monitoramentos?${params}`, {}, fetch),
		api.get<LogsMonitoramento>('djen/monitoramentos/logs', {}, fetch)
	]);
	return { monitoramentos, logs, aba, tipo };
};
