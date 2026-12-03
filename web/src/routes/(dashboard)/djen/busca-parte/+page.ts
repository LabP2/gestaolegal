import type { PageLoad } from './$types';
import { exigirUnidade } from '#lib/stores/unidade.ts';

export const load: PageLoad = ({ url }) => {
	exigirUnidade(url);
};
