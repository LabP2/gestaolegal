<script lang="ts">
	import type { Snippet } from 'svelte';
	import * as Card from '#lib/components/ui/card/index.ts';

	let {
		texto,
		class: className = '',
		children
	}: { texto?: string | null; class?: string; children?: Snippet } = $props();
</script>

<Card.Root class="min-w-0 {className}">
	<Card.Header>
		<Card.Title>Descrição</Card.Title>
	</Card.Header>
	<Card.Content class="space-y-4">
		{#if texto}
			<!-- HTML já limpo pela API (gestaolegal/utils/texto_rico.py). -->
			<div class="texto-rico">{@html texto}</div>
		{:else}
			<p class="text-sm text-muted-foreground">Sem descrição informada.</p>
		{/if}
		{@render children?.()}
	</Card.Content>
</Card.Root>
