import { api } from '#lib/api-client.ts';
import { ApiException, type EstadoPresenca } from '#lib/types/index.ts';
import { error } from '@sveltejs/kit';
import { exigirUnidade } from '#lib/stores/unidade.ts';

export const load = async ({ fetch, url }) => {
	exigirUnidade(url);
	try {
		const estado = await api.get<EstadoPresenca>('presenca/registro', {}, fetch);
		return { estado };
	} catch (err) {
		if (err instanceof ApiException) {
			error(err.statusCode || 500, err.message);
		}
		throw err;
	}
};
