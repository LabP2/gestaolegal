<script lang="ts">
	import { onDestroy } from 'svelte';
	import { toast } from 'svelte-sonner';
	import ProgressoBusca from './progresso-busca.svelte';
	import { AVISO_HISTORICO, buscarHistoricoDosCriados } from '#lib/utils/djen-busca.ts';

	/**
	 * Histórico completo dos processos criados por uma importação. `passo` é a
	 * etapa em curso (painel); `anuncio` é o texto da região de status, com ritmo
	 * de fala. `painel` false esconde o painel flutuante e cala a região daqui: o
	 * diálogo do lote mostra `anuncio` na região dele.
	 */
	let {
		passo = $bindable(''),
		anuncio = $bindable(''),
		painel = true
	}: { passo?: string; anuncio?: string; painel?: boolean } = $props();

	// Ritmo dos anúncios: o leitor de tela descarta o que muda mais rápido que a fala.
	// A 1ª escrita espera o toast da importação e a mudança de foco; depois, no máximo
	// uma a cada INTERVALO, sempre a mais recente. O resumo segue a mesma fila, por
	// último, e substitui a etapa ainda não escrita: nunca é engolido por ela.
	const ATRASO_INICIAL = 1000;
	const INTERVALO = 1500;
	let ultimaEscrita = 0;
	let pendente: string | null = null;
	let timer: ReturnType<typeof setTimeout> | undefined;
	function anunciar(texto: string) {
		pendente = texto;
		clearTimeout(timer);
		timer = setTimeout(
			() => {
				if (pendente === null) return;
				anuncio = pendente;
				pendente = null;
				ultimaEscrita = Date.now();
			},
			Math.max(0, ultimaEscrita + INTERVALO - Date.now())
		);
	}

	// Sair da tela interrompe a fila; o que faltar fica pendente para a rotina.
	const saida = new AbortController();
	onDestroy(() => {
		saida.abort();
		clearTimeout(timer);
	});

	export async function buscar(ids: number[]) {
		if (!ids.length) return;
		// Esvazia antes: a etapa repetida de uma busca anterior também é anunciada.
		anuncio = '';
		ultimaEscrita = Date.now() - INTERVALO + ATRASO_INICIAL;
		const resumo = await buscarHistoricoDosCriados(
			ids,
			(t) => {
				passo = t;
				anunciar(t);
			},
			saida.signal
		);
		passo = '';
		if (!resumo) {
			pendente = null;
			clearTimeout(timer);
			return;
		}
		anunciar(resumo.texto);
		if (resumo.rotinaEmExecucao) toast.warning(resumo.texto);
		else toast.info(resumo.texto);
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
