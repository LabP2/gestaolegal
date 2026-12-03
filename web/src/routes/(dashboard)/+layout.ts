import { error, isRedirect, redirect } from '@sveltejs/kit';
import type { Me } from '#lib/types/index.ts';
import type { LayoutLoad } from './$types';
import { api } from '#lib/api-client.ts';
import { ApiException } from '#lib/types/index.ts';
import { sincronizarUnidades, unidadeAtivaId } from '#lib/stores/unidade.ts';

export const load: LayoutLoad = async ({ url, fetch }) => {
	try {
		const me = await api.get<Me>('user/me', {}, fetch);
		// A unidade guardada só vale enquanto o vínculo existir: se o admin tirou
		// o usuário dela, cai para a primeira da lista.
		const guardada = unidadeAtivaId();
		if (sincronizarUnidades(me.unidades) !== guardada) {
			// Os loads das páginas rodam em paralelo com este e já saíram com a
			// seleção antiga (403 para "todas" de quem ficou com uma unidade só):
			// refaz a navegação, agora com a unidade certa.
			redirect(307, url.pathname + url.search);
		}
		return { me };
	} catch (err) {
		if (isRedirect(err)) throw err;
		if (err instanceof ApiException) {
			if (err.statusCode === 401) {
				const loginUrl = `/login?redirectTo=${encodeURIComponent(url.pathname + url.search)}`;
				redirect(302, loginUrl);
			}
			error(err.statusCode || 500, err.message);
		}
		error(500, 'Erro ao processar dados do usuário');
	}
};
