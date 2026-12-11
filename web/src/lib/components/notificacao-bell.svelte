<script lang="ts">
	import { afterNavigate } from '$app/navigation';
	import { onMount } from 'svelte';
	import { Tabs } from 'bits-ui';
	import Bell from '@lucide/svelte/icons/bell';
	import CheckCheck from '@lucide/svelte/icons/check-check';
	import NotificacaoItem from '#lib/components/notificacao-item.svelte';
	import { Button } from '#lib/components/ui/button/index.ts';
	import * as Sheet from '#lib/components/ui/sheet/index.ts';
	import {
		abrirNotificacao,
		atualizarContador,
		listarPorLeitura,
		marcarTodasLidas
	} from '#lib/notificacoes.ts';
	import { naoLidas } from '#lib/stores/notificacoes.ts';
	import type { Notificacao } from '#lib/types/index.ts';

	const INTERVALO_MS = 60_000;
	const ABAS = [
		{ valor: 'nao', label: 'Não lidas', vazia: 'Nenhuma notificação não lida.' },
		{ valor: 'sim', label: 'Lidas', vazia: 'Nenhuma notificação lida.' }
	] as const;

	let aberto = $state(false);
	let aba = $state<'nao' | 'sim'>('nao');
	// null = carregando.
	let listas = $state<Record<'nao' | 'sim', Notificacao[] | null>>({ nao: null, sim: null });
	let erro = $state(false);

	onMount(() => {
		atualizarContador();
		const timer = setInterval(atualizarContador, INTERVALO_MS);
		return () => clearInterval(timer);
	});

	afterNavigate(({ shallow, type }) => {
		if (shallow && type === 'goto') return;

		atualizarContador();
	});

	async function carregar() {
		try {
			const [nao, sim] = await Promise.all([listarPorLeitura(false), listarPorLeitura(true)]);
			listas = { nao, sim };
			erro = false;
		} catch {
			erro = true;
		}
	}

	function aoAbrir(v: boolean) {
		if (!v) return;
		aba = 'nao';
		listas = { nao: null, sim: null };
		carregar();
	}

	async function abrir(n: Notificacao) {
		aberto = false;
		await abrirNotificacao(n);
	}

	async function marcarTodas() {
		if (await marcarTodasLidas()) await carregar();
	}
</script>

<Sheet.Root bind:open={aberto} onOpenChange={aoAbrir}>
	<Sheet.Trigger>
		{#snippet child({ props })}
			<Button
				{...props}
				variant="ghost"
				size="icon"
				class="relative"
				title={$naoLidas > 0 ? `${$naoLidas} notificação(ões) não lida(s)` : 'Notificações'}
				aria-label="Notificações"
			>
				<Bell class="h-5 w-5" />
				{#if $naoLidas > 0}
					<span
						class="absolute -top-0.5 -right-0.5 flex h-5 min-w-5 items-center justify-center rounded-full bg-destructive px-1 text-[11px] font-semibold text-white"
					>
						{$naoLidas > 99 ? '99+' : $naoLidas}
					</span>
				{/if}
			</Button>
		{/snippet}
	</Sheet.Trigger>
	<Sheet.Content class="w-full gap-0 sm:max-w-md">
		<Sheet.Header class="border-b pr-12">
			<Sheet.Title>Notificações</Sheet.Title>
			<Sheet.Description class="sr-only">
				As notificações mais recentes, separadas em não lidas e lidas.
			</Sheet.Description>
			{#if listas.nao?.length}
				<Button variant="outline" size="sm" class="self-start" onclick={marcarTodas}>
					<CheckCheck class="mr-2 h-4 w-4" /> Marcar todas como lidas
				</Button>
			{/if}
		</Sheet.Header>
		<Tabs.Root bind:value={aba} class="flex min-h-0 flex-1 flex-col">
			<Tabs.List class="flex border-b px-4">
				{#each ABAS as a (a.valor)}
					<Tabs.Trigger
						value={a.valor}
						class="-mb-px border-b-2 border-transparent px-3 py-2 text-sm text-muted-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden data-[state=active]:border-primary data-[state=active]:font-semibold data-[state=active]:text-foreground"
					>
						{a.label}
					</Tabs.Trigger>
				{/each}
			</Tabs.List>
			{#each ABAS as a (a.valor)}
				{@const lista = listas[a.valor]}
				<Tabs.Content value={a.valor} class="min-h-0 flex-1 overflow-y-auto">
					{#if erro}
						<p class="p-6 text-center text-sm text-muted-foreground">
							Não foi possível carregar as notificações.
						</p>
					{:else if lista === null}
						<p class="p-6 text-center text-sm text-muted-foreground">Carregando…</p>
					{:else if lista.length === 0}
						<p class="p-6 text-center text-sm text-muted-foreground">{a.vazia}</p>
					{:else}
						<ul class="divide-y">
							{#each lista as n (n.id)}
								<NotificacaoItem {n} onabrir={() => abrir(n)} onalterada={carregar} />
							{/each}
						</ul>
					{/if}
				</Tabs.Content>
			{/each}
		</Tabs.Root>
		<Sheet.Footer class="border-t">
			<Button variant="link" href="/notificacoes" onclick={() => (aberto = false)}>
				Ver todas
			</Button>
		</Sheet.Footer>
	</Sheet.Content>
</Sheet.Root>
