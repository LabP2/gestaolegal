import { error } from '@sveltejs/kit';
import type { PageLoad } from './$types';
import { api } from '#lib/api-client.ts';
import { ApiException, type EtiquetaComUso } from '#lib/types/index.ts';

export const load: PageLoad = async ({ fetch }) => {
	try {
		return { etiquetas: await api.get<EtiquetaComUso[]>('etiquetas', {}, fetch) };
	} catch (err) {
		if (err instanceof ApiException) {
			error(err.statusCode || 500, err.message);
		}
		throw err;
	}
};
