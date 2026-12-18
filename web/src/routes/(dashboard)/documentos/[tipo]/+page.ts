import { error } from '@sveltejs/kit';
import type { PageLoad } from './$types';
import { api } from '#lib/api-client.ts';
import { ApiException, apiDoDono, lerDono, type FormularioDocumento } from '#lib/types/index.ts';

export const load: PageLoad = async ({ params, url, fetch }) => {
	const dono = lerDono(url.searchParams.get('dono'));
	if (!dono) error(404, 'Escolha o registro de origem do documento.');
	const query = new URLSearchParams({ tipo: params.tipo });
	for (const chave of ['atendido', 'processo']) {
		const valor = url.searchParams.get(chave);
		if (valor !== null) query.set(chave, valor);
	}
	try {
		const formulario = await api.get<FormularioDocumento>(
			`${apiDoDono(dono.tipo, dono.id)}/documentos/campos?${query}`,
			{},
			fetch
		);
		return { formulario };
	} catch (err) {
		if (err instanceof ApiException) error(err.statusCode || 500, err.message);
		throw err;
	}
};
