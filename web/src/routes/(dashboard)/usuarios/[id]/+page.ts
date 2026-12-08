import { error } from '@sveltejs/kit';
import type { ContatoResponsavel, User } from '#lib/types/index.ts';
import type { PageLoad } from './$types';
import { api } from '#lib/api-client.ts';
import { ApiException } from '#lib/types/index.ts';
import { sufixoAba } from '#lib/constants/caso-abas.ts';

export const load: PageLoad = async ({ params, parent, fetch, url }) => {
	const { me } = await parent();
	const isAdmin = me.urole === 'admin';
	const isCurrentUser = params.id === 'eu' || (me.id != null && params.id === String(me.id));
	const casoParam = url.searchParams.get('caso');
	const casoId = casoParam && /^\d+$/.test(casoParam) ? casoParam : null;
	// Aberto pelo caso, o perfil volta à aba de onde veio.
	const voltarCaso = casoId
		? `/casos/${casoId}${sufixoAba(url.searchParams.get('aba'))}`
		: undefined;

	try {
		if (!isAdmin && !isCurrentUser) {
			// #324: sem perfil completo, quem vê o caso vê o contato de quem está nele.
			if (casoId && /^\d+$/.test(params.id)) {
				const contato = await api.get<ContatoResponsavel>(
					`caso/${casoId}/responsaveis/${params.id}`,
					{},
					fetch
				);
				return {
					user: me,
					canView: false,
					contato,
					voltarCaso
				};
			}
			return { user: me, canView: false };
		}

		if (isCurrentUser) {
			return { user: me, canView: true, voltarCaso };
		}

		const user = await api.get<User>(`user/${params.id}`, {}, fetch);
		return { user, canView: true, voltarCaso };
	} catch (err) {
		if (err instanceof ApiException) {
			error(err.statusCode || 500, err.message);
		}
		throw err;
	}
};
