<script lang="ts">
	import * as Select from '#lib/components/ui/select/index.ts';
	import { goto, refreshAll } from '$app/navigation';
	import { page } from '$app/state';
	import {
		definirUnidadeAtiva,
		TODAS,
		unidadeAtiva,
		type SelecaoUnidade
	} from '#lib/stores/unidade.ts';
	import type { Unidade } from '#lib/types/index.ts';

	let { unidades = [] }: { unidades?: Unidade[] } = $props();
	let trocando = $state(false);

	const rotulo = $derived(
		$unidadeAtiva === TODAS
			? 'Todas'
			: (unidades.find((unidade) => unidade.id === $unidadeAtiva) ?? unidades[0])?.sigla
	);

	async function trocar(valor: string) {
		const id: SelecaoUnidade = valor === TODAS ? TODAS : Number(valor);
		const valido = id === TODAS || unidades.some((unidade) => unidade.id === id);
		if (trocando || !valido || id === $unidadeAtiva) return;

		trocando = true;
		try {
			definirUnidadeAtiva(id);
			if (['/plantao/escala', '/plantao/configurar-abertura'].includes(page.url.pathname)) {
				await goto('/plantao/escalas', { refreshAll: true });
				return;
			}
			const detalhe = page.url.pathname.match(
				/^(\/casos|\/plantao\/atendidos-assistidos)\/\d+(?:\/|$)/
			);
			// "Todas" inclui a unidade anterior: o registro aberto continua visível.
			if (detalhe && id !== TODAS) {
				// Sai também das telas dependentes e de edição. Invalidar antes
				// de sair tentaria buscar o registro antigo na nova unidade.
				await goto(detalhe[1], { refreshAll: true });
			} else {
				await refreshAll();
			}
		} finally {
			trocando = false;
		}
	}
</script>

{#if unidades.length > 1}
	<Select.Root
		type="single"
		value={String($unidadeAtiva ?? '')}
		onValueChange={trocar}
		name="unidade"
		disabled={trocando}
	>
		<Select.Trigger class="w-[140px]" aria-label="Unidade ativa">
			{rotulo ?? 'Unidade'}
		</Select.Trigger>
		<Select.Content>
			<Select.Item value={TODAS}>Todas as unidades</Select.Item>
			{#each unidades as unidade (unidade.id)}
				<Select.Item value={String(unidade.id)}>{unidade.nome}</Select.Item>
			{/each}
		</Select.Content>
	</Select.Root>
{:else if unidades.length === 1}
	<span class="text-sm font-medium text-muted-foreground" title={unidades[0].nome}>
		{unidades[0].sigla}
	</span>
{/if}
