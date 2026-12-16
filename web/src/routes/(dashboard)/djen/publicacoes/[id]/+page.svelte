<script lang="ts">
	import { soConsulta } from '#lib/stores/unidade.ts';
	import VincularPublicacao from '#lib/components/djen/vincular-publicacao.svelte';
	import { refreshAll } from '$app/navigation';
	import ConfirmAction from '#lib/components/confirm-action.svelte';
	import { DICA_DESCARTAR } from '#lib/components/djen/dica-acao.svelte';
	import { api } from '#lib/api-client.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { toast } from 'svelte-sonner';
	import DetalhePublicacao from '#lib/components/djen/detalhe-publicacao.svelte';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const publicacao = $derived(data.publicacao);

	async function descartar() {
		try {
			await api.post(`djen/publicacoes/${publicacao.id}/descartar`);
			toast.success('Publicação descartada');
			await refreshAll();
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível descartar a publicação.'));
		}
	}
</script>

<DetalhePublicacao
	{publicacao}
	voltar={publicacao.situacao === 'pendente' && publicacao.pode_vincular
		? '/djen?situacao=pendente'
		: '/djen'}
>
	{#snippet acoes()}
		{#if publicacao.pode_vincular && publicacao.situacao !== 'vinculada'}
			<VincularPublicacao {publicacao} onVinculada={() => refreshAll()} />
		{/if}
		{#if publicacao.pode_vincular && publicacao.situacao === 'pendente'}
			<ConfirmAction
				title="Descartar esta publicação?"
				description="A publicação será descartada e permanecerá no acervo. O descarte conta como “não interessa” no próximo treino da sugestão de relevância."
				confirmText="Descartar"
				cancelText="Voltar"
				triggerText="Descartar"
				dica={DICA_DESCARTAR}
				buttonSize="default"
				onConfirm={descartar}
				bloqueio={$soConsulta}
			/>
		{/if}
	{/snippet}
</DetalhePublicacao>
