import { derived, get, writable } from 'svelte/store';
import { redirect } from '@sveltejs/kit';
import { browser } from '$app/env';
import type { Unidade } from '#lib/types/index.ts';
import type { Column } from '#lib/components/data-table.svelte';

/** Chave do localStorage onde a unidade ativa sobrevive ao reload. */
const CHAVE = 'unidade_ativa';

/**
 * Valor do seletor (e do header `X-Unidade-Id`) para ver todas as unidades do
 * usuário de uma vez. Só leitura: a API recusa gravação nesse modo.
 */
export const TODAS = 'todas';

/** Uma unidade (id) ou todas elas. */
export type SelecaoUnidade = number | typeof TODAS;

function lerGuardada(): SelecaoUnidade | null {
	if (!browser) return null;

	const bruto = localStorage.getItem(CHAVE);
	if (!bruto) return null;
	if (bruto === TODAS) return TODAS;

	const id = Number(bruto);
	return Number.isInteger(id) && id > 0 ? id : null;
}

/** Unidade ativa (ou `TODAS`). Todo `apiFetch` manda esse valor em `X-Unidade-Id`. */
export const unidadeAtiva = writable<SelecaoUnidade | null>(lerGuardada());

/** Define (ou limpa) a unidade ativa, persistindo no localStorage. */
export function definirUnidadeAtiva(id: SelecaoUnidade | null): void {
	unidadeAtiva.set(id);

	if (!browser) return;

	if (id === null) {
		localStorage.removeItem(CHAVE);
	} else {
		localStorage.setItem(CHAVE, String(id));
	}
}

/** Texto que explica, no próprio controle, por que ele está desativado. */
export const AVISO_SO_CONSULTA =
	'"Todas as unidades" é só para consulta. Escolha uma unidade no topo para cadastrar ou alterar.';

/**
 * Fonte única do modo "todas" para as telas: atributos dos controles que gravam
 * dado de unidade. Vazio com uma unidade escolhida; `disabled` e `title` no
 * modo "todas". Espalhe por último, para prevalecer sobre o `disabled` e o
 * `title` do próprio controle: `<Button title="Editar" {...$soConsulta}>`.
 * É conforto: quem recusa a gravação é a API.
 */
export const soConsulta = derived(unidadeAtiva, (selecao): { disabled?: true; title?: string } =>
	selecao === TODAS ? { disabled: true, title: AVISO_SO_CONSULTA } : {}
);

/** Unidade ativa fora de componente (usado pelo api-client). */
export function unidadeAtivaId(): SelecaoUnidade | null {
	return get(unidadeAtiva);
}

/**
 * Para o `load` das telas de cadastro/edição e das que são por unidade
 * (plantão, fila, DJEN): no modo "todas" a tela não abre e o usuário vai para o
 * aviso que pede uma unidade, de onde volta quando escolher.
 */
export function exigirUnidade(url: URL): void {
	if (get(unidadeAtiva) === TODAS) {
		redirect(307, `/escolher-unidade?de=${encodeURIComponent(url.pathname + url.search)}`);
	}
}

/** Coluna "Unidade" (sigla) para as listas, só no modo "todas". */
export function colunaUnidade(
	selecao: SelecaoUnidade | null,
	unidades: Unidade[] | undefined | null
): Column[] {
	if (selecao !== TODAS) return [];
	const badgeMap = Object.fromEntries(
		(unidades ?? []).map((unidade) => [
			unidade.id,
			{ text: unidade.sigla, variant: 'outline' as const }
		])
	);
	return [{ header: 'Unidade', key: 'unidade_id', type: 'badge', class: 'w-[90px]', badgeMap }];
}

/**
 * Só as unidades ativas da lista. `user/me` devolve todo vínculo do usuário,
 * inclusive com unidade desativada; quem navega (seletor e store) só pode
 * oferecer as ativas, porque a API recusa `X-Unidade-Id` de unidade inativa.
 */
export function unidadesAtivas(unidades: Unidade[] | undefined | null): Unidade[] {
	return (unidades ?? []).filter((unidade) => unidade.ativa);
}

/**
 * Concilia a unidade guardada com as unidades ativas do usuário logado: mantém
 * a guardada quando ela ainda está entre elas (ou `TODAS`, se ainda houver mais
 * de uma), senão cai para a primeira ativa. Devolve o valor resultante (null
 * quando o usuário não tem unidade ativa nenhuma).
 */
export function sincronizarUnidades(unidades: Unidade[] | undefined | null): SelecaoUnidade | null {
	const disponiveis = unidadesAtivas(unidades);

	if (disponiveis.length === 0) {
		definirUnidadeAtiva(null);
		return null;
	}

	const guardada = get(unidadeAtiva);
	const valida =
		guardada === TODAS
			? disponiveis.length > 1
			: disponiveis.some((unidade) => unidade.id === guardada);
	const escolhida = valida ? guardada! : disponiveis[0].id;

	definirUnidadeAtiva(escolhida);
	return escolhida;
}
