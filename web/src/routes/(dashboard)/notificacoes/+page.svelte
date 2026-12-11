<script lang="ts">
	import { goto, invalidate } from '$app/navigation';
	import { page } from '$app/state';
	import { toast } from 'svelte-sonner';
	import Bell from '@lucide/svelte/icons/bell';
	import CheckCheck from '@lucide/svelte/icons/check-check';
	import ExternalLink from '@lucide/svelte/icons/external-link';
	import Archive from '@lucide/svelte/icons/archive';
	import ArchiveRestore from '@lucide/svelte/icons/archive-restore';
	import { api } from '#lib/api-client.ts';
	import NotificacaoItem from '#lib/components/notificacao-item.svelte';
	import { Badge } from '#lib/components/ui/badge/index.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import { abrirNotificacao, atualizarContador, marcarTodasLidas } from '#lib/notificacoes.ts';
	import { destinoDaNotificacao, type Notificacao } from '#lib/types/index.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const { notificacoes, arquivadas } = $derived(data);

	const totalPaginas = $derived(Math.max(1, Math.ceil(notificacoes.total / notificacoes.per_page)));

	const FILTROS = [
		{ valor: 'nao', label: 'Ativas' },
		{ valor: 'sim', label: 'Arquivadas' },
		{ valor: 'todas', label: 'Todas' }
	] as const;

	const tipoLabel: Record<string, string> = {
		caso: 'Caso',
		evento: 'Evento',
		lembrete: 'Lembrete',
		plantao: 'Plantão'
	};

	async function marcarTodas() {
		if (await marcarTodasLidas()) await invalidate('app:notificacoes');
	}

	async function arquivarNotificacao(n: Notificacao, arquivar = true) {
		try {
			await api.patch(`notificacao/${n.id}/arquivada`, { arquivar });
			await invalidate('app:notificacoes');
			await atualizarContador();
			toast.success(arquivar ? 'Notificação arquivada' : 'Notificação desarquivada');
		} catch (err) {
			toast.error(mensagemDeErro(err, arquivar ? 'Erro ao arquivar' : 'Erro ao desarquivar'));
		}
	}

	async function arquivarLidas() {
		try {
			const d = await api.patch<{ total: number }>('notificacao/arquivadas');
			await invalidate('app:notificacoes');
			await atualizarContador();
			toast.success(
				d.total === 1 ? '1 notificação arquivada' : `${d.total} notificações arquivadas`
			);
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Erro ao arquivar as notificações lidas'));
		}
	}

	function irParaFiltro(valor: string) {
		const params = new URLSearchParams(page.url.search);
		if (valor === 'nao') params.delete('arquivadas');
		else params.set('arquivadas', valor);
		// Troca de visão sempre volta para a primeira página.
		params.delete('page');
		const query = params.toString();
		goto(query ? `/notificacoes?${query}` : '/notificacoes');
	}

	function irParaPagina(p: number) {
		const params = new URLSearchParams(page.url.search);
		params.set('page', String(p));
		goto(`/notificacoes?${params.toString()}`);
	}
</script>

<div class="w-full min-w-0 space-y-6">
	<div class="flex flex-wrap items-center justify-between gap-4">
		<div>
			<h1 class="text-3xl font-bold tracking-tight">Notificações</h1>
			<p class="mt-2 text-muted-foreground">
				Avisos de casos, eventos, lembretes e abertura do plantão em que você foi incluído.
			</p>
		</div>
		<div class="flex flex-wrap gap-2">
			{#if notificacoes.items.some((n) => !n.lida)}
				<Button variant="outline" onclick={marcarTodas}>
					<CheckCheck class="mr-2 h-4 w-4" /> Marcar todas como lidas
				</Button>
			{/if}
			{#if arquivadas !== 'sim' && notificacoes.items.some((n) => n.lida && !n.data_arquivamento)}
				<Button variant="outline" onclick={arquivarLidas}>
					<Archive class="mr-2 h-4 w-4" /> Arquivar lidas
				</Button>
			{/if}
		</div>
	</div>

	<div class="flex flex-wrap gap-2">
		{#each FILTROS as filtro (filtro.valor)}
			<Button
				variant={arquivadas === filtro.valor ? 'default' : 'outline'}
				size="sm"
				onclick={() => irParaFiltro(filtro.valor)}
			>
				{filtro.label}
			</Button>
		{/each}
	</div>

	{#if notificacoes.items.length === 0}
		<div class="flex flex-col items-center gap-2 rounded-lg border bg-card p-10 text-center">
			<Bell class="h-8 w-8 text-muted-foreground" />
			<p class="text-muted-foreground">
				{arquivadas === 'sim'
					? 'Você não tem notificações arquivadas.'
					: 'Você não tem notificações.'}
			</p>
		</div>
	{:else}
		<ul class="divide-y rounded-lg border bg-card">
			{#each notificacoes.items as n (n.id)}
				{@const destino = destinoDaNotificacao(n)}
				<NotificacaoItem {n} onalterada={() => invalidate('app:notificacoes')}>
					{#if n.tipo}
						<Badge variant="outline">{tipoLabel[n.tipo] ?? n.tipo}</Badge>
					{/if}
					{#if destino}
						<Button variant="ghost" size="sm" onclick={() => abrirNotificacao(n)}>
							<ExternalLink class="mr-1 h-4 w-4" /> Abrir
						</Button>
					{/if}
					{#if n.data_arquivamento}
						<Button
							variant="ghost"
							size="sm"
							title="Desarquivar"
							onclick={() => arquivarNotificacao(n, false)}
						>
							<ArchiveRestore class="mr-1 h-4 w-4" /> Desarquivar
						</Button>
					{:else}
						<Button
							variant="ghost"
							size="sm"
							title="Arquivar"
							onclick={() => arquivarNotificacao(n)}
						>
							<Archive class="h-4 w-4" />
							<span class="sr-only">Arquivar</span>
						</Button>
					{/if}
				</NotificacaoItem>
			{/each}
		</ul>

		{#if totalPaginas > 1}
			<div class="flex items-center justify-between text-sm text-muted-foreground">
				<span>
					Página {notificacoes.page} de {totalPaginas} · {notificacoes.total} notificações
				</span>
				<div class="flex gap-2">
					<Button
						variant="outline"
						size="sm"
						disabled={notificacoes.page <= 1}
						onclick={() => irParaPagina(notificacoes.page - 1)}
					>
						Anterior
					</Button>
					<Button
						variant="outline"
						size="sm"
						disabled={notificacoes.page >= totalPaginas}
						onclick={() => irParaPagina(notificacoes.page + 1)}
					>
						Próxima
					</Button>
				</div>
			</div>
		{/if}
	{/if}
</div>
