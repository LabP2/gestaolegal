<script lang="ts">
	import History from '@lucide/svelte/icons/history';
	import { Button } from '#lib/components/ui/button/index.ts';
	import type { Rascunho } from '#lib/forms/rascunho.svelte.ts';

	let { rascunho }: { rascunho: Rascunho } = $props();

	const quando = $derived(
		rascunho.restauradoEm
			? new Date(rascunho.restauradoEm).toLocaleString('pt-BR', {
					dateStyle: 'short',
					timeStyle: 'short'
				})
			: ''
	);
</script>

{#if rascunho.restauradoEm}
	<div
		role="status"
		data-testid="aviso-rascunho"
		class="flex flex-wrap items-center gap-3 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950"
	>
		<History class="h-4 w-4 shrink-0" aria-hidden="true" />
		<p class="flex-1">
			<strong>Rascunho restaurado.</strong> Recuperamos o que foi digitado em {quando} e ainda não foi
			salvo. Confira antes de salvar.
		</p>
		<Button type="button" variant="outline" size="sm" onclick={() => rascunho.descartar()}>
			Descartar rascunho
		</Button>
	</div>
{/if}
