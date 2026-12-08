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

function chaveDaTela(nome: string): string | null {
	const me = page.data?.me as Me | undefined;
	return browser && me?.id && me.tenant?.sigla
		? chaveRascunho({ tenant: me.tenant.sigla, usuario: me.id }, page.url.pathname, nome)
		: null;
}

/** Há rascunho válido do formulário `nome` nesta tela? (para reabrir o diálogo dele) */
export function existeRascunho(nome: string): boolean {
	const chave = chaveDaTela(nome);
	return !!chave && !!lerRascunho(chave);
}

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
	const chave = chaveDaTela(opcoes.nome);
	const estado = $state({ restauradoEm: null as number | null });
	const atual = () => JSON.stringify(semSenhasNemArquivos(opcoes.ler()) ?? {});
	// Estado de referência; `undefined` até montar.
	let inicial: string | undefined = undefined;
	// Depois de salvar, o superForm e os diálogos ainda mexem nos dados (várias vezes):
	// nesse intervalo tudo vira referência, para não regravar o que já foi salvo.
	// shortcut: janela fixa de 1,5 s, trocar por um sinal de "envio concluído" se aparecer caso mais lento.
	let absorverAte = 0;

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
			if (Date.now() < absorverAte) {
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
			inicial = untrack(atual);
			absorverAte = Date.now() + 1500;
			estado.restauradoEm = null;
		}
	};
}
