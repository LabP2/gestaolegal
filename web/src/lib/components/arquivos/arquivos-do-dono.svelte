<script lang="ts">
	import { page } from '$app/state';
	import { api } from '#lib/api-client.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { ANEXO_PAPEIS_ANEXAM, ANEXO_PAPEIS_GEREM, type Anexo } from '#lib/types/anexo.ts';
	import Navegador from './navegador-arquivos.svelte';
	import { Button } from '#lib/components/ui/button/index.ts';
	let {
		base,
		visivel,
		rotulo = 'Arquivos',
		arvoreInicial = false
	}: { base: string; visivel: boolean; rotulo?: string; arvoreInicial?: boolean } = $props();
	let arquivos = $state<Anexo[]>([]);
	let carregado = $state(false);
	let erro = $state('');
	let tentativa = $state(0);
	const papel = $derived((page.data as { me?: { urole?: string } }).me?.urole ?? '');
	$effect(() => {
		const origem = base;
		tentativa;
		let cancelado = false;
		carregado = false;
		erro = '';
		if (arvoreInicial) {
			arquivos = [];
			carregado = true;
			return () => {
				cancelado = true;
			};
		}
		api
			.get<{ arquivos: Anexo[] }>(`${origem}/arquivos`)
			.then((dados) => {
				if (!cancelado) {
					arquivos = dados.arquivos;
					carregado = true;
				}
			})
			.catch((e) => {
				if (!cancelado) erro = mensagemDeErro(e, 'Erro ao carregar arquivos');
			});
		return () => {
			cancelado = true;
		};
	});
</script>

{#if carregado}
	<Navegador
		{arquivos}
		baseInicial={base}
		rotuloInicial={rotulo}
		{visivel}
		{arvoreInicial}
		podeAnexar={ANEXO_PAPEIS_ANEXAM.includes(papel)}
		podeGerirAnexos={ANEXO_PAPEIS_GEREM.includes(papel)}
		onArquivosChange={(lista) => (arquivos = lista)}
	/>
{:else if visivel}
	{#if erro}<p role="alert">{erro}</p>
		<Button variant="outline" onclick={() => tentativa++}>Tentar novamente</Button>
	{:else}<p role="status">Carregando arquivos…</p>{/if}
{/if}
