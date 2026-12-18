import { error } from '@sveltejs/kit';
import type { PageLoad } from './$types';
import { api } from '#lib/api-client.ts';
import { ApiException, type TipoDocumento } from '#lib/types/index.ts';

export const load: PageLoad = async ({ fetch }) => {
	try {
		const { documentos } = await api.get<{ documentos: TipoDocumento[] }>('documentos', {}, fetch);
		return { documentos };
	} catch (err) {
		if (err instanceof ApiException) error(err.statusCode || 500, err.message);
		throw err;
	}
};
