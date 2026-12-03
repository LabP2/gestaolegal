import { api } from '#lib/api-client.ts';
import type { ResumoEscala } from '#lib/types/index.ts';
import { exigirUnidade } from '#lib/stores/unidade.ts';

export const load = async ({ fetch, url }) => {
	exigirUnidade(url);
	return { escalas: await api.get<ResumoEscala[]>('plantao/escalas', {}, fetch) };
};
