<script lang="ts">
	import { tick, type Snippet } from 'svelte';
	import { toast } from 'svelte-sonner';
	import Pencil from '@lucide/svelte/icons/pencil';
	import * as Card from '#lib/components/ui/card/index.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import EditorRico from '#lib/components/editor-rico.svelte';
	import { mensagemDeErro } from '#lib/utils/erros.ts';

	// Com `onSalvar`, o lápis abre o editor no próprio card (quem não pode editar não recebe `onSalvar`).
	let {
		texto,
		class: className = '',
		onSalvar,
		validar,
		children
	}: {
		texto?: string | null;
		class?: string;
		onSalvar?: (html: string) => Promise<unknown>;
		/** Mensagem de erro, ou null quando o texto pode ser salvo. */
		validar?: (html: string) => string | null;
		children?: Snippet;
	} = $props();

	let editando = $state(false);
	let salvando = $state(false);
	let rascunho = $state('');
	let lapis = $state<HTMLElement | null>(null);

	async function fechar() {
		editando = false;
		await tick();
		lapis?.focus();
	}

	function abrir() {
		rascunho = texto ?? '';
		editando = true;
	}

	async function salvar() {
		if (!onSalvar) return;
		const erro = validar?.(rascunho);
		if (erro) {
			toast.error(erro);
			return;
		}
		salvando = true;
		try {
			await onSalvar(rascunho);
			await fechar();
			toast.success('Descrição atualizada');
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível salvar a descrição'));
		} finally {
			salvando = false;
		}
	}
</script>

<Card.Root class="min-w-0 {className}">
	<Card.Header class="flex flex-row items-center justify-between gap-2">
		<Card.Title>Descrição</Card.Title>
		{#if onSalvar && !editando}
			<Button
				variant="ghost"
				size="icon"
				class="size-8"
				bind:ref={lapis}
				aria-label="Editar descrição"
				title="Editar descrição"
				onclick={abrir}
			>
				<Pencil aria-hidden="true" />
			</Button>
		{/if}
	</Card.Header>
	<Card.Content class="space-y-4">
		{#if editando}
			<EditorRico bind:value={rascunho} label="Descrição" autofocus />
			<div class="flex justify-end gap-2">
				<Button variant="outline" onclick={fechar} disabled={salvando}>Cancelar</Button>
				<Button onclick={salvar} disabled={salvando}>
					{salvando ? 'Salvando…' : 'Salvar'}
				</Button>
			</div>
		{:else if texto}
			<!-- HTML já limpo pela API (gestaolegal/utils/texto_rico.py). -->
			<div class="texto-rico">{@html texto}</div>
		{:else}
			<p class="text-sm text-muted-foreground">Sem descrição informada.</p>
		{/if}
		{@render children?.()}
	</Card.Content>
</Card.Root>
