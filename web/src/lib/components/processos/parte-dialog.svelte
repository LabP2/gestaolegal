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
		PROCESSO_PAPEIS_SEM_CASO,
		TIPO_PARTE_LABEL,
		type Parte,
		type ParteCandidata,
		type AvisoParte,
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
	// Ligar parte avulsa a um atendido (plano-tela-partes, P5): só quem vê a unidade toda.
	const podeLigar = $derived(PROCESSO_PAPEIS_SEM_CASO.includes(urole));
	let buscaAtendido = $state('');
	let atendidos = $state<ParteCandidata[]>([]);
	let ligarA = $state<ParteCandidata | null>(null);
	let ligando = $state(false);

	async function procurarAtendidos() {
		const q = buscaAtendido.trim();
		if (q.length < 2) {
			atendidos = [];
			return;
		}
		try {
			const lista = await api.get<ParteCandidata[]>(`partes?q=${encodeURIComponent(q)}`);
			// Atendido que já é parte não pode ser ligado (seria juntar duas partes).
			atendidos = lista.filter((c) => c.id_atendido !== null && c.id_parte === null);
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível buscar atendidos.'));
		}
	}

	async function ligar() {
		if (!parte || !ligarA) return;
		ligando = true;
		try {
			await api.post(`partes/${parte.id}/ligar`, { id_atendido: ligarA.id_atendido });
			toast.success('Parte ligada ao atendido');
			ligarA = null;
			buscaAtendido = '';
			atendidos = [];
			await carregar(parte.id);
			await onSalvo?.();
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível ligar a parte.'));
		} finally {
			ligando = false;
		}
	}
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
			const { aviso } = await api.put<{ aviso: AvisoParte | null }>(`partes/${parte.id}`, corpo);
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
			{#if podeLigar && parte.pode_editar && !parte.id_atendido}
				<section class="space-y-2 border-t pt-4" aria-label="Ligar a atendido">
					<label for="ligar-atendido-busca" class="block text-sm font-medium">
						Ligar a um atendido
					</label>
					<p class="text-xs text-muted-foreground">
						A parte passa a usar nome e documento do cadastro do atendido. O nome atual vira
						variação e os processos mantêm o mesmo lado.
					</p>
					<Input
						id="ligar-atendido-busca"
						bind:value={buscaAtendido}
						ondebounceinput={procurarAtendidos}
						debounceMs={400}
						placeholder="Nome do atendido"
					/>
					{#if atendidos.length}
						<ul class="divide-y rounded-md border text-sm">
							{#each atendidos as a (a.id_atendido)}
								<li class="flex items-center justify-between gap-2 px-3 py-2">
									<span>
										{a.nome}
										{#if a.unidade}<span class="text-muted-foreground"> · {a.unidade}</span>{/if}
									</span>
									<Button
										type="button"
										size="sm"
										variant="outline"
										aria-label="Ligar a {a.nome}"
										onclick={() => (ligarA = a)}
									>
										Ligar
									</Button>
								</li>
							{/each}
						</ul>
					{:else if buscaAtendido.trim().length >= 2}
						<p class="text-xs text-muted-foreground">Nenhum atendido sem parte com esse nome.</p>
					{/if}
				</section>
			{/if}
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

<AlertDialog.Root open={ligarA !== null} onOpenChange={(v) => !v && (ligarA = null)}>
	<AlertDialog.Content>
		<AlertDialog.Header>
			<AlertDialog.Title>Ligar {parte?.nome} a {ligarA?.nome}?</AlertDialog.Title>
			<AlertDialog.Description>
				Nome e documento passam a vir do cadastro do atendido{ligarA?.unidade
					? ` (${ligarA.unidade})`
					: ''}. A ação fica no histórico; desfazer exige um administrador.
			</AlertDialog.Description>
		</AlertDialog.Header>
		<AlertDialog.Footer>
			<AlertDialog.Cancel disabled={ligando}>Cancelar</AlertDialog.Cancel>
			<Button disabled={ligando} onclick={ligar}>Ligar</Button>
		</AlertDialog.Footer>
	</AlertDialog.Content>
</AlertDialog.Root>
