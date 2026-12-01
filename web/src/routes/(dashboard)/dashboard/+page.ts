import { api } from '#lib/api-client.ts';
import { unidadeAtivaId } from '#lib/stores/unidade.ts';
import { DASHBOARD_PAPEIS, type Dashboard } from '#lib/types/index.ts';
import { error } from '@sveltejs/kit';
import type { PageLoad } from './$types';

export const load: PageLoad = async ({ fetch, parent, url }) => {
	const { me } = await parent();
	if (!DASHBOARD_PAPEIS.includes(me.urole)) error(403, 'Acesso não permitido');

	// en-CA formata como AAAA-MM-DD.
	const hoje = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Sao_Paulo' }).format();
	const filtros = {
		data_inicio: url.searchParams.get('data_inicio') || `${hoje.slice(0, 4)}-01-01`,
		data_final: url.searchParams.get('data_final') || hoje,
		areas: url.searchParams.get('areas') ?? '',
		orientador: url.searchParams.get('orientador') ?? '',
		estagiario: url.searchParams.get('estagiario') ?? ''
	};
	// Lida antes da consulta: é a unidade a que os números pertencem.
	const unidadeId = unidadeAtivaId();
	const dashboard = await api.get<Dashboard>(
		`relatorio/dashboard?${new URLSearchParams(filtros)}`,
		{},
		fetch
	);
	return { dashboard, filtros, unidadeId };
};
