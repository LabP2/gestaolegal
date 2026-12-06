<script lang="ts">
	import type { Snippet } from 'svelte';
	import { cn } from '#lib/utils.ts';
	import { COR_ETIQUETA_CLASSE, type Etiqueta } from '#lib/types/index.ts';

	let {
		etiqueta,
		onclick,
		title,
		class: className,
		children
	}: {
		etiqueta: Pick<Etiqueta, 'nome' | 'cor'>;
		onclick?: () => void;
		title?: string;
		class?: string;
		children?: Snippet;
	} = $props();

	const classes = $derived(
		cn(
			'inline-flex max-w-[160px] items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium',
			COR_ETIQUETA_CLASSE[etiqueta.cor ?? 'cinza'],
			className
		)
	);
</script>

{#if onclick}
	<button type="button" class={cn(classes, 'cursor-pointer hover:opacity-80')} {onclick} {title}>
		<span class="truncate">{etiqueta.nome}</span>
		{@render children?.()}
	</button>
{:else}
	<span class={classes} {title}>
		<span class="truncate">{etiqueta.nome}</span>
		{@render children?.()}
	</span>
{/if}
