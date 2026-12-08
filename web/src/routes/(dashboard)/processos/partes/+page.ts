import { error } from '@sveltejs/kit';
import type { PageLoad } from './$types';
import { api } from '#lib/api-client.ts';
import { ApiException, type PaginaPartes } from '#lib/types/index.ts';

export const load: PageLoad = async ({ url, fetch }) => {
	try {
		const partes = await api.get<PaginaPartes>(
			`partes/lista?${url.searchParams.toString()}`,
			{},
			fetch
		);
		return { partes };
	} catch (err) {
		if (err instanceof ApiException) {
			error(err.statusCode || 500, err.message);
		}
		throw err;
	}
};
