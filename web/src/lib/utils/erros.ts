import { toast } from 'svelte-sonner';
import { ApiException } from '#lib/types/index.ts';

/**
 * Mensagem para exibir ao usuário a partir de um erro de chamada à API.
 * Erros de permissão (403) e demais erros tratados pelo backend já chegam em
 * português; para qualquer outra falha usa-se o texto padrão informado.
 */
export function mensagemDeErro(err: unknown, padrao: string): string {
	if (err instanceof ApiException && err.message) return err.message;
	return padrao;
}

/**
 * Toast de erro de gravação. Quando a API aponta um cadastro já existente
 * (CPF duplicado), oferece abri-lo em outra aba, sem perder o formulário.
 */
export function avisarErro(
	err: unknown,
	padrao: string,
	linkExistente?: (id: number) => string
): void {
	const id = err instanceof ApiException ? err.details?.existente_id : undefined;
	toast.error(
		mensagemDeErro(err, padrao),
		id && linkExistente
			? { action: { label: 'Abrir cadastro', onClick: () => window.open(linkExistente(id)) } }
			: undefined
	);
}
