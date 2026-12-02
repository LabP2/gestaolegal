import { atendidoCreateFormSchema } from '#lib/forms/schemas/atendido-schema.ts';
import { superValidate } from 'sveltekit-superforms';
import { zod4 } from 'sveltekit-superforms/adapters';
import { exigirUnidade } from '#lib/stores/unidade.ts';

export const load = async ({ url }) => {
	exigirUnidade(url);
	const form = await superValidate(zod4(atendidoCreateFormSchema));
	return { form };
};
