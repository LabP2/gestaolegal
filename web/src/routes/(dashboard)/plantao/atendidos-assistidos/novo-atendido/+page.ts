import { atendidoCreateFormSchema } from '#lib/forms/schemas/atendido-schema.ts';
import { superValidate } from 'sveltekit-superforms';
import { zod4 } from 'sveltekit-superforms/adapters';
import { exigirUnidade } from '#lib/stores/unidade.ts';

export const load = async ({ url }) => {
	exigirUnidade(url);
	const form = await superValidate(zod4(atendidoCreateFormSchema));
	// Sem resposta pré-selecionada (o padrão de um enum seria a primeira opção).
	Object.assign(form.data, { pj_constituida: '', procurou_outro_local: '' });
	return { form };
};
