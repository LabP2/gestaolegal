import { superValidate } from 'sveltekit-superforms';
import { orientacaoJuridicaCreateFormSchema } from '#lib/forms/schemas/orientacao-juridica-schema.ts';
import { zod4 } from 'sveltekit-superforms/adapters';
import { exigirUnidade } from '#lib/stores/unidade.ts';

export const load = async ({ url }) => {
	exigirUnidade(url);
	const form = await superValidate(zod4(orientacaoJuridicaCreateFormSchema));
	return { form };
};
