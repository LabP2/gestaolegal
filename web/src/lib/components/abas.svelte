<script lang="ts">
	import { page } from '$app/state';
	let {
		itens,
		atual,
		contadores = {},
		rotulo = 'Seções',
		testid,
		elemento = $bindable(),
		href = endereco
	}: {
		itens: readonly { id: string; nome: string }[];
		atual: string;
		contadores?: Record<string, number | null>;
		rotulo?: string;
		testid?: string;
		elemento?: HTMLElement;
		href?: (id: string) => string;
	} = $props();
	function endereco(id: string) {
		const url = new URL((page.shallow?.url ?? page.url).href);
		if (id === 'principal') url.searchParams.delete('aba');
		else url.searchParams.set('aba', id);
		return url.pathname + url.search;
	}
</script>

<nav
	aria-label={rotulo}
	bind:this={elemento}
	class="relative mb-4 overflow-x-auto border-b"
	data-testid={testid}
>
	<div class="flex w-max gap-1">
		{#each itens as item (item.id)}
			{@const selecionada = atual === item.id}
			<a
				href={href(item.id)}
				data-aba={item.id}
				data-sveltekit-reset="false"
				aria-current={selecionada ? 'page' : undefined}
				class="-mb-px flex items-center gap-1.5 border-b-2 px-3 py-2 text-sm font-medium whitespace-nowrap {selecionada
					? 'border-primary text-foreground'
					: 'border-transparent text-muted-foreground hover:text-foreground'}"
			>
				{item.nome}
				{#if contadores[item.id] != null}<span
						class="rounded-full bg-muted px-1.5 text-xs tabular-nums"
					>
						{contadores[item.id]}
					</span>{/if}
			</a>
		{/each}
	</div>
</nav>
