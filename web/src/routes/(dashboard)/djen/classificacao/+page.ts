import { redirect } from '@sveltejs/kit';
// "Acervo para treino" foi substituído pela sugestão de relevância.
export const load = () => {
	redirect(307, '/djen/sugestao?substituida=1');
};
