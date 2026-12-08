import { browser } from '$app/env';
import { page } from '$app/state';
import { onMount, tick, untrack } from 'svelte';
import type { Me } from '#lib/types/index.ts';
import {
	apagarRascunho,
	chaveRascunho,
	lerRascunho,
	limparRascunhosExpirados,
	salvarRascunho,
	semSenhasNemArquivos
} from '#lib/utils/rascunho.ts';

export type Rascunho = {
	/** Quando o rascunho restaurado foi gravado (ms); `null` sem rascunho restaurado. */
	readonly restauradoEm: number | null;
	/** Volta o formulário ao estado original e apaga o rascunho. */
	descartar(): void;
	/** Apaga o rascunho mantendo o formulário (depois de salvar ou ao cancelar). */
	apagar(): void;
};

/**
 * Autosave de um formulário (issue #326). Chamar na inicialização do componente:
 * - `nome` identifica o formulário na tela (inclua o id do registro em diálogos);
 * - `ler` devolve o estado editável (reativo: `$formData`, `$state`...);
 * - `restaurar` aplica um rascunho parcial sobre o estado atual.
 * Só grava o que difere do estado inicial; sem usuário/NPJ na página, não faz nada.
 */
export function usarRascunho<T extends Record<string, unknown>>(opcoes: {
	nome: string;
	ler: () => T;
	restaurar: (dados: Partial<T>) => void;
}): Rascunho {
	const me = page.data?.me as Me | undefined;
	const chave =
		browser && me?.id && me.tenant?.sigla
			? chaveRascunho({ tenant: me.tenant.sigla, usuario: me.id }, page.url.pathname, opcoes.nome)
			: null;
	const estado = $state({ restauradoEm: null as number | null });
	const atual = () => JSON.stringify(semSenhasNemArquivos(opcoes.ler()) ?? {});
	// Estado de referência; `null` = o próximo estado observado vira a referência.
	let inicial: string | null | undefined = undefined;

	if (chave) {
		limparRascunhosExpirados();

		onMount(async () => {
			// Deixa os ajustes de carga do próprio formulário acontecerem antes da referência.
			await tick();
			inicial = untrack(atual);
			const guardado = lerRascunho<Partial<T>>(chave);
			if (guardado) {
				opcoes.restaurar(guardado.dados);
				estado.restauradoEm = guardado.salvoEm;
			}
		});

		$effect(() => {
			const agora = atual();
			if (inicial === undefined) return;
			if (inicial === null) {
				// Depois de apagar: absorve o ajuste que o formulário fizer ao concluir o envio.
				inicial = agora;
				return;
			}
			if (agora === inicial) apagarRascunho(chave);
			else salvarRascunho(chave, JSON.parse(agora));
		});
	}

	return {
		get restauradoEm() {
			return estado.restauradoEm;
		},
		descartar() {
			if (!chave) return;
			if (inicial) opcoes.restaurar(JSON.parse(inicial));
			apagarRascunho(chave);
			estado.restauradoEm = null;
		},
		apagar() {
			if (!chave) return;
			apagarRascunho(chave);
			inicial = null;
			estado.restauradoEm = null;
		}
	};
}
