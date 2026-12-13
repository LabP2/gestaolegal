<script lang="ts">
	import DataTable from '#lib/components/data-table.svelte';
	import Input from '#lib/components/ui/input/input.svelte';
	import * as Select from '#lib/components/ui/select/index.ts';
	import { Badge } from '#lib/components/ui/badge/index.ts';
	import { page } from '$app/state';
	import { afterNavigate } from '$app/navigation';
	import { usePaginatedFilters } from '#lib';
	import {
		LADO_PARTE_LABEL,
		TIPO_PARTE_LABEL,
		PROCESSO_PAPEIS_SEM_CASO,
		type LadoParte,
		type Paginated,
		type ParteListaItem
	} from '#lib/types/index.ts';
	import Eye from '@lucide/svelte/icons/eye';
	import Pencil from '@lucide/svelte/icons/pencil';
	import ChaveAtivo from '#lib/components/chave-ativo.svelte';
	import { api } from '#lib/api-client.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { refreshAll } from '$app/navigation';
	import { toast } from 'svelte-sonner';
	import type { PageProps } from './$types';

	// Catálogo de partes (docs/plano-tela-partes.md, §3). Não há "Nova parte":
	// a parte sem atendido só nasce junto com o processo (#470).
	let { data }: PageProps = $props();
	const { partes, me } = $derived(data);
	const veOrfas = $derived(PROCESSO_PAPEIS_SEM_CASO.includes(me.urole));
	// Ativar e inativar: só admin (a API recusa os demais).
	const admin = $derived(me.urole === 'admin');

	async function alterarStatus(p: ParteListaItem, ativo: boolean) {
		try {
			await api.put(`partes/${p.id}`, { ativo });
			toast.success(ativo ? 'Parte reativada' : 'Parte inativada');
			await refreshAll();
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível alterar o status da parte.'));
		}
	}

	type Filtros = {
		q: string;
		tipo: string;
		lado: string;
		vinculo: string;
		sem_processo: string;
		ordem: string;
	};

	const TODOS = 'todos';
	const TIPOS = [
		{ value: TODOS, label: 'Todos os tipos' },
		...Object.entries(TIPO_PARTE_LABEL).map(([value, label]) => ({ value, label }))
	];
	const LADOS = [
		{ value: TODOS, label: 'Qualquer lado' },
		...Object.entries(LADO_PARTE_LABEL).map(([value, label]) => ({ value, label }))
	];
	const VINCULOS = [
		{ value: TODOS, label: 'Atendidos e avulsas' },
		{ value: 'atendido', label: 'Ligadas a atendido' },
		{ value: 'avulsa', label: 'Avulsas' }
	];
	const ORDENS = [
		{ value: 'nome', label: 'Nome' },
		{ value: 'processos', label: 'Nº de processos' }
	];

	function filtrosDaUrl(url: URL): Filtros {
		const p = url.searchParams;
		return {
			q: p.get('q') ?? '',
			tipo: p.get('tipo') ?? TODOS,
			lado: p.get('lado') ?? TODOS,
			vinculo: p.get('vinculo') ?? TODOS,
			sem_processo: p.get('sem_processo') ?? '',
			ordem: p.get('ordem') ?? 'nome'
		};
	}

	const semTodos = (v: string) => (v === TODOS ? '' : v);
	const { filters, applyFilters, setFilters } = usePaginatedFilters<Filtros>({
		initialFilters: filtrosDaUrl(new URL(page.url.href)),
		buildParams: (f) => ({
			q: f.q.trim(),
			tipo: semTodos(f.tipo),
			lado: semTodos(f.lado),
			vinculo: semTodos(f.vinculo),
			sem_processo: f.sem_processo,
			ordem: f.ordem === 'nome' ? '' : f.ordem
		})
	});

	afterNavigate((nav) => {
		if (nav.type !== 'goto') setFilters(filtrosDaUrl(new URL(page.url.href)));
	});

	const linhas = $derived(partes as unknown as Paginated<ParteListaItem>);
	const rotulo = (lista: { value: string; label: string }[], v: string) =>
		lista.find((o) => o.value === v)?.label ?? lista[0].label;
</script>

<div class="space-y-6">
	<div>
		<h1 class="text-3xl font-bold tracking-tight">Partes</h1>
		<p class="text-muted-foreground">
			Pessoas e entidades que aparecem nos processos. Parte nova é cadastrada junto com o processo.
		</p>
	</div>

	<div class="rounded-lg border bg-card p-6">
		<div class="mb-4 flex flex-wrap items-end gap-3">
			<div class="w-full min-w-0 flex-1 sm:min-w-72">
				<label for="partes-busca" class="mb-1 block text-sm font-medium">Buscar</label>
				<Input
					id="partes-busca"
					bind:value={filters.q}
					ondebounceinput={() => applyFilters()}
					debounceMs={500}
					placeholder="Nome, variação do nome, CPF ou CNPJ"
				/>
			</div>
			{#snippet escolha(
				id: string,
				opcoes: { value: string; label: string }[],
				chave: 'tipo' | 'lado' | 'vinculo' | 'ordem',
				titulo: string,
				largura: string
			)}
				<div>
					<span class="mb-1 block text-sm font-medium">{titulo}</span>
					<Select.Root
						type="single"
						bind:value={filters[chave]}
						onValueChange={() => applyFilters()}
					>
						<Select.Trigger class={largura} aria-label={titulo} {id}>
							{rotulo(opcoes, filters[chave])}
						</Select.Trigger>
						<Select.Content>
							{#each opcoes as o (o.value)}
								<Select.Item value={o.value}>{o.label}</Select.Item>
							{/each}
						</Select.Content>
					</Select.Root>
				</div>
			{/snippet}
			{@render escolha('partes-tipo', TIPOS, 'tipo', 'Tipo', 'w-[170px]')}
			{@render escolha('partes-lado', LADOS, 'lado', 'Lado', 'w-[160px]')}
			{@render escolha('partes-vinculo', VINCULOS, 'vinculo', 'Vínculo', 'w-[190px]')}
			{@render escolha('partes-ordem', ORDENS, 'ordem', 'Ordenar por', 'w-[170px]')}
			{#if veOrfas}
				<label class="flex h-9 items-center gap-2 text-sm">
					<input
						type="checkbox"
						checked={filters.sem_processo === '1'}
						onchange={(e) => {
							filters.sem_processo = e.currentTarget.checked ? '1' : '';
							applyFilters();
						}}
					/>
					Sem processo
				</label>
			{/if}
		</div>

		{#snippet celulaNome(p: ParteListaItem)}
			<a href="/processos/partes/{p.id}" class="font-medium hover:underline">{p.nome}</a>
		{/snippet}
		{#snippet celulaAtendido(p: ParteListaItem)}
			{#if p.id_atendido}
				<Badge variant="secondary">Atendido</Badge>
				{#if p.sem_triagem}<Badge variant="outline">Sem triagem</Badge>{/if}
			{:else}
				<span class="text-muted-foreground">Avulsa</span>
			{/if}
		{/snippet}
		{#snippet celulaProcessos(p: ParteListaItem)}
			{p.total_processos}
			{#if p.total_processos_outras}
				<span class="text-xs text-muted-foreground" title="Processos que você não vê">
					(+{p.total_processos_outras} em outras unidades)
				</span>
			{/if}
		{/snippet}
		{#snippet celulaLados(p: ParteListaItem)}
			<div class="flex flex-wrap gap-1">
				{#each p.lados as lado (lado)}
					<Badge variant={lado === 'representado' ? 'default' : 'outline'}>
						{LADO_PARTE_LABEL[lado as LadoParte]}
					</Badge>
				{/each}
				{#if p.lados.includes('representado') && p.lados.includes('adversario')}
					<Badge variant="destructive" title="Representada num processo e adversária em outro">
						Conflito?
					</Badge>
				{/if}
			</div>
		{/snippet}
		{#snippet celulaStatus(p: ParteListaItem)}
			{#if admin}
				<ChaveAtivo
					ativo={p.ativo}
					nome={p.nome}
					titulo="Inativar {p.nome}?"
					aviso="A parte continua nos processos em que já está, mas deixa de ser oferecida ao cadastrar processos. Você pode reativá-la depois por esta lista."
					alterar={(ativo) => alterarStatus(p, ativo)}
				/>
			{:else if !p.ativo}
				<Badge variant="secondary">Inativa</Badge>
			{:else}
				<span class="text-sm">Ativa</span>
			{/if}
		{/snippet}
		{#snippet celulaTipo(p: ParteListaItem)}
			{TIPO_PARTE_LABEL[p.tipo]}
		{/snippet}

		<DataTable
			data={linhas}
			emptyText="Nenhuma parte encontrada."
			onPageChange={(p) => applyFilters({ page: p })}
			columns={[
				{ header: 'Nome', key: 'nome', cell: celulaNome },
				{ header: 'Tipo', key: 'tipo', class: 'w-[150px]', cell: celulaTipo },
				{ header: 'CPF/CNPJ', key: 'documento_mascarado', type: 'mono', class: 'w-[180px]' },
				{ header: 'Atendido', key: 'id_atendido', class: 'w-[150px]', cell: celulaAtendido },
				{ header: 'Processos', key: 'total_processos', class: 'w-[150px]', cell: celulaProcessos },
				{ header: 'Lados', key: 'lados', class: 'w-[220px]', cell: celulaLados },
				{ header: 'Status', key: 'ativo', class: 'w-[130px]', cell: celulaStatus }
			]}
			actions={{
				class: 'w-[100px] text-right',
				buttons: [
					{ title: 'Ver parte', href: (p) => `/processos/partes/${p.id}`, icon: Eye },
					{
						title: 'Editar parte',
						exigeUnidade: true,
						href: (p) => `/processos/partes/${p.id}/editar`,
						icon: Pencil
					}
				]
			}}
		/>
	</div>
</div>
