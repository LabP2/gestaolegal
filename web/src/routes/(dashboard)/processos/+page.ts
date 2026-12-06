import { error } from '@sveltejs/kit';
import type { PageLoad } from './$types';
import { api } from '#lib/api-client.ts';
import { ApiException, type EtiquetaComUso, type PaginaProcessos } from '#lib/types/index.ts';

export const load: PageLoad = async ({ url, fetch }) => {
	try {
		const [processos, etiquetas] = await Promise.all([
			api.get<PaginaProcessos>(`processos?${url.searchParams.toString()}`, {}, fetch),
			api.get<EtiquetaComUso[]>('etiquetas', {}, fetch)
		]);
		return { processos, etiquetas };
	} catch (err) {
		if (err instanceof ApiException) {
			error(err.statusCode || 500, err.message);
		}
		throw err;
	}
};
