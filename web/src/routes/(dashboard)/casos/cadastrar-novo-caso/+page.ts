import { superValidate } from 'sveltekit-superforms';
import { zod4 } from 'sveltekit-superforms/adapters';
import { casoCreateFormSchema } from '#lib/forms/schemas/caso-schema.ts';
import type { PageLoad } from './$types';
import { api } from '#lib/api-client.ts';
import { error } from '@sveltejs/kit';
import { ApiException } from '#lib/types/index.ts';
import type { UserOption } from '#lib/types/index.ts';
import { exigirUnidade } from '#lib/stores/unidade.ts';

export const load: PageLoad = async ({ fetch, url }) => {
	exigirUnidade(url);
	try {
		const form = await superValidate(zod4(casoCreateFormSchema));
		const usersData = await api.get<{ items: UserOption[] }>('user/opcoes', {}, fetch);
		const usuarios = usersData.items ?? [];

		return { form, usuarios, assistidos: [] };
	} catch (err) {
		if (err instanceof ApiException) {
			error(err.statusCode || 500, err.message);
		}
		throw err;
	}
};
