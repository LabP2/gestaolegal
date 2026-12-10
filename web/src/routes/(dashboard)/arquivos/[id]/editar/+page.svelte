<script lang="ts">
	import BotaoVoltar from '#lib/components/botao-voltar.svelte';
	import ArquivoForm from '#lib/forms/arquivo-form.svelte';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();
</script>

<div class="w-full min-w-0 py-1">
	<div class="mb-8 flex items-center justify-between">
		<div>
			<h1 class="text-3xl font-bold tracking-tight text-foreground">Editar Arquivo</h1>
			<p class="mt-2 text-muted-foreground">Altere o título, a descrição ou substitua o arquivo.</p>
		</div>
		<BotaoVoltar padrao={`/arquivos/${data.arquivo.id}`} />
	</div>
	{#key data.arquivo.id}
		<ArquivoForm arquivo={data.arquivo} />
	{/key}
</div>
