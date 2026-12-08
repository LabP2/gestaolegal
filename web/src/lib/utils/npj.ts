import { page } from '$app/state';

/**
 * Sigla do NPJ da conta, para textos que antes diziam "DAJ" fixo.
 *
 * Lê o `me` carregado pelo layout do dashboard; fora dele (ou antes do
 * carregamento) cai no genérico "NPJ". A sigla não tem gênero: use-a sem
 * artigo ("atendida por {sigla}", nunca "pelo {sigla}").
 */
export function siglaNpj(): string {
	return page.data?.me?.tenant?.sigla ?? 'NPJ';
}

/** Rótulo da opção `integ` de "Como conheceu", com a instituição do tenant. */
export function vinculoInstituicao(): string {
	const instituicao = page.data?.me?.tenant?.instituicao;
	return `Vínculo com ${instituicao || 'a instituição'}: integrante ou ex-integrante`;
}
