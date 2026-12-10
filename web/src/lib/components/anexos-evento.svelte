<script lang="ts">
	import { CASO_PAPEIS_ANEXAM, CASO_PAPEIS_GEREM_ANEXOS } from '#lib/types/caso.ts';
	import { soConsulta } from '#lib/stores/unidade.ts';
	import { api, apiFetch } from '#lib/api-client.ts';
	import type { ArquivoEvento } from '#lib/types/evento.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import ConfirmAction from '#lib/components/confirm-action.svelte';
	import { toast } from 'svelte-sonner';
	import { mensagemDeErro } from '#lib/utils/erros.ts';

	let {
		casoId,
		eventoId,
		arquivos,
		criadorId,
		ativo = true,
		usuario
	}: {
		casoId: number;
		eventoId: number;
		arquivos: ArquivoEvento[];
		criadorId: number | null;
		ativo?: boolean;
		usuario?: { id: number; urole: string } | null;
	} = $props();
	let removidos = $state<number[]>([]);
	const visiveis = $derived(arquivos.filter((a) => !removidos.includes(a.id)));
	const rota = $derived(`evento/${eventoId}/arquivos`);

	async function baixar(arquivo: ArquivoEvento) {
		try {
			const response = await apiFetch(`${rota}/${arquivo.id}/download`);
			if (!response.ok) throw new Error('Não foi possível baixar o anexo');
			const url = URL.createObjectURL(await response.blob());
			const link = document.createElement('a');
			link.href = url;
			link.download = arquivo.nome;
			link.click();
			URL.revokeObjectURL(url);
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Erro ao baixar anexo'));
		}
	}

	async function excluir(arquivo: ArquivoEvento) {
		try {
			await api.delete(`${rota}/${arquivo.id}`);
			removidos = [...removidos, arquivo.id];
			toast.success('Anexo excluído');
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Erro ao excluir anexo'));
		}
	}
</script>

<div class="space-y-3">
	{#each visiveis as arquivo (arquivo.id)}
		<div class="flex items-center justify-between gap-3 rounded-lg bg-muted/50 p-3">
			<div class="min-w-0 text-sm break-all">
				<span>{arquivo.nome}</span>
				{#if arquivo.indisponivel_origem}
					<p class="text-muted-foreground">Arquivo indisponível no acervo original</p>
				{/if}
			</div>
			<div class="flex shrink-0 gap-2">
				<Button
					type="button"
					variant="outline"
					size="sm"
					disabled={arquivo.indisponivel_origem}
					onclick={() => baixar(arquivo)}
				>
					Baixar
				</Button>
				{#if ativo && usuario && CASO_PAPEIS_ANEXAM.includes(usuario.urole) && (CASO_PAPEIS_GEREM_ANEXOS.includes(usuario.urole) || criadorId === usuario.id || arquivo.id_criado_por === usuario.id)}
					<ConfirmAction
						title="Excluir anexo?"
						description={`O arquivo ${arquivo.nome} será removido deste evento.`}
						confirmText="Excluir"
						onConfirm={() => excluir(arquivo)}
						bloqueio={$soConsulta}
					>
						{#snippet trigger()}Excluir{/snippet}
					</ConfirmAction>
				{/if}
			</div>
		</div>
	{:else}
		<p class="text-sm text-muted-foreground">Nenhum anexo.</p>
	{/each}
</div>
