<script lang="ts">
	import type { Snippet } from 'svelte';
	import Mail from '@lucide/svelte/icons/mail';
	import MailOpen from '@lucide/svelte/icons/mail-open';
	import { marcarLeitura } from '#lib/notificacoes.ts';
	import type { Notificacao } from '#lib/types/index.ts';
	import { formatDateTime } from '#lib/utils/date.ts';

	let {
		n,
		onabrir,
		onalterada,
		children
	}: {
		n: Notificacao;
		/** Com ele, o título e o texto viram um botão que abre a notificação. */
		onabrir?: () => void;
		/** Chamado depois que o envelope troca lida/não lida. */
		onalterada?: () => void;
		/** Ações extras à direita (a página põe tipo, abrir e arquivar). */
		children?: Snippet;
	} = $props();

	async function alternar() {
		if (await marcarLeitura(n, !n.lida)) onalterada?.();
	}
</script>

{#snippet conteudo()}
	<span class="sr-only">{n.lida ? 'Lida.' : 'Não lida.'}</span>
	<span class="block {n.lida ? '' : 'font-semibold'}">{n.acao}</span>
	{#if n.detalhe}
		<span class="block text-sm text-foreground/80">{n.detalhe}</span>
	{/if}
	<span class="block text-sm text-muted-foreground">
		{n.executor ?? 'Sistema'} · {formatDateTime(n.data_criacao ?? n.data)}
		{#if n.id_usu_notificar === null}
			· aviso geral
		{/if}
	</span>
{/snippet}

<li
	class="group flex flex-wrap items-center gap-3 p-4 {n.lida ? '' : 'bg-primary/5'}"
	data-testid="notificacao"
>
	<!-- Envelope aberto = lida; fechado, em destaque = não lida. Ao passar o mouse
	     (ou com o foco na linha), mostra o da ação: aberto para ler, fechado para desler. -->
	<button
		type="button"
		class="mt-0.5 shrink-0 self-start rounded-sm focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
		title={n.lida ? 'Marcar como não lida' : 'Marcar como lida'}
		aria-label={n.lida ? 'Marcar como não lida' : 'Marcar como lida'}
		onclick={alternar}
	>
		<span class="group-focus-within:hidden group-hover:hidden">
			{#if n.lida}
				<MailOpen class="h-5 w-5 text-muted-foreground" />
			{:else}
				<Mail class="h-5 w-5 text-primary" />
			{/if}
		</span>
		<span class="hidden group-focus-within:inline group-hover:inline">
			{#if n.lida}
				<Mail class="h-5 w-5 text-primary" />
			{:else}
				<MailOpen class="h-5 w-5 text-muted-foreground" />
			{/if}
		</span>
	</button>
	{#if onabrir}
		<button
			type="button"
			class="min-w-0 flex-1 rounded-sm text-left focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
			onclick={onabrir}
		>
			{@render conteudo()}
		</button>
	{:else}
		<p class="min-w-0 flex-1">{@render conteudo()}</p>
	{/if}
	{@render children?.()}
</li>
