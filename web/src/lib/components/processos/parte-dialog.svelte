<script lang="ts">
	import * as Dialog from '#lib/components/ui/dialog/index.ts';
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
		onSalvo
	}: { idParte: number | null; open?: boolean; onSalvo?: () => void | Promise<void> } = $props();

	const TIPOS = Object.entries(TIPO_PARTE_LABEL) as [TipoParte, string][];

	let parte = $state<Parte | null>(null);
	let form = $state({ tipo: 'fisica' as TipoParte, nome: '', cpf: '', cnpj: '', obs: '' });
	let salvando = $state(false);

	$effect(() => {
		if (open && idParte !== null) carregar(idParte);
	});

	async function carregar(id: number) {
		parte = null;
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
	<Dialog.Content class="sm:max-w-lg">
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
		{/if}
	</Dialog.Content>
</Dialog.Root>
