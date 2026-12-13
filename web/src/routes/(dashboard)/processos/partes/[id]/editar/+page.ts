import { error } from '@sveltejs/kit';
import type { PageLoad } from './$types';
import { api } from '#lib/api-client.ts';
import { ApiException, type Parte } from '#lib/types/index.ts';
import { exigirUnidade } from '#lib/stores/unidade.ts';

export const load: PageLoad = async ({ params, fetch, url }) => {
	exigirUnidade(url);
	try {
		return { parte: await api.get<Parte>(`partes/${params.id}`, {}, fetch) };
	} catch (err) {
		if (err instanceof ApiException) {
			error(err.statusCode || 404, err.message);
		}
		throw err;
	}
};
