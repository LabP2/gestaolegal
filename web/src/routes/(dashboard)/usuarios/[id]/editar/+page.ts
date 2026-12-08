import { userUpdateFormSchema } from '#lib/forms/schemas/user-schema.ts';
import { superValidate } from 'sveltekit-superforms';
import { zod4 } from 'sveltekit-superforms/adapters';
import type { PageLoad } from './$types';
import { api } from '#lib/api-client.ts';
import type { User } from '#lib/types/user.ts';
import { flattenObject } from '#lib/utils/object.ts';
import { toISODateInput } from '#lib/utils/date.ts';
import { error } from '@sveltejs/kit';
import { ApiException } from '#lib/types/index.ts';

// The API serializes dates as GMT strings; the form's date pickers need ISO
// "YYYY-MM-DD" or the update request fails backend validation.
function normalizeUserDates(source: Record<string, unknown>): Record<string, unknown> {
	const dateFields = ['nascimento', 'data_entrada', 'data_saida', 'inicio_bolsa', 'fim_bolsa'];
	// Cadastro antigo: sem "É bolsista?" abre em "Não", e RG vazio vem `null`,
	// que o schema recusaria num campo que nem é obrigatório.
	const result: Record<string, unknown> = {
		...source,
		bolsista: source.bolsista ?? false,
		rg: source.rg ?? ''
	};
	for (const field of dateFields) {
		if (field in result) {
			result[field] = toISODateInput(result[field] as string | null | undefined);
		}
	}
	return result;
}

// O campo `unidade_ids` do formulário é string[] (o MultipleSelect exige);
// a API devolve o vínculo como a lista de objetos `unidades`.
function unidadeIdsDoUsuario(user: User): string[] {
	return (user.unidades ?? []).map((unidade) => String(unidade.id));
}

export const load: PageLoad = async ({ params, fetch, parent }) => {
	if (params.id === 'eu') {
		const { me } = await parent();
		return {
			form: await superValidate(
				{
					// O endereço vem aninhado; flattenObject não serve: achataria `tenant.nome` sobre `nome`.
					...normalizeUserDates({ ...me.endereco, ...me } as unknown as Record<string, unknown>),
					unidade_ids: unidadeIdsDoUsuario(me)
				},
				zod4(userUpdateFormSchema)
			),
			user: me
		};
	}

	try {
		const user = await api.get<User>(`user/${params.id}`, {}, fetch);
		const form = await superValidate(
			{ ...normalizeUserDates(flattenObject(user)), unidade_ids: unidadeIdsDoUsuario(user) },
			zod4(userUpdateFormSchema)
		);

		return { form, user };
	} catch (err) {
		if (err instanceof ApiException) {
			error(err.statusCode || 404, err.message);
		}
		throw err;
	}
};
