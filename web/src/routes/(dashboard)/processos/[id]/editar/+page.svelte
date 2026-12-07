<script lang="ts">
	import { formatarCnj } from '#lib/utils/cnj.ts';
	import ProcessoForm from '#lib/forms/processo-form.svelte';
	import PartesEditor, { type ParteEditavel } from '#lib/components/processos/partes-editor.svelte';
	import EtiquetasInput from '#lib/components/processos/etiquetas-input.svelte';
	import { Button } from '#lib/components/ui/button/index.ts';
	import { api } from '#lib/api-client.ts';
	import { goto } from '$app/navigation';
	import {
		ApiException,
		ETIQUETA_PAPEIS_GEREM,
		type Etiqueta,
		type Processo
	} from '#lib/types/index.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	// svelte-ignore state_referenced_locally
	const { processo } = data;

	let partes = $state<ParteEditavel[]>(
		processo.partes.map((p) => ({
			id_atendido: p.id_atendido,
			nome: p.nome,
			polo: p.polo,
			sem_triagem: p.sem_triagem
		}))
	);

	let etiquetas = $state<Etiqueta[]>(processo.etiquetas);
	// As partes do processo de caso vêm do caso; só o sem caso as edita aqui.
	const semCaso = processo.id_caso === null;

	async function salvar(dados: Record<string, unknown>) {
		if (semCaso && partes.length === 0) {
			throw new ApiException('Informe pelo menos uma parte do processo', 'VALIDATION_ERROR');
		}
		// Independentes: em paralelo, para não somar a espera das duas gravações.
		const [salvo] = await Promise.all([
			api.put<Processo>(
				`processos/${processo.id}`,
				semCaso
					? {
							...dados,
							partes: partes.map((p) => ({ id_atendido: p.id_atendido, polo: p.polo }))
						}
					: dados
			),
			api.put(`processos/${processo.id}/etiquetas`, { etiquetas: etiquetas.map((e) => e.id) })
		]);
		return salvo;
	}
</script>

<div class="min-h-screen bg-background">
	<div class="mb-8 flex flex-wrap items-center justify-between gap-4">
		<div>
			<h1 class="text-3xl font-bold tracking-tight text-foreground">
				Editar processo {formatarCnj(processo.numero) || `#${processo.id}`}
			</h1>
			<p class="mt-2 text-muted-foreground">
				{#if semCaso}
					Processo sem caso
				{:else}
					Processo do <a class="underline" href="/casos/{processo.id_caso}">
						caso #{processo.id_caso}
					</a>
				{/if}
			</p>
		</div>
		<Button variant="outline" href="/processos/{processo.id}">Voltar</Button>
	</div>

	<ProcessoForm
		data={data.form}
		isCreateMode={false}
		{salvar}
		onCancel={() => goto(`/processos/${processo.id}`)}
	>
		{#snippet extra()}
			{#if semCaso}
				<PartesEditor bind:partes />
			{/if}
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
</div>
