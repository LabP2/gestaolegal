import { api } from '#lib/api-client.ts';
import { ApiException, type Pendencias } from '#lib/types/index.ts';
import { error } from '@sveltejs/kit';
import { exigirUnidade } from '#lib/stores/unidade.ts';

const PAPEIS_PERMITIDOS = ['admin', 'colab_proj', 'prof'];

export const load = async ({ fetch, parent, url }) => {
	exigirUnidade(url);
	const { me } = await parent();
	if (!PAPEIS_PERMITIDOS.includes(me.urole)) {
		error(403, 'Você não tem permissão para acessar esta página. Contate o administrador.');
	}

	try {
		const dia = url.searchParams.get('data');
		const pendencias = await api.get<Pendencias>(
			`presenca/confirmacao${dia ? `?data=${encodeURIComponent(dia)}` : ''}`,
			{},
			fetch
		);
		return { pendencias };
	} catch (err) {
		if (err instanceof ApiException) {
			error(err.statusCode || 500, err.message);
		}
		throw err;
	}
};
