import { superValidate } from 'sveltekit-superforms';
import { zod4 } from 'sveltekit-superforms/adapters';
import { processoCreateFormSchema } from '#lib/forms/schemas/processo-schema.ts';
import type { PageLoad } from './$types';
import { api } from '#lib/api-client.ts';
import { error } from '@sveltejs/kit';
import { toISODateInput } from '#lib/utils/date.ts';
import { ApiException } from '#lib/types/index.ts';
import type { Processo, ProcessoDetalhe } from '#lib/types/index.ts';
import { exigirUnidade } from '#lib/stores/unidade.ts';

export const load: PageLoad = async ({ params, fetch, url }) => {
	exigirUnidade(url);
	try {
		const [processo, detalhe] = await Promise.all([
			api.get<Processo>(`caso/${params.id}/processos/${params.processoId}`, {}, fetch),
			// As etiquetas vêm da rota geral do processo.
			api.get<ProcessoDetalhe>(`processos/${params.processoId}`, {}, fetch)
		]);

		// Não achatar os relacionamentos: obs/status do criador não são os do processo.
		const form = await superValidate(
			{
				...processo,
				data_distribuicao: toISODateInput(processo.data_distribuicao) ?? null,
				data_transito_em_julgado: toISODateInput(processo.data_transito_em_julgado) ?? null
			},
			zod4(processoCreateFormSchema),
			{ id: `processo-editar-${params.processoId}` }
		);

		return { form, processo, etiquetas: detalhe.etiquetas };
	} catch (err) {
		if (err instanceof ApiException) {
			error(err.statusCode || 500, err.message);
		}
		throw err;
	}
};
