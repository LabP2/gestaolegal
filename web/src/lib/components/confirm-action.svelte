<script lang="ts">
	import * as AlertDialog from '#lib/components/ui/alert-dialog/index.js';
	import { Button } from '#lib/components/ui/button/index.ts';
	import type { Snippet } from 'svelte';
	import DicaAcao from './djen/dica-acao.svelte';
	import { buttonVariants, type ButtonSize, type ButtonVariant } from './ui/button';

	let {
		title = 'Você tem certeza??',
		description = 'Por favor, confirme que deseja realizar esta ação.',
		confirmText = 'Confirmar',
		cancelText = 'Cancelar',
		onConfirm,
		triggerText,
		buttonVariant = 'destructive',
		buttonSize = 'sm',
		trigger,
		triggerClass,
		bloqueio = {},
		dica
	}: {
		title?: string;
		description?: string;
		confirmText?: string;
		cancelText?: string;
		triggerText?: string;
		onConfirm: () => void | Promise<void>;
		buttonVariant?: ButtonVariant;
		buttonSize?: ButtonSize;
		trigger?: Snippet;
		triggerClass?: string;
		// Desativa o botão que abre a confirmação e diz por quê (`$soConsulta`).
		bloqueio?: { disabled?: boolean; title?: string };
		/** Explicação da ação: tooltip acessível no botão que abre e no que confirma. */
		dica?: string;
	} = $props();

	let open = $state(false);

	async function handleConfirm() {
		await onConfirm();
		open = false;
	}
</script>

{#snippet gatilho(extra: Record<string, unknown>)}
	<AlertDialog.Trigger
		{...extra}
		type="button"
		class={triggerClass || buttonVariants({ variant: buttonVariant, size: buttonSize })}
		{...bloqueio}
	>
		{#if trigger}
			{@render trigger()}
		{:else}
			{triggerText}
		{/if}
	</AlertDialog.Trigger>
{/snippet}
{#snippet confirmar(extra: Record<string, unknown>)}
	<Button
		{...extra}
		type="button"
		variant={buttonVariant}
		size={buttonSize}
		onclick={handleConfirm}
	>
		{confirmText}
	</Button>
{/snippet}

<AlertDialog.Root bind:open>
	{#if dica}<DicaAcao texto={dica} children={gatilho} />{:else}{@render gatilho({})}{/if}
	<AlertDialog.Content>
		<AlertDialog.Header>
			<AlertDialog.Title>{title}</AlertDialog.Title>
			<AlertDialog.Description>
				{description}
			</AlertDialog.Description>
		</AlertDialog.Header>
		<AlertDialog.Footer>
			<AlertDialog.Cancel>{cancelText}</AlertDialog.Cancel>
			{#if dica}<DicaAcao texto={dica} children={confirmar} />{:else}{@render confirmar({})}{/if}
		</AlertDialog.Footer>
	</AlertDialog.Content>
</AlertDialog.Root>
