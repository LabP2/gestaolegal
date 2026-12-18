import { superValidate, type Infer } from 'sveltekit-superforms';
import { zod4 } from 'sveltekit-superforms/adapters';
import { orientacaoJuridicaUpdateFormSchema } from '#lib/forms/schemas/orientacao-juridica-schema.ts';
import type { PageLoad } from './$types';
import { api } from '#lib/api-client.ts';
import { error } from '@sveltejs/kit';
import { ApiException } from '#lib/types/index.ts';
import type { ListAssistenciaJudiciaria, OrientacaoJuridica } from '#lib/types/index.ts';
import { exigirUnidade } from '#lib/stores/unidade.ts';

export const load: PageLoad = async ({ params, fetch, url }) => {
	exigirUnidade(url);
	try {
		const orientacao = await api.get<OrientacaoJuridica>(
			`orientacao_juridica/${params.id}`,
			{},
			fetch
		);

		// Dados da API ainda não validados: o schema abaixo verifica enums e campos legados.
		const formData: Record<string, unknown> = {
			area_direito: orientacao.area_direito,
			sub_area: orientacao.sub_area,
			descricao: orientacao.descricao,
			atendidos_ids: orientacao.atendidos?.map((a: { id: number }) => a.id) ?? []
		};

		const form = await superValidate<
			Infer<typeof orientacaoJuridicaUpdateFormSchema>,
			unknown,
			typeof formData
		>(formData, zod4(orientacaoJuridicaUpdateFormSchema));

		// Só para leitura na edição, como no detalhe (encaminhar fica no detalhe).
		const assistencias = await api
			.get<ListAssistenciaJudiciaria[]>(
				`assistencia_judiciaria?orientacao_id=${params.id}`,
				{},
				fetch
			)
			.catch(() => [] as ListAssistenciaJudiciaria[]);

		return { form, orientacao, assistencias };
	} catch (err) {
		if (err instanceof ApiException) {
			error(err.statusCode || 404, err.message);
		}
		throw err;
	}
};
