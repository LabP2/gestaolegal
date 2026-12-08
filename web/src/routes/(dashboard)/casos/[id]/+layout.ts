import { eventoCreateFormSchema } from '#lib/forms/schemas/evento-schema.ts';
import { processoCreateFormSchema } from '#lib/forms/schemas/processo-schema.ts';
import type { Caso } from '#lib/types/caso.ts';
import type { ListEvento } from '#lib/types/evento.ts';
import type { Paginated } from '#lib/types/paginated.ts';
import type { Historico, Lembrete } from '#lib/types/index.ts';
import { error } from '@sveltejs/kit';
import { superValidate } from 'sveltekit-superforms';
import { zod4 } from 'sveltekit-superforms/adapters';
import { api } from '#lib/api-client.ts';
import { ApiException } from '#lib/types/index.ts';

// Filtros e páginas do detalhe têm nomes próprios na URL; a API recebe só o que aceita.
const ORIGENS = ['manual', 'djen'];

function pagina(valor: string | null): string | null {
	return valor && /^\d+$/.test(valor) && Number(valor) > 1 ? valor : null;
}

export const load = async ({ params, fetch, url }) => {
	const q = url.searchParams;
	const tipo = q.get('evento_tipo');
	const origem = q.get('evento_origem');
	const filtroEventos = new URLSearchParams();
	if (tipo) filtroEventos.set('tipo', tipo);
	if (origem && ORIGENS.includes(origem)) filtroEventos.set('origem', origem);
	const filtrado = filtroEventos.size > 0;
	const paginaEventos = pagina(q.get('eventos_page'));
	if (paginaEventos) filtroEventos.set('page', paginaEventos);
	const paginaHistorico = pagina(q.get('historico_page'));
	const consultaEventos = filtroEventos.size ? `?${filtroEventos}` : '';

	try {
		const [caso, eventos, lembretes, historico, todosEventos] = await Promise.all([
			api.get<Caso>(`caso/${params.id}`, {}, fetch),
			api.get<Paginated<ListEvento>>(`caso/${params.id}/eventos${consultaEventos}`, {}, fetch),
			api.get<Lembrete[]>(`caso/${params.id}/lembretes`, {}, fetch),
			api.get<Paginated<Historico>>(
				`caso/${params.id}/historico${paginaHistorico ? `?page=${paginaHistorico}` : ''}`,
				{},
				fetch
			),
			// Contador da aba: total sem filtro, mesmo com a lista filtrada.
			filtrado
				? api.get<Paginated<ListEvento>>(`caso/${params.id}/eventos?per_page=1`, {}, fetch)
				: null
		]);

		const eventoFormData = await superValidate(zod4(eventoCreateFormSchema));
		const processoFormData = await superValidate(zod4(processoCreateFormSchema));

		return {
			caso,
			eventos,
			totalEventos: (todosEventos ?? eventos).total,
			lembretes,
			historico,
			eventoFormData,
			processoFormData
		};
	} catch (err) {
		if (err instanceof ApiException) {
			error(err.statusCode || 404, err.message);
		}
		throw err;
	}
};
