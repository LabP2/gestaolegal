<script lang="ts">
	import ProcessoForm from '#lib/forms/processo-form.svelte';
	import PartesEditor, {
		partesParaApi,
		type ParteEditavel
	} from '#lib/components/processos/partes-editor.svelte';
	import { Button } from '#lib/components/ui/button/index.ts';
	import { api } from '#lib/api-client.ts';
	import { goto } from '$app/navigation';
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
		<Button variant="outline" href="/processos">Voltar</Button>
	</div>

	<ProcessoForm
		data={data.form}
		{salvar}
		bind:partes
		onUpdate={(processo) => goto(`/processos/${processo.id}`)}
		onCancel={() => goto('/processos')}
	>
		{#snippet extra()}
			<PartesEditor bind:partes />
		{/snippet}
	</ProcessoForm>
</div>
