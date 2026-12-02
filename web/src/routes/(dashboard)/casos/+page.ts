import type { ListCaso, Paginated, UserOption } from '#lib/types/index.ts';
import { USER_ROLES } from '#lib/constants/user-roles.ts';
import { api } from '#lib/api-client.ts';
import { error } from '@sveltejs/kit';
import { ApiException } from '#lib/types/index.ts';

export const load = async ({ url, fetch }) => {
	const urlParams = new URLSearchParams(url.searchParams);
	if (!urlParams.has('per_page')) urlParams.set('per_page', '20');

	try {
		const [data, opcoes] = await Promise.all([
			api.get<Paginated<ListCaso>>(`caso?${urlParams.toString()}`, {}, fetch),
			api.get<{ items: UserOption[] }>('user/opcoes', {}, fetch)
		]);
		const estagiarios = opcoes.items.filter((u) => u.urole === USER_ROLES.ESTAG_DIREITO);
		return { data, estagiarios };
	} catch (err) {
		if (err instanceof ApiException) {
			error(err.statusCode || 500, err.message);
		}
		throw err;
	}
};
