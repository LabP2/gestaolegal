import { api } from '#lib/api-client.ts';
import { TODAS, unidadeAtivaId } from '#lib/stores/unidade.ts';
import {
	DASHBOARD_PAPEIS,
	PERFIL_PAPEIS,
	type Carga,
	type Dashboard,
	type Distribuicao,
	type PapelCarga,
	type Serie
} from '#lib/types/index.ts';
import { error } from '@sveltejs/kit';
import type { PageLoad } from './$types';

const ABAS = ['atendimento', 'carga', 'perfil', 'equipe'] as const;
type Aba = (typeof ABAS)[number];
const PAPEIS_CARGA: PapelCarga[] = ['estagiario', 'orientador', 'colaborador'];
/** Áreas que têm subárea no formulário. */
const AREAS_COM_SUBAREA = ['administrativo', 'civel'];

export const load: PageLoad = async ({ fetch, parent, url }) => {
	const { me } = await parent();
	if (!DASHBOARD_PAPEIS.includes(me.urole)) error(403, 'Acesso não permitido');
	const vePerfil = PERFIL_PAPEIS.includes(me.urole);
	const param = (chave: string) => url.searchParams.get(chave) ?? '';

	// en-CA formata como AAAA-MM-DD.
	const hoje = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Sao_Paulo' }).format();
	const areas = param('areas');
	const filtros = {
		data_inicio: param('data_inicio') || `${hoje.slice(0, 4)}-01-01`,
		data_final: param('data_final') || hoje,
		areas,
		sub_areas: AREAS_COM_SUBAREA.includes(areas) ? param('sub_areas') : '',
		orientador: param('orientador'),
		estagiario: param('estagiario'),
		// Filtros de perfil só para quem vê o perfil: a API responde 403 aos demais.
		sexo: vePerfil ? param('sexo') : '',
		raca: vePerfil ? param('raca') : '',
		faixa_renda: vePerfil ? param('faixa_renda') : ''
	};
	const abaPedida = param('aba') as Aba;
	const aba: Aba =
		ABAS.includes(abaPedida) && (abaPedida !== 'perfil' || vePerfil) ? abaPedida : 'atendimento';
	const papel: PapelCarga = PAPEIS_CARGA.includes(param('papel') as PapelCarga)
		? (param('papel') as PapelCarga)
		: 'estagiario';
	const metricaPerfil = param('metrica') === 'orientacoes' ? 'orientacoes' : 'casos';
	// Lida antes da consulta: é a unidade a que os números pertencem.
	const unidadeId = unidadeAtivaId();

	const preenchidos = Object.fromEntries(Object.entries(filtros).filter(([, v]) => v));
	// Orientação não tem orientador nem estagiário: a API recusa o filtro.
	const { orientador: _o, estagiario: _e, ...semPessoa } = preenchidos;
	const consulta = (metrica: string, extra: Record<string, string>) =>
		new URLSearchParams({
			...(metrica === 'orientacoes' ? semPessoa : preenchidos),
			metrica,
			...extra
		});
	const serie = (metrica: string) =>
		api.get<Serie>(
			`relatorio/indicadores/serie?${consulta(metrica, { granularidade: 'mes' })}`,
			{},
			fetch
		);
	const distribuicao = (metrica: string, dimensao: string) =>
		api.get<Distribuicao>(
			`relatorio/indicadores/distribuicao?${consulta(metrica, { dimensao })}`,
			{},
			fetch
		);
	const nada = Promise.resolve(null);

	const dashboardParams = new URLSearchParams({
		data_inicio: filtros.data_inicio,
		data_final: filtros.data_final,
		areas,
		orientador: filtros.orientador,
		estagiario: filtros.estagiario
	});
	const atendimento = aba === 'atendimento';
	const [
		dashboard,
		casos,
		orientacoes,
		atendidos,
		casosPorArea,
		casosPorSituacao,
		casosPorSubarea,
		casosPorUnidade,
		orientacoesPorArea,
		orientacoesPorAutor,
		carga,
		sexo,
		raca,
		renda,
		equipe
	] = await Promise.all([
		api.get<Dashboard>(`relatorio/dashboard?${dashboardParams}`, {}, fetch),
		atendimento ? serie('casos') : nada,
		atendimento ? serie('orientacoes') : nada,
		atendimento ? serie('atendidos') : nada,
		atendimento ? distribuicao('casos', 'area') : nada,
		atendimento ? distribuicao('casos', 'situacao') : nada,
		atendimento && AREAS_COM_SUBAREA.includes(areas) ? distribuicao('casos', 'sub_area') : nada,
		atendimento && unidadeId === TODAS ? distribuicao('casos', 'unidade') : nada,
		atendimento ? distribuicao('orientacoes', 'area') : nada,
		atendimento ? distribuicao('orientacoes', 'autor') : nada,
		aba === 'carga' && papel !== 'estagiario'
			? api.get<Carga>(
					`relatorio/indicadores/carga?${new URLSearchParams({
						papel,
						areas,
						orientador: filtros.orientador,
						estagiario: filtros.estagiario
					})}`,
					{},
					fetch
				)
			: nada,
		aba === 'perfil' ? distribuicao(metricaPerfil, 'sexo') : nada,
		aba === 'perfil' ? distribuicao(metricaPerfil, 'raca') : nada,
		aba === 'perfil' ? distribuicao(metricaPerfil, 'faixa_renda') : nada,
		aba === 'equipe' ? distribuicao('usuarios', 'urole') : nada
	]);
	return {
		dashboard,
		filtros,
		aba,
		papel,
		metricaPerfil,
		vePerfil,
		temSubarea: AREAS_COM_SUBAREA.includes(areas),
		hoje,
		unidadeId,
		indicadores: {
			casos,
			orientacoes,
			atendidos,
			casosPorArea,
			casosPorSituacao,
			casosPorSubarea,
			casosPorUnidade,
			orientacoesPorArea,
			orientacoesPorAutor,
			carga,
			sexo,
			raca,
			renda,
			equipe
		}
	};
};
