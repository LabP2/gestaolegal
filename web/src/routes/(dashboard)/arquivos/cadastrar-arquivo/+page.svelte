<script lang="ts">
	import BotaoVoltar from '#lib/components/botao-voltar.svelte';
	import ArquivoForm from '#lib/forms/arquivo-form.svelte';
</script>

<div class="w-full min-w-0 py-1">
	<div class="mb-8 flex items-center justify-between">
		<div>
			<h1 class="text-3xl font-bold tracking-tight text-foreground">Cadastrar Arquivo</h1>
			<p class="mt-2 text-muted-foreground">Compartilhe um documento com toda a organização.</p>
		</div>
		<BotaoVoltar padrao="/arquivos" />
	</div>
	<ArquivoForm />
</div>
