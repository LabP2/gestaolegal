<script lang="ts">
	import type { Snippet } from 'svelte';
	import { Button, type ButtonVariant } from '#lib/components/ui/button/index.ts';
	import { voltar } from '#lib/navegacao.ts';

	// Voltar/Cancelar de todo o sistema: tela anterior do app; sem ela, `padrao`.
	// `href` fica com o padrão: nova aba e clique do meio abrem a listagem.
	let {
		padrao,
		variant = 'outline',
		onclick,
		children
	}: {
		padrao: string;
		variant?: ButtonVariant;
		onclick?: (event: MouseEvent) => void;
		children?: Snippet;
	} = $props();

	function aoClicar(event: MouseEvent) {
		onclick?.(event);
		const outraAba = event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey;
		if (event.defaultPrevented || outraAba) return;
		event.preventDefault();
		voltar(padrao);
	}
</script>

<Button {variant} href={padrao} onclick={aoClicar}>
	{#if children}{@render children()}{:else}Voltar{/if}
</Button>
