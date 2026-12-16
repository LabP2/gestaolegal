<script lang="ts">
	import { onDestroy } from 'svelte';
	import { toast } from 'svelte-sonner';
	import ProgressoBusca from './progresso-busca.svelte';
	import { AVISO_HISTORICO, buscarHistoricoDosCriados } from '#lib/utils/djen-busca.ts';

	/**
	 * Histórico completo dos processos criados por uma importação. `passo` é a
	 * etapa em curso; `painel` false esconde o painel flutuante e cala a região
	 * daqui (o diálogo do lote mostra e anuncia a etapa nele mesmo).
	 */
	let { passo = $bindable(''), painel = true }: { passo?: string; painel?: boolean } = $props();
	let anuncio = $state('');
	// Sair da tela interrompe a fila; o que faltar fica pendente para a rotina.
	const saida = new AbortController();
	let atraso: ReturnType<typeof setTimeout> | undefined;
	onDestroy(() => {
		saida.abort();
		clearTimeout(atraso);
	});

	export async function buscar(ids: number[]) {
		if (!ids.length) return;
		// Esvazia antes: a etapa repetida de uma busca anterior também é anunciada.
		anuncio = '';
		let primeira = true;
		const resumo = await buscarHistoricoDosCriados(
			ids,
			(t) => {
				passo = t;
				if (!primeira) {
					clearTimeout(atraso);
					anuncio = t;
					return;
				}
				primeira = false;
				// A 1ª etapa sai junto com o toast da importação e a mudança de foco, que o
				// leitor de tela fala primeiro e descartavam o anúncio; ela vem um pouco depois.
				atraso = setTimeout(() => {
					if (passo === t) anuncio = t;
				}, 1000);
			},
			saida.signal
		);
		clearTimeout(atraso);
		passo = '';
		if (resumo) {
			anuncio = resumo.texto;
			if (resumo.rotinaEmExecucao) toast.warning(resumo.texto);
			else toast.info(resumo.texto);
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
<!-- Sempre no DOM e o mesmo nó: região criada já com texto nem sempre é lida; cada etapa e o resultado trocam só o texto. -->
<p class="sr-only" role="status" aria-live="polite" data-historico-djen>
	{painel ? anuncio : ''}
</p>
