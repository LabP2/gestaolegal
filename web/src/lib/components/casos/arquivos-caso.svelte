<script lang="ts">
	import { soConsulta } from '#lib/stores/unidade.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { nomeOriginalArquivo } from '#lib/utils/arquivos.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import * as Card from '#lib/components/ui/card/index.ts';
	import { FileText, Download, Upload, Trash2 } from '@lucide/svelte';
	import RefreshCw from '@lucide/svelte/icons/refresh-cw';
	import { toast } from 'svelte-sonner';
	import { api, apiFetch } from '#lib/api-client.ts';
	import { ApiException } from '#lib/types/index.ts';
	import type { ArquivoCaso } from '#lib/types/caso.ts';

	/**
	 * Painel de arquivos do caso. Fica montado o tempo todo (os inputs de upload e
	 * substituição não podem sumir no meio do envio); `visivel` só mostra o painel.
	 */
	let {
		arquivos,
		casoId,
		podeAnexar,
		podeGerirAnexos,
		visivel = true,
		onArquivosChange
	}: {
		arquivos: ArquivoCaso[];
		casoId: number;
		podeAnexar: boolean;
		podeGerirAnexos: boolean;
		visivel?: boolean;
		onArquivosChange?: (lista: ArquivoCaso[]) => void;
	} = $props();

	let fileInput: HTMLInputElement;
	let replaceInput: HTMLInputElement;
	let isUploading = $state(false);
	// Anexo cuja substituição está em andamento (equivale ao "editar arquivo" da v2).
	let replacingId = $state<number | null>(null);

	// Cópia local da lista; o pai recebe cada mudança (contador da aba).
	let lista = $derived(arquivos);

	function atualizar(nova: ArquivoCaso[]) {
		lista = nova;
		onArquivosChange?.(nova);
	}

	async function handleFileUpload() {
		const file = fileInput.files?.[0];
		if (!file) return;

		isUploading = true;
		const formData = new FormData();
		formData.append('arquivo', file);

		try {
			const newArquivo = await api.post<any>(`caso/${casoId}/arquivos`, formData, {
				headers: {}
			});

			atualizar([...lista, newArquivo]);
			toast.success('Arquivo enviado com sucesso');
			fileInput.value = '';
		} catch (err) {
			if (err instanceof ApiException) {
				toast.error(err.message);
			} else {
				toast.error('Erro ao enviar arquivo');
				console.error(err);
			}
		} finally {
			isUploading = false;
		}
	}

	function startReplace(arquivoId: number) {
		replacingId = arquivoId;
		replaceInput?.click();
	}

	async function handleFileReplace() {
		const file = replaceInput.files?.[0];
		const arquivoId = replacingId;
		if (!file || arquivoId === null) return;

		isUploading = true;
		const formData = new FormData();
		formData.append('arquivo', file);

		try {
			const atualizado = await api.put<any>(`caso/${casoId}/arquivos/${arquivoId}`, formData, {
				headers: {}
			});
			atualizar(lista.map((a) => (a.id === arquivoId ? atualizado : a)));
			toast.success('Arquivo substituído com sucesso');
		} catch (err) {
			if (err instanceof ApiException) toast.error(err.message);
			else toast.error('Erro ao substituir arquivo');
		} finally {
			isUploading = false;
			replacingId = null;
			replaceInput.value = '';
		}
	}

	async function handleDownload(arquivo: any) {
		try {
			const response = await apiFetch(`caso/${casoId}/arquivos/${arquivo.id}/download`);

			if (!response.ok) {
				throw new Error('Erro ao baixar arquivo');
			}

			const blob = await response.blob();
			const url = window.URL.createObjectURL(blob);
			const a = document.createElement('a');
			a.href = url;
			a.download = nomeOriginalArquivo(arquivo.link_arquivo);
			document.body.appendChild(a);
			a.click();
			window.URL.revokeObjectURL(url);
			document.body.removeChild(a);
		} catch (error) {
			toast.error(mensagemDeErro(error, 'Erro ao baixar arquivo'));
			console.error(error);
		}
	}

	async function handleDelete(arquivoId: number) {
		if (!confirm('Tem certeza que deseja deletar este arquivo?')) return;

		try {
			await api.delete(`caso/${casoId}/arquivos/${arquivoId}`);
			atualizar(lista.filter((a) => a.id !== arquivoId));
			toast.success('Arquivo deletado com sucesso');
		} catch (err) {
			if (err instanceof ApiException) {
				toast.error(err.message);
			} else {
				toast.error('Erro ao deletar arquivo');
				console.error(err);
			}
		}
	}
</script>

{#if visivel}
	<Card.Root>
		<Card.Header>
			<Card.Title class="flex flex-wrap items-center justify-between gap-2">
				<span>Arquivos</span>
				{#if podeAnexar}
					<Button
						variant="default"
						size="sm"
						onclick={() => fileInput?.click()}
						disabled={isUploading}
						{...$soConsulta}
					>
						<Upload class="mr-2 h-4 w-4" />
						{isUploading ? 'Enviando...' : 'Upload'}
					</Button>
				{/if}
			</Card.Title>
		</Card.Header>
		<Card.Content>
			<div class="space-y-2">
				{#if lista.length === 0}
					<div class="py-8 text-center text-muted-foreground">
						<p>Nenhum arquivo anexado a este caso.</p>
					</div>
				{:else}
					{#each lista as arquivo (arquivo.id)}
						<div class="flex items-center justify-between gap-2 rounded-lg bg-muted/50 p-3">
							<div class="flex min-w-0 items-center gap-2">
								<FileText class="h-5 w-5 shrink-0" />
								<div class="min-w-0 text-sm">
									<span class="break-all">{nomeOriginalArquivo(arquivo.link_arquivo)}</span>
									{#if arquivo.indisponivel_origem}
										<p class="text-muted-foreground">Arquivo indisponível no acervo original</p>
									{/if}
								</div>
							</div>
							<div class="flex shrink-0 gap-1">
								<Button
									variant="ghost"
									size="sm"
									disabled={arquivo.indisponivel_origem}
									onclick={() => handleDownload(arquivo)}
									title="Baixar"
								>
									<Download class="h-4 w-4" />
								</Button>
								{#if podeGerirAnexos}
									<Button
										variant="ghost"
										size="sm"
										onclick={() => startReplace(arquivo.id)}
										disabled={isUploading}
										title="Substituir arquivo"
										{...$soConsulta}
									>
										<RefreshCw class="h-4 w-4" />
									</Button>
									<Button
										variant="ghost"
										size="sm"
										onclick={() => handleDelete(arquivo.id)}
										title="Excluir arquivo"
										{...$soConsulta}
									>
										<Trash2 class="h-4 w-4 text-destructive" />
									</Button>
								{/if}
							</div>
						</div>
					{/each}
				{/if}
			</div>
		</Card.Content>
	</Card.Root>
{/if}

<input type="file" bind:this={fileInput} onchange={handleFileUpload} class="hidden" />
<input
	type="file"
	accept="application/pdf"
	bind:this={replaceInput}
	onchange={handleFileReplace}
	class="hidden"
/>
