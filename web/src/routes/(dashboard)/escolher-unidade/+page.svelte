<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import * as Card from '#lib/components/ui/card/index.ts';
	import { TODAS, unidadeAtiva } from '#lib/stores/unidade.ts';

	// Só caminho interno: `de` vem da URL e não pode levar para fora do sistema.
	const de = $derived.by(() => {
		const valor = page.url.searchParams.get('de') ?? '/';
		return valor.startsWith('/') && !valor.startsWith('//') ? valor : '/';
	});

	// Escolhida uma unidade no seletor do topo, volta para a tela pedida.
	$effect(() => {
		if ($unidadeAtiva !== TODAS) goto(de, { replaceState: true });
	});
</script>

<svelte:head>
	<title>Escolha uma unidade - Gestão Legal</title>
</svelte:head>

<Card.Root class="mx-auto mt-6 w-full max-w-xl">
	<Card.Header>
		<Card.Title>Escolha uma unidade</Card.Title>
	</Card.Header>
	<Card.Content class="space-y-2 text-sm leading-relaxed text-muted-foreground">
		<p>
			"Todas as unidades" serve só para consulta. Cadastros, edições e as telas de plantão, escala,
			fila e DJEN funcionam por unidade.
		</p>
		<p>Escolha a unidade no seletor do topo da página para continuar.</p>
	</Card.Content>
</Card.Root>
