import { error } from '@sveltejs/kit';
import type { PageLoad } from './$types';
import { api } from '#lib/api-client.ts';
import { exigirUnidade } from '#lib/stores/unidade.ts';
import { ApiException } from '#lib/types/index.ts';
import type { SituacaoSugestao } from '#lib/types/djen.ts';

export const load: PageLoad = async ({ url, fetch, parent }) => {
	const { me } = await parent();
	if (!['admin', 'prof', 'orient'].includes(me.urole)) error(403, 'Acesso não permitido');
	// Um modelo por unidade: "Todas as unidades" pede a escolha de uma.
	exigirUnidade(url);
	try {
		return { situacao: await api.get<SituacaoSugestao>('djen/sugestao', {}, fetch) };
	} catch (err) {
		if (err instanceof ApiException) error(err.statusCode || 500, err.message);
		throw err;
	}
};
