<script lang="ts">
	import { invalidateAll } from '$app/navigation';
	import { toast } from 'svelte-sonner';
	import { api } from '#lib/api-client.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { cn } from '#lib/utils.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import Input from '#lib/components/ui/input/input.svelte';
	import Checkbox from '#lib/components/ui/checkbox/checkbox.svelte';
	import * as Table from '#lib/components/ui/table/index.ts';
	import * as Select from '#lib/components/ui/select/index.ts';
	import ConfirmAction from '#lib/components/confirm-action.svelte';
	import EtiquetaChip from '#lib/components/processos/etiqueta-chip.svelte';
	import {
		CORES_ETIQUETA,
		COR_ETIQUETA_CLASSE,
		ETIQUETA_PAPEIS_GEREM,
		type CorEtiqueta,
		type EtiquetaComUso
	} from '#lib/types/index.ts';
	import Pencil from '@lucide/svelte/icons/pencil';
	import Plus from '@lucide/svelte/icons/plus';
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const etiquetas = $derived(data.etiquetas);
	const podeGerir = $derived(ETIQUETA_PAPEIS_GEREM.includes(data.me.urole));

	let novoNome = $state('');
	let novaCor = $state<CorEtiqueta | null>(null);
	let editando = $state<number | null>(null);
	let nomeEditado = $state('');
	let marcadas = $state<number[]>([]);
	let destino = $state('');

	const paraUnir = $derived(etiquetas.filter((e) => marcadas.includes(e.id)));

	async function executar(acao: () => Promise<unknown>, sucesso: string) {
		try {
			await acao();
			toast.success(sucesso);
			await invalidateAll();
			return true;
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível concluir'));
			return false;
		}
	}

	async function criar(event: SubmitEvent) {
		event.preventDefault();
		if (!novoNome.trim()) return;
		const ok = await executar(
			() => api.post('etiquetas', { nome: novoNome, cor: novaCor }),
			'Etiqueta criada'
		);
		if (ok) {
			novoNome = '';
			novaCor = null;
		}
	}

	async function renomear(etiqueta: EtiquetaComUso) {
		if (nomeEditado.trim() && nomeEditado !== etiqueta.nome) {
			const ok = await executar(
				() => api.put(`etiquetas/${etiqueta.id}`, { nome: nomeEditado }),
				'Etiqueta renomeada'
			);
			if (!ok) return;
		}
		editando = null;
	}

	function mudarCor(etiqueta: EtiquetaComUso, cor: CorEtiqueta) {
		return executar(() => api.put(`etiquetas/${etiqueta.id}`, { cor }), 'Cor alterada');
	}

	async function unir() {
		const id = Number(destino);
		const ok = await executar(
			() =>
				api.post(`etiquetas/${id}/unir`, {
					origens: marcadas.filter((m) => m !== id)
				}),
			'Etiquetas unidas'
		);
		if (ok) {
			marcadas = [];
			destino = '';
		}
	}

	function marcar(id: number, marcada: boolean) {
		marcadas = marcada ? [...marcadas, id] : marcadas.filter((m) => m !== id);
		if (!marcadas.includes(Number(destino))) destino = '';
	}
</script>

{#snippet paleta(atual: CorEtiqueta | null, escolher: (cor: CorEtiqueta) => void)}
	<div class="flex gap-1">
		{#each CORES_ETIQUETA as cor (cor)}
			<button
				type="button"
				title={cor}
				aria-label={`Cor ${cor}`}
				aria-pressed={(atual ?? 'cinza') === cor}
				class={cn(
					'size-5 rounded-full border',
					COR_ETIQUETA_CLASSE[cor],
					(atual ?? 'cinza') === cor && 'ring-2 ring-ring ring-offset-1'
				)}
				onclick={() => escolher(cor)}
			></button>
		{/each}
	</div>
{/snippet}

<div class="space-y-6">
	<div>
		<h1 class="text-3xl font-bold tracking-tight">Etiquetas de processos</h1>
		<p class="text-muted-foreground">
			Valem para todas as unidades. Nomes que só diferem em acentos ou maiúsculas são a mesma
			etiqueta.
		</p>
	</div>

	{#if podeGerir}
		<form class="flex flex-wrap items-end gap-3 rounded-lg border bg-card p-4" onsubmit={criar}>
			<div class="w-full max-w-sm">
				<label for="etiqueta-nova" class="mb-1 block text-sm font-medium">Nova etiqueta</label>
				<Input id="etiqueta-nova" bind:value={novoNome} maxlength={50} placeholder="Nome" />
			</div>
			<div>
				<span class="mb-2 block text-sm font-medium">Cor</span>
				{@render paleta(novaCor, (cor) => (novaCor = cor))}
			</div>
			<Button type="submit" disabled={!novoNome.trim()}>
				<Plus class="mr-2 h-4 w-4" />
				Criar
			</Button>
		</form>

		{#if paraUnir.length >= 2}
			<div class="flex flex-wrap items-center gap-3 rounded-lg border bg-muted/50 p-4">
				<span class="text-sm">Unir {paraUnir.length} etiquetas, mantendo:</span>
				<Select.Root type="single" bind:value={destino}>
					<Select.Trigger class="w-[220px]" aria-label="Etiqueta que fica">
						{paraUnir.find((e) => String(e.id) === destino)?.nome ?? 'Escolha a que fica'}
					</Select.Trigger>
					<Select.Content>
						{#each paraUnir as e (e.id)}
							<Select.Item value={String(e.id)}>{e.nome}</Select.Item>
						{/each}
					</Select.Content>
				</Select.Root>
				{#if destino}
					<ConfirmAction
						title="Unir etiquetas?"
						description={`As outras ${paraUnir.length - 1} etiquetas serão apagadas e os processos delas passarão a ter "${paraUnir.find((e) => String(e.id) === destino)?.nome}". Não dá para desfazer.`}
						confirmText="Unir"
						triggerText="Unir"
						buttonVariant="default"
						onConfirm={unir}
					/>
				{/if}
				<Button variant="ghost" size="sm" onclick={() => (marcadas = [])}>Cancelar</Button>
			</div>
		{/if}
	{/if}

	<div class="rounded-lg border bg-card">
		<Table.Root>
			<Table.Header>
				<Table.Row>
					{#if podeGerir}
						<Table.Head class="w-[40px]"><span class="sr-only">Marcar para unir</span></Table.Head>
					{/if}
					<Table.Head>Etiqueta</Table.Head>
					{#if podeGerir}
						<Table.Head class="w-[240px]">Cor</Table.Head>
					{/if}
					<Table.Head class="w-[120px]">Processos</Table.Head>
					{#if podeGerir}
						<Table.Head class="w-[100px] text-right">Ações</Table.Head>
					{/if}
				</Table.Row>
			</Table.Header>
			<Table.Body>
				{#each etiquetas as etiqueta (etiqueta.id)}
					<Table.Row>
						{#if podeGerir}
							<Table.Cell>
								<Checkbox
									aria-label={`Marcar ${etiqueta.nome} para unir`}
									checked={marcadas.includes(etiqueta.id)}
									onCheckedChange={(v) => marcar(etiqueta.id, v === true)}
								/>
							</Table.Cell>
						{/if}
						<Table.Cell>
							{#if editando === etiqueta.id}
								<form
									class="flex gap-2"
									onsubmit={(e) => {
										e.preventDefault();
										renomear(etiqueta);
									}}
								>
									<Input
										bind:value={nomeEditado}
										maxlength={50}
										class="h-8 max-w-xs"
										aria-label="Novo nome"
										onkeydown={(e) => e.key === 'Escape' && (editando = null)}
									/>
									<Button type="submit" size="sm">Salvar</Button>
									<Button type="button" size="sm" variant="ghost" onclick={() => (editando = null)}>
										Cancelar
									</Button>
								</form>
							{:else}
								<EtiquetaChip {etiqueta} />
							{/if}
						</Table.Cell>
						{#if podeGerir}
							<Table.Cell>
								{@render paleta(etiqueta.cor, (cor) => mudarCor(etiqueta, cor))}
							</Table.Cell>
						{/if}
						<Table.Cell>
							<a class="text-primary hover:underline" href="/processos?etiquetas={etiqueta.id}">
								{etiqueta.total_processos}
							</a>
						</Table.Cell>
						{#if podeGerir}
							<Table.Cell class="text-right">
								<div class="flex justify-end gap-1">
									<Button
										variant="ghost"
										size="sm"
										title="Renomear"
										onclick={() => {
											editando = etiqueta.id;
											nomeEditado = etiqueta.nome;
										}}
									>
										<Pencil class="h-4 w-4" />
									</Button>
									<ConfirmAction
										title="Apagar etiqueta?"
										description={etiqueta.total_processos
											? `"${etiqueta.nome}" será removida de ${etiqueta.total_processos} processo(s). Não dá para desfazer.`
											: `"${etiqueta.nome}" não está em nenhum processo.`}
										confirmText="Apagar"
										buttonVariant="ghost"
										onConfirm={() =>
											executar(
												() => api.delete(`etiquetas/${etiqueta.id}`),
												'Etiqueta apagada'
											).then(() => {})}
									>
										{#snippet trigger()}
											<Trash2 class="h-4 w-4" />
										{/snippet}
									</ConfirmAction>
								</div>
							</Table.Cell>
						{/if}
					</Table.Row>
				{:else}
					<Table.Row>
						<Table.Cell colspan={5} class="text-center text-muted-foreground">
							Nenhuma etiqueta cadastrada. Também dá para criar na edição do processo.
						</Table.Cell>
					</Table.Row>
				{/each}
			</Table.Body>
		</Table.Root>
	</div>
</div>
