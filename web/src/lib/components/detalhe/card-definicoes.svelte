<script lang="ts">
	import * as Card from '#lib/components/ui/card/index.ts';

	// Card lateral do detalhe: rótulo sobre valor; valor vazio vira "--".
	let {
		titulo,
		itens
	}: {
		titulo: string;
		itens: { rotulo: string; valor?: string | null; href?: string | null }[];
	} = $props();
</script>

<Card.Root class="min-w-0">
	<Card.Header>
		<Card.Title>{titulo}</Card.Title>
	</Card.Header>
	<Card.Content>
		<dl class="space-y-3">
			{#each itens as item (item.rotulo)}
				<div>
					<dt class="text-sm text-muted-foreground">{item.rotulo}</dt>
					<dd class="font-medium break-words">
						{#if item.valor && item.href}
							<a href={item.href} class="text-primary underline-offset-4 hover:underline">
								{item.valor}
							</a>
						{:else}
							{item.valor || '--'}
						{/if}
					</dd>
				</div>
			{/each}
		</dl>
	</Card.Content>
</Card.Root>
