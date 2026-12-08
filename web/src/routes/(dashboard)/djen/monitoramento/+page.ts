import { api } from '#lib/api-client.ts';
import { error } from '@sveltejs/kit';
import type { PageLoad } from './$types';
import type { PaginaMonitoramentos, LogsMonitoramento } from '#lib/types/djen.ts';
import { exigirUnidade } from '#lib/stores/unidade.ts';
export const load: PageLoad = async ({ fetch, parent, url }) => {
	exigirUnidade(url);
	const { me } = await parent();
	if (!['admin', 'prof', 'orient'].includes(me.urole)) error(403, 'Acesso não permitido');
	const aba = url.searchParams.get('aba') || 'oab';
	const params = new URLSearchParams({ page: url.searchParams.get('page') || '1' });
	if (aba !== 'logs') params.set('tipo', aba);
	const [monitoramentos, logs] = await Promise.all([
		api.get<PaginaMonitoramentos>(`djen/monitoramentos?${params}`, {}, fetch),
		api.get<LogsMonitoramento>('djen/monitoramentos/logs', {}, fetch)
	]);
	return { monitoramentos, logs };
};
