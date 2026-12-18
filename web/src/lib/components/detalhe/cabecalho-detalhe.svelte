<script lang="ts">
	import type { Snippet } from 'svelte';

	// Cabeçalho das telas de detalhe (caso, orientação): número com selos, atendidos,
	// área · subárea, linha extra e ações à direita.
	let {
		titulo,
		atendidos = [],
		area,
		subArea,
		selos,
		extra,
		acoes
	}: {
		titulo: string;
		atendidos?: string[];
		area: string;
		subArea?: string | null;
		selos?: Snippet;
		extra?: Snippet;
		acoes?: Snippet;
	} = $props();
</script>

<div class="flex flex-wrap items-start justify-between gap-4">
	<div class="min-w-0 space-y-1">
		<div class="flex flex-wrap items-center gap-2">
			<h1 class="text-3xl font-bold tracking-tight">{titulo}</h1>
			{@render selos?.()}
		</div>
		{#if atendidos.length}
			<p class="text-lg font-medium break-words" data-testid="atendidos-detalhe">
				{atendidos.join(', ')}
			</p>
		{/if}
		<p class="text-muted-foreground">
			{area}{#if subArea}&nbsp;· {subArea}{/if}
		</p>
		{@render extra?.()}
	</div>
	<div class="flex flex-wrap gap-2">
		{@render acoes?.()}
	</div>
</div>
