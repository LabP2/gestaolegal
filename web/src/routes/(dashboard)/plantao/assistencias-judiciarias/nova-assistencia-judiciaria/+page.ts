import { superValidate } from 'sveltekit-superforms';
import { assistenciaJudiciariaCreateFormSchema } from '#lib/forms/schemas/assistencia-judiciaria-schema.ts';
import { zod4 } from 'sveltekit-superforms/adapters';
import { exigirUnidade } from '#lib/stores/unidade.ts';

export const load = async ({ url }) => {
	exigirUnidade(url);
	const form = await superValidate(zod4(assistenciaJudiciariaCreateFormSchema));
	return { form };
};
