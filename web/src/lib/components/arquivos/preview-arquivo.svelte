<script lang="ts">
	import * as Dialog from '#lib/components/ui/dialog/index.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import { apiFetch } from '#lib/api-client.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import Download from '@lucide/svelte/icons/download';
	import ExternalLink from '@lucide/svelte/icons/external-link';
	import { tipoDoArquivo } from './arquivos.ts';

	/**
	 * Pré-visualização de PDF (visualizador do navegador, em iframe) e imagem.
	 * O blob vem com o Bearer; o object URL é revogado ao fechar.
	 */
	let {
		alvo = $bindable(null),
		onBaixar
	}: {
		alvo: { nome: string; rota: string } | null;
		onBaixar: () => void;
	} = $props();

	let url = $state<string | null>(null);
	let erro = $state<string | null>(null);
	let tipo = $derived(alvo ? tipoDoArquivo(alvo.nome).preview : null);

	$effect(() => {
		const atual = alvo;
		if (!atual) return;
		let objeto: string | null = null;
		let cancelado = false;
		erro = null;
		url = null;
		apiFetch(atual.rota)
			.then(async (r) => {
				if (!r.ok) throw new Error('Não foi possível abrir o arquivo');
				const blob = await r.blob();
				if (cancelado) return;
				// O download vem como octet-stream; o tipo certo faz o iframe mostrar o PDF.
				const mime = tipoDoArquivo(atual.nome).preview === 'pdf' ? 'application/pdf' : blob.type;
				objeto = URL.createObjectURL(new Blob([blob], { type: mime }));
				url = objeto;
			})
			.catch((e) => {
				if (!cancelado) erro = mensagemDeErro(e, 'Não foi possível abrir o arquivo');
			});
		return () => {
			cancelado = true;
			if (objeto) URL.revokeObjectURL(objeto);
		};
	});
</script>

<Dialog.Root
	open={alvo !== null}
	onOpenChange={(aberto) => {
		if (!aberto) alvo = null;
	}}
>
	<Dialog.Content class="flex h-[90dvh] max-w-[calc(100%-1rem)] flex-col gap-3 sm:max-w-5xl">
		<Dialog.Header>
			<Dialog.Title class="pr-8 wrap-anywhere">{alvo?.nome}</Dialog.Title>
			<Dialog.Description class="sr-only">Pré-visualização do arquivo</Dialog.Description>
		</Dialog.Header>
		<div class="min-h-0 flex-1 overflow-auto rounded-md border bg-muted/30">
			{#if erro}
				<p class="p-6 text-center text-sm text-destructive">{erro}</p>
			{:else if !url}
				<p class="p-6 text-center text-sm text-muted-foreground">Carregando…</p>
			{:else if tipo === 'pdf'}
				<iframe src={url} title={alvo?.nome} class="h-full w-full"></iframe>
			{:else}
				<img src={url} alt={alvo?.nome} class="mx-auto max-h-full object-contain" />
			{/if}
		</div>
		<Dialog.Footer class="flex-row flex-wrap justify-end gap-2">
			{#if url}
				<!-- No celular o PDF em iframe costuma não aparecer; a nova guia resolve. -->
				<Button variant="outline" href={url} target="_blank" rel="noopener">
					<ExternalLink class="mr-2 h-4 w-4" /> Abrir em nova guia
				</Button>
			{/if}
			<Button onclick={onBaixar}><Download class="mr-2 h-4 w-4" /> Baixar</Button>
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>
