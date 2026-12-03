import { superValidate } from 'sveltekit-superforms';
import { zod4 } from 'sveltekit-superforms/adapters';
import { eventoUpdateFormSchema } from '#lib/forms/schemas/evento-schema.ts';
import type { PageLoad } from './$types';
import { api } from '#lib/api-client.ts';
import { error } from '@sveltejs/kit';
import { ApiException } from '#lib/types/index.ts';
import type { Evento } from '#lib/types/evento.ts';
import { toISODateInput } from '#lib/utils/date.ts';
import { exigirUnidade } from '#lib/stores/unidade.ts';

export const load: PageLoad = async ({ params, fetch, url }) => {
	exigirUnidade(url);
	try {
		const evento = await api.get<Evento>(`caso/${params.id}/eventos/${params.eventoId}`, {}, fetch);

		const form = await superValidate(
			{
				tipo: evento.tipo,
				descricao: evento.descricao ?? '',
				// API sends dates as GMT strings; the picker/schema need ISO YYYY-MM-DD.
				data_evento: toISODateInput(evento.data_evento),
				id_usuario_responsavel: evento.id_usuario_responsavel ?? null,
				status: evento.status,
				arquivos: []
			},
			zod4(eventoUpdateFormSchema),
			{ id: 'evento-edit-form' }
		);

		return {
			evento,
			form
		};
	} catch (err) {
		if (err instanceof ApiException) {
			error(err.statusCode || 500, err.message);
		}
		throw err;
	}
};
