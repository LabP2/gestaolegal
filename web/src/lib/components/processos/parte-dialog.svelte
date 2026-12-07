<script lang="ts">
	import * as Dialog from '#lib/components/ui/dialog/index.ts';
	import * as AlertDialog from '#lib/components/ui/alert-dialog/index.ts';
	import NomesDjen from '#lib/components/atendidos/nomes-djen.svelte';
	import ParteAuditoria from '#lib/components/processos/parte-auditoria.svelte';
	import * as Select from '#lib/components/ui/select/index.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import { Input } from '#lib/components/ui/input/index.ts';
	import { api } from '#lib/api-client.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { toast } from 'svelte-sonner';
	import {
		TIPO_PARTE_LABEL,
		type Parte,
		type ParteGravada,
		type TipoParte
	} from '#lib/types/index.ts';

	// Edição da parte (docs/plano-partes-processo.md, §3.2). Na parte que é
	// atendido, nome e documentos são gravados no cadastro do atendido.
	let {
		idParte,
		open = $bindable(false),
		urole,
		onSalvo
	}: {
		idParte: number | null;
		open?: boolean;
		/** Desvincular e histórico: só admin (a API recusa os demais). */
		urole: string;
		onSalvo?: () => void | Promise<void>;
	} = $props();

	const admin = $derived(urole === 'admin');
	let verHistorico = $state(false);
	let confirmarDesvinculo = $state(false);
	let desvinculando = $state(false);

	async function desvincular() {
		if (!parte) return;
		desvinculando = true;
		try {
			await api.post(`partes/${parte.id}/desvincular`, {});
			toast.success('Parte desvinculada do atendido');
			confirmarDesvinculo = false;
			await carregar(parte.id);
			await onSalvo?.();
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível desvincular a parte.'));
		} finally {
			desvinculando = false;
		}
	}

	const TIPOS = Object.entries(TIPO_PARTE_LABEL) as [TipoParte, string][];

	let parte = $state<Parte | null>(null);
	let form = $state({ tipo: 'fisica' as TipoParte, nome: '', cpf: '', cnpj: '', obs: '' });
	let salvando = $state(false);

	$effect(() => {
		if (open && idParte !== null) carregar(idParte);
	});

	async function carregar(id: number) {
		parte = null;
		verHistorico = false;
		try {
			const p = await api.get<Parte>(`partes/${id}`);
			parte = p;
			form = {
				tipo: p.tipo,
				nome: p.nome,
				cpf: p.cpf ?? '',
				cnpj: p.cnpj ?? '',
				obs: p.obs ?? ''
			};
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível carregar a parte.'));
			open = false;
		}
	}

	async function salvar(event: SubmitEvent) {
		event.preventDefault();
		if (!parte) return;
		salvando = true;
		try {
			// Só o que mudou: ausente fica como está (CPF legado inválido segue editável).
			const atual = {
				...form,
				cpf: form.cpf || null,
				cnpj: form.cnpj || null,
				obs: form.obs || null
			};
			const corpo = Object.fromEntries(
				Object.entries(atual).filter(([k, v]) => v !== (parte as Parte)[k as keyof Parte])
			);
			const { aviso } = await api.put<Pick<ParteGravada, 'aviso'>>(`partes/${parte.id}`, corpo);
			if (aviso) toast.warning(aviso.mensagem, { duration: 10000 });
			else toast.success('Parte atualizada');
			open = false;
			await onSalvo?.();
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível salvar a parte.'));
		} finally {
			salvando = false;
		}
	}
</script>

<Dialog.Root bind:open>
	<Dialog.Content class="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
		<Dialog.Header>
			<Dialog.Title>Editar parte</Dialog.Title>
			<Dialog.Description>
				{#if parte?.id_atendido}
					Esta parte é um atendido: nome e documentos são gravados no cadastro dele, e a alteração
					fica registrada.
				{:else}
					Parte sem atendido. A alteração fica registrada.
				{/if}
			</Dialog.Description>
		</Dialog.Header>
		{#if !parte}
			<p class="py-6 text-sm text-muted-foreground">Carregando…</p>
		{:else}
			<form class="space-y-4" onsubmit={salvar}>
				<div>
					<span class="mb-1 block text-sm font-medium">Tipo</span>
					<Select.Root type="single" bind:value={form.tipo}>
						<Select.Trigger class="w-full" aria-label="Tipo da parte">
							{TIPO_PARTE_LABEL[form.tipo]}
						</Select.Trigger>
						<Select.Content>
							{#each TIPOS as [valor, rotulo] (valor)}
								<Select.Item value={valor}>{rotulo}</Select.Item>
							{/each}
						</Select.Content>
					</Select.Root>
				</div>
				<div>
					<label for="editar-parte-nome" class="mb-1 block text-sm font-medium">Nome</label>
					<Input
						id="editar-parte-nome"
						bind:value={form.nome}
						maxlength={parte.id_atendido ? 80 : 150}
						required
					/>
				</div>
				<div class="grid gap-4 sm:grid-cols-2">
					<div>
						<label for="editar-parte-cpf" class="mb-1 block text-sm font-medium">CPF</label>
						<Input id="editar-parte-cpf" bind:value={form.cpf} placeholder="Opcional" />
					</div>
					<div>
						<label for="editar-parte-cnpj" class="mb-1 block text-sm font-medium">CNPJ</label>
						<Input id="editar-parte-cnpj" bind:value={form.cnpj} placeholder="Opcional" />
					</div>
				</div>
				<div>
					<label for="editar-parte-obs" class="mb-1 block text-sm font-medium">Observações</label>
					<Input id="editar-parte-obs" bind:value={form.obs} placeholder="Opcional" />
				</div>
				<Dialog.Footer>
					<Button type="button" variant="outline" onclick={() => (open = false)}>Cancelar</Button>
					<Button type="submit" disabled={salvando}>Salvar</Button>
				</Dialog.Footer>
			</form>
			{#key parte.id}
				<NomesDjen base="partes/{parte.id}" podeEditar={parte.pode_editar} />
			{/key}
			{#if admin}
				<div class="space-y-3 border-t pt-4">
					<div class="flex flex-wrap gap-2">
						<Button
							type="button"
							variant="outline"
							size="sm"
							aria-expanded={verHistorico}
							onclick={() => (verHistorico = !verHistorico)}
						>
							{verHistorico ? 'Ocultar histórico' : 'Ver histórico'}
						</Button>
						{#if parte.id_atendido}
							<Button
								type="button"
								variant="destructive"
								size="sm"
								onclick={() => (confirmarDesvinculo = true)}
							>
								Desvincular do atendido
							</Button>
						{/if}
					</div>
					{#if verHistorico}
						<ParteAuditoria idParte={parte.id} />
					{/if}
				</div>
			{/if}
		{/if}
	</Dialog.Content>
</Dialog.Root>

<AlertDialog.Root bind:open={confirmarDesvinculo}>
	<AlertDialog.Content>
		<AlertDialog.Header>
			<AlertDialog.Title>Desvincular {parte?.nome} do atendido?</AlertDialog.Title>
			<AlertDialog.Description>
				Para corrigir cadastro ligado por engano. A parte passa a ter nome e documento próprios
				(copiados do atendido) e continua nos mesmos processos, com o mesmo lado. O atendido não é
				alterado. A ação fica no histórico.
			</AlertDialog.Description>
		</AlertDialog.Header>
		<AlertDialog.Footer>
			<AlertDialog.Cancel disabled={desvinculando}>Cancelar</AlertDialog.Cancel>
			<Button variant="destructive" disabled={desvinculando} onclick={desvincular}>
				Desvincular
			</Button>
		</AlertDialog.Footer>
	</AlertDialog.Content>
</AlertDialog.Root>
