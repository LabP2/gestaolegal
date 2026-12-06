import { redirect } from '@sveltejs/kit';
import type { PageLoad } from './$types';

// A tela do processo é uma só: /processos/<id> (partes, etiquetas, publicações).
export const load: PageLoad = ({ params }) => {
	redirect(308, `/processos/${params.processoId}`);
};
