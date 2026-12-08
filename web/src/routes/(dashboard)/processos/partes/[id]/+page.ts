import { error } from '@sveltejs/kit';
import type { PageLoad } from './$types';
import { api } from '#lib/api-client.ts';
import { ApiException, type Parte, type ProcessosDaParte } from '#lib/types/index.ts';

export const load: PageLoad = async ({ params, fetch }) => {
	try {
		const [parte, vinculos] = await Promise.all([
			api.get<Parte>(`partes/${params.id}`, {}, fetch),
			api.get<ProcessosDaParte>(`partes/${params.id}/processos`, {}, fetch)
		]);
		return { parte, vinculos };
	} catch (err) {
		if (err instanceof ApiException) {
			error(err.statusCode || 404, err.message);
		}
		throw err;
	}
};
