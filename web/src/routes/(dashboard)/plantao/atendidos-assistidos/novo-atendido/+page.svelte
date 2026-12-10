<script lang="ts">
	import BotaoVoltar from '#lib/components/botao-voltar.svelte';
	import AtendidoForm from '#lib/forms/atendido-form.svelte';
	import { page } from '$app/state';
	import { voltar } from '#lib/navegacao.ts';
	import { entregarAtendidoNovo } from '#lib/utils/atendido-novo.ts';
	import { destinoInterno } from '#lib/utils/rotas.ts';
	import type { Atendido } from '#lib/types/index.ts';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();

	// Aberto pelo atalho de outra tela (nova orientação): ao salvar, volta para ela com o
	// atendido criado; sem `retorno`, segue o fluxo normal (detalhe do atendido).
	const retornoSeguro = destinoInterno(page.url.searchParams.get('retorno'));
	const retorno = retornoSeguro === '/' ? null : retornoSeguro;

	function aoCriar(atendido: Atendido) {
		if (!retorno) return;
		entregarAtendidoNovo(retorno, atendido);
		voltar(retorno);
	}
</script>

<div class="min-h-screen bg-background">
	<div class="w-full min-w-0 py-1">
		<div class="mb-8">
			<div class="flex items-center justify-between">
				<div>
					<h1 class="text-3xl font-bold tracking-tight text-foreground">Novo Atendido</h1>
					<p class="mt-2 text-muted-foreground">Cadastre um novo atendido no sistema</p>
				</div>
				<BotaoVoltar padrao={retorno ?? '/plantao/atendidos-assistidos'} />
			</div>
		</div>
		<AtendidoForm
			data={data.form}
			isCreateMode={true}
			onUpdate={retorno ? aoCriar : undefined}
			cancelarPara={retorno ?? undefined}
		/>
	</div>
</div>
