<script lang="ts">
	import { soConsulta } from '#lib/stores/unidade.ts';
	import { formatarCnj } from '#lib/utils/cnj.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import * as Card from '#lib/components/ui/card/index.ts';
	import { Badge } from '#lib/components/ui/badge/index.ts';
	import ParteDialog from '#lib/components/processos/parte-dialog.svelte';
	import ParteAuditoria from '#lib/components/processos/parte-auditoria.svelte';
	import { refreshAll } from '$app/navigation';
	import { LADO_PARTE_LABEL, POLO_PARTE_LABEL, TIPO_PARTE_LABEL } from '#lib/types/index.ts';
	import Pencil from '@lucide/svelte/icons/pencil';
	import ArrowLeft from '@lucide/svelte/icons/arrow-left';
	import type { PageProps } from './$types';

	// Ficha da parte (docs/plano-tela-partes.md, §4). A edição é o mesmo
	// diálogo da tela do processo; processos de fora só aparecem como contagem.
	let { data }: PageProps = $props();
	const { parte, vinculos, me } = $derived(data);
	let editando = $state(false);

	function documento(d: string | null): string | null {
		if (!d) return null;
		if (d.length === 11) return `${d.slice(0, 3)}.${d.slice(3, 6)}.${d.slice(6, 9)}-${d.slice(9)}`;
		if (d.length === 14)
			return `${d.slice(0, 2)}.${d.slice(2, 5)}.${d.slice(5, 8)}/${d.slice(8, 12)}-${d.slice(12)}`;
		return d;
	}
	const doc = $derived(documento(parte.cpf ?? parte.cnpj));
</script>

<div class="space-y-6">
	<div class="flex flex-wrap items-start justify-between gap-4">
		<div>
			<Button variant="ghost" size="sm" href="/processos/partes" class="mb-2 -ml-2">
				<ArrowLeft class="mr-1 h-4 w-4" /> Partes
			</Button>
			<h1 class="text-3xl font-bold tracking-tight">{parte.nome}</h1>
			<div class="mt-2 flex flex-wrap gap-2">
				<Badge variant="secondary">{TIPO_PARTE_LABEL[parte.tipo]}</Badge>
				{#if parte.id_atendido}
					<Badge variant="secondary">Atendido</Badge>
				{:else}
					<Badge variant="outline">Avulsa</Badge>
				{/if}
				{#if parte.sem_triagem}<Badge variant="outline">Sem triagem</Badge>{/if}
			</div>
		</div>
		<!-- "Todas as unidades" é só consulta: o botão some, em vez de ficar desativado. -->
		{#if parte.pode_editar && !$soConsulta.disabled}
			<Button onclick={() => (editando = true)}>
				<Pencil class="mr-2 h-4 w-4" />
				Editar parte
			</Button>
		{/if}
	</div>

	<div class="grid gap-6 md:grid-cols-2">
		<Card.Root>
			<Card.Header><Card.Title>Dados</Card.Title></Card.Header>
			<Card.Content class="space-y-2 text-sm">
				<p>
					<span class="text-muted-foreground">CPF/CNPJ:</span>
					{#if doc}
						<span class="font-mono">{doc}</span>
					{:else if parte.pode_editar}
						não informado
					{:else}
						<span class="text-muted-foreground">visível só para quem pode editar a parte</span>
					{/if}
				</p>
				{#if parte.id_atendido}
					<p>
						<span class="text-muted-foreground">Atendido:</span>
						{#if parte.ficha_visivel}
							<a href="/plantao/atendidos-assistidos/{parte.id_atendido}" class="hover:underline">
								abrir ficha
							</a>
						{:else}
							de outra unidade
						{/if}
					</p>
				{/if}
				{#if parte.obs}
					<p class="whitespace-pre-wrap">
						<span class="text-muted-foreground">Observações:</span>
						{parte.obs}
					</p>
				{/if}
			</Card.Content>
		</Card.Root>

		<Card.Root>
			<Card.Header><Card.Title>Variações do nome</Card.Title></Card.Header>
			<Card.Content class="text-sm">
				{#if parte.nomes?.length}
					<ul class="list-disc space-y-1 pl-5" aria-label="Variações do nome">
						{#each parte.nomes as n (n.id)}<li>{n.nome}</li>{/each}
					</ul>
				{:else}
					<p class="text-muted-foreground">Nenhuma variação cadastrada.</p>
				{/if}
			</Card.Content>
		</Card.Root>

		<Card.Root class="md:col-span-2">
			<Card.Header><Card.Title>Processos</Card.Title></Card.Header>
			<Card.Content class="text-sm">
				{#if vinculos.processos.length}
					<ul class="divide-y" aria-label="Processos da parte">
						{#each vinculos.processos as p (p.id_processo)}
							<li class="flex flex-wrap items-center gap-2 py-2">
								<a href="/processos/{p.id_processo}" class="font-mono font-medium hover:underline">
									{formatarCnj(p.numero) || `Processo #${p.id_processo}`}
								</a>
								{#if p.lado}
									<Badge variant={p.lado === 'representado' ? 'default' : 'outline'}>
										{LADO_PARTE_LABEL[p.lado]}
									</Badge>
								{/if}
								{#if p.polo}<Badge variant="outline">{POLO_PARTE_LABEL[p.polo]}</Badge>{/if}
								{#if !p.status}<Badge variant="secondary">Inativo</Badge>{/if}
								<span class="ml-auto text-muted-foreground">{p.unidade}</span>
							</li>
						{/each}
					</ul>
				{:else}
					<p class="text-muted-foreground">Nenhum processo que você possa ver.</p>
				{/if}
				{#if vinculos.outras}
					<p class="mt-3 text-muted-foreground">
						E {vinculos.outras}
						{vinculos.outras === 1 ? 'processo' : 'processos'} em outras unidades ou casos que você não
						vê.
					</p>
				{/if}
			</Card.Content>
		</Card.Root>

		{#if me.urole === 'admin'}
			<Card.Root class="md:col-span-2">
				<Card.Header><Card.Title>Histórico</Card.Title></Card.Header>
				<Card.Content>
					<ParteAuditoria idParte={parte.id} />
				</Card.Content>
			</Card.Root>
		{/if}
	</div>
</div>

<ParteDialog idParte={parte.id} bind:open={editando} urole={me.urole} onSalvo={refreshAll} />
