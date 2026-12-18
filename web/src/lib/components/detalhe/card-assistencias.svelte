<script lang="ts">
	import type { Snippet } from 'svelte';
	import * as Card from '#lib/components/ui/card/index.ts';
	import Button from '#lib/components/ui/button/button.svelte';
	import type { ListAssistenciaJudiciaria } from '#lib/types/index.ts';

	// Encaminhamentos da orientação; `acao` (o botão de encaminhar) só no detalhe.
	let { assistencias, acao }: { assistencias: ListAssistenciaJudiciaria[]; acao?: Snippet } =
		$props();
</script>

<Card.Root data-testid="card-assistencias">
	<Card.Header>
		<div class="flex items-center justify-between">
			<div>
				<Card.Title>Assistências Judiciárias</Card.Title>
				<Card.Description>
					Encaminhamentos desta orientação para assistências judiciárias
				</Card.Description>
			</div>
			{@render acao?.()}
		</div>
	</Card.Header>
	<Card.Content>
		{#if assistencias.length > 0}
			<div class="space-y-2">
				{#each assistencias as assistencia (assistencia.id)}
					<div class="flex items-center justify-between rounded-md bg-muted p-3">
						<div>
							<p class="font-medium">{assistencia.nome}</p>
							{#if assistencia.cidade}
								<p class="text-sm text-muted-foreground">{assistencia.cidade}</p>
							{/if}
						</div>
						<Button
							variant="outline"
							size="sm"
							href="/plantao/assistencias-judiciarias/{assistencia.id}"
						>
							Ver Detalhes
						</Button>
					</div>
				{/each}
			</div>
		{:else}
			<p class="text-sm text-muted-foreground">Nenhuma assistência judiciária encaminhada</p>
		{/if}
	</Card.Content>
</Card.Root>
