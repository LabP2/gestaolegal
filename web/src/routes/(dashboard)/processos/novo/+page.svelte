<script lang="ts">
	import { aposSalvar, voltar } from '#lib/navegacao.ts';
	import BotaoVoltar from '#lib/components/botao-voltar.svelte';
	import ProcessoForm from '#lib/forms/processo-form.svelte';
	import PartesEditor, {
		partesParaApi,
		type ParteEditavel
	} from '#lib/components/processos/partes-editor.svelte';
	import { api } from '#lib/api-client.ts';
	import { ApiException, type Processo } from '#lib/types/index.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();

	let partes = $state<ParteEditavel[]>([]);

	async function salvar(dados: Record<string, unknown>) {
		const corpo = partesParaApi(partes);
		if (corpo.erro) throw new ApiException(corpo.erro, 'VALIDATION_ERROR');
		return api.post<Processo>('processos', { ...dados, partes: corpo.partes });
	}
</script>

<div class="min-h-screen bg-background">
	<div class="mb-8 flex flex-wrap items-center justify-between gap-4">
		<div>
			<h1 class="text-3xl font-bold tracking-tight text-foreground">Novo processo sem caso</h1>
			<p class="mt-2 text-muted-foreground">
				Processo acompanhado sem abrir caso (ex.: Procuradoria). Com número CNJ, a rotina do DJEN
				busca o histórico de publicações.
			</p>
		</div>
		<BotaoVoltar padrao="/processos" />
	</div>

	<ProcessoForm
		data={data.form}
		{salvar}
		bind:partes
		onUpdate={(processo) => aposSalvar(`/processos/${processo.id}`)}
		onCancel={() => voltar('/processos')}
	>
		{#snippet extra()}
			<PartesEditor bind:partes />
		{/snippet}
	</ProcessoForm>
</div>
