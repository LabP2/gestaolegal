<script lang="ts">
	import { onDestroy } from 'svelte';
	import { toast } from 'svelte-sonner';
	import ProgressoBusca from './progresso-busca.svelte';
	import { AVISO_HISTORICO, buscarHistoricoDosCriados } from '#lib/utils/djen-busca.ts';

	/**
	 * Histórico completo dos processos criados por uma importação. `passo` é a
	 * etapa em curso; `painel` false esconde o painel flutuante (o diálogo do
	 * lote mostra a etapa nele mesmo).
	 */
	let { passo = $bindable(''), painel = true }: { passo?: string; painel?: boolean } = $props();
	let anuncio = $state('');
	// Sair da tela interrompe a fila; o que faltar fica pendente para a rotina.
	const saida = new AbortController();
	onDestroy(() => saida.abort());

	export async function buscar(ids: number[]) {
		const resumo = await buscarHistoricoDosCriados(ids, (t) => (passo = anuncio = t), saida.signal);
		passo = '';
		if (resumo) {
			anuncio = resumo;
			toast.info(resumo);
		}
	}
</script>

<svelte:window
	onbeforeunload={(evento) => {
		if (passo) {
			evento.preventDefault();
			evento.returnValue = '';
		}
	}}
/>

{#if passo && painel}<ProgressoBusca
		detalhe={passo}
		aviso={AVISO_HISTORICO}
		anunciar={false}
	/>{/if}
<!-- Sempre no DOM: região criada já com texto nem sempre é lida; assim cada etapa e o resultado são anunciados. -->
<p class="sr-only" role="status" aria-live="polite">{anuncio}</p>
