<script lang="ts">
	import ProcessoForm from '#lib/forms/processo-form.svelte';
	import type { PageData } from './$types';
	import Button from '#lib/components/ui/button/button.svelte';
	import EtiquetasInput from '#lib/components/processos/etiquetas-input.svelte';
	import { api } from '#lib/api-client.ts';
	import { goto } from '$app/navigation';
	import { ETIQUETA_PAPEIS_GEREM, type Etiqueta, type Processo } from '#lib/types/index.ts';

	let { data }: { data: PageData } = $props();
	const { processo } = $derived(data);
	// svelte-ignore state_referenced_locally
	let etiquetas = $state<Etiqueta[]>(data.etiquetas);

	async function salvar(dados: Record<string, unknown>) {
		// Independentes: em paralelo, para não somar a espera das duas gravações.
		const [salvo] = await Promise.all([
			api.put<Processo>(`caso/${processo.id_caso}/processos/${processo.id}`, dados),
			api.put(`processos/${processo.id}/etiquetas`, { etiquetas: etiquetas.map((e) => e.id) })
		]);
		return salvo;
	}
</script>

<div class="min-h-screen bg-background">
	<div class="w-full min-w-0 py-1">
		<div class="mb-8">
			<div class="flex items-center justify-between">
				<div>
					<h1 class="text-3xl font-bold tracking-tight text-foreground">
						Editar Processo {processo.identificacao || `#${processo.id}`}
					</h1>
					<p class="mt-2 text-muted-foreground">Atualize as informações do processo no sistema</p>
				</div>
				<Button variant="outline" href="/processos/{processo.id}">Voltar</Button>
			</div>
		</div>
	</div>
	{#key processo.id}
		<ProcessoForm
			data={data.form}
			casoId={processo.id_caso ?? undefined}
			processoId={processo.id}
			isCreateMode={false}
			{salvar}
			onCancel={() => goto(`/processos/${processo.id}`)}
		>
			{#snippet extra()}
				<div class="mt-6 space-y-2">
					<label for="processo-etiquetas" class="text-sm font-medium">Etiquetas</label>
					<EtiquetasInput
						id="processo-etiquetas"
						bind:selecionadas={etiquetas}
						podeCriar={ETIQUETA_PAPEIS_GEREM.includes(data.me.urole)}
					/>
				</div>
			{/snippet}
		</ProcessoForm>
	{/key}
</div>
