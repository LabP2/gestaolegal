<script lang="ts">
	import { soConsulta } from '#lib/stores/unidade.ts';
	import { formatarCnj } from '#lib/utils/cnj.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import DataTable from '#lib/components/data-table.svelte';
	import Input from '#lib/components/ui/input/input.svelte';
	import * as Select from '#lib/components/ui/select/index.ts';
	import { page } from '$app/state';
	import { afterNavigate } from '$app/navigation';
	import { usePaginatedFilters } from '#lib';
	import EtiquetaChip from '#lib/components/processos/etiqueta-chip.svelte';
	import EtiquetasInput from '#lib/components/processos/etiquetas-input.svelte';
	import {
		PROCESSO_PAPEIS_SEM_CASO,
		type Etiqueta,
		type Paginated,
		type ProcessoListItem
	} from '#lib/types/index.ts';
	import Eye from '@lucide/svelte/icons/eye';
	import Pencil from '@lucide/svelte/icons/pencil';
	import Briefcase from '@lucide/svelte/icons/briefcase';
	import Plus from '@lucide/svelte/icons/plus';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const { processos, me, etiquetas } = $derived(data);
	// Chips visíveis por linha; o resto vira "+N" com a lista no title.
	const MAX_CHIPS = 3;
	const podeCadastrar = $derived(PROCESSO_PAPEIS_SEM_CASO.includes(me.urole));

	type Filtros = {
		parte: string;
		numero: string;
		distribuicao_de: string;
		distribuicao_ate: string;
		status: string;
		com_caso: string;
		etiquetas: string; // ids separados por vírgula
	};

	const STATUS = [
		{ value: 'ativo', label: 'Ativos' },
		{ value: 'inativo', label: 'Inativos' },
		{ value: 'todos', label: 'Todos' }
	];
	const COM_CASO = [
		{ value: 'todos', label: 'Com e sem caso' },
		{ value: 'sim', label: 'Com caso' },
		{ value: 'nao', label: 'Sem caso' }
	];

	function filtrosDaUrl(url: URL): Filtros {
		const p = url.searchParams;
		return {
			parte: p.get('parte') ?? '',
			numero: p.get('numero') ?? '',
			distribuicao_de: p.get('distribuicao_de') ?? '',
			distribuicao_ate: p.get('distribuicao_ate') ?? '',
			status: p.get('status') ?? 'ativo',
			com_caso: p.get('com_caso') ?? 'todos',
			etiquetas: p.get('etiquetas') ?? ''
		};
	}

	const { filters, applyFilters, setFilters } = usePaginatedFilters<Filtros>({
		initialFilters: filtrosDaUrl(new URL(page.url.href)),
		buildParams: (f) => ({
			parte: f.parte.trim(),
			numero: f.numero.trim(),
			distribuicao_de: f.distribuicao_de,
			distribuicao_ate: f.distribuicao_ate,
			status: f.status === 'ativo' ? '' : f.status,
			com_caso: f.com_caso === 'todos' ? '' : f.com_caso,
			etiquetas: f.etiquetas
		})
	});

	const etiquetasFiltro = $derived.by(() => {
		const ids = new Set(filters.etiquetas.split(',').filter(Boolean).map(Number));
		return etiquetas.filter((e) => ids.has(e.id));
	});

	function filtrarEtiquetas(lista: Etiqueta[]) {
		filters.etiquetas = lista.map((e) => e.id).join(',');
		applyFilters();
	}

	function adicionarAoFiltro(etiqueta: Etiqueta) {
		if (!etiquetasFiltro.some((e) => e.id === etiqueta.id)) {
			filtrarEtiquetas([...etiquetasFiltro, etiqueta]);
		}
	}

	function urlEditar(p: ProcessoListItem) {
		return `/processos/${p.id}/editar`;
	}

	// Voltar/avançar no navegador ou clicar no menu: os filtros seguem a URL.
	afterNavigate((nav) => {
		if (nav.type !== 'goto') setFilters(filtrosDaUrl(new URL(page.url.href)));
	});

	const linhas = $derived.by(() => {
		const items = processos.items.map((p) => ({
			...p,
			numero_exibido: formatarCnj(p.numero) || `Processo #${p.id}`,
			caso: p.id_caso ? `#${p.id_caso}` : 'Sem caso'
		}));
		// A API devolve a paginação plana (PaginaProcessos), que é o que o
		// DataTable lê de fato; o tipo `Paginated` do front declara outro formato.
		return { ...processos, items } as unknown as Paginated<(typeof items)[number]>;
	});
</script>

<div class="space-y-6">
	<div class="flex flex-wrap items-center justify-between gap-4">
		<div>
			<h1 class="text-3xl font-bold tracking-tight">Processos</h1>
			<p class="text-muted-foreground">Processos dos casos e processos acompanhados sem caso.</p>
		</div>
		{#if podeCadastrar}
			<Button href="/processos/novo" {...$soConsulta}>
				<Plus class="mr-2 h-4 w-4" />
				Novo processo sem caso
			</Button>
		{/if}
	</div>

	<div class="rounded-lg border bg-card p-6">
		<div class="mb-4 flex flex-wrap items-end gap-3">
			<div class="w-full min-w-0 sm:min-w-72 sm:flex-1">
				<label for="processos-parte" class="mb-1 block text-sm font-medium">Nome da parte</label>
				<Input
					id="processos-parte"
					bind:value={filters.parte}
					ondebounceinput={() => applyFilters()}
					debounceMs={500}
					placeholder="Nome, ou variação do nome, de uma parte"
				/>
			</div>
			<div class="w-full sm:w-56">
				<label for="processos-numero" class="mb-1 block text-sm font-medium">Número</label>
				<Input
					id="processos-numero"
					bind:value={filters.numero}
					ondebounceinput={() => applyFilters()}
					debounceMs={500}
					placeholder="Com ou sem máscara"
				/>
			</div>
			<div>
				<label for="processos-de" class="mb-1 block text-sm font-medium">Distribuição de</label>
				<Input
					id="processos-de"
					type="date"
					bind:value={filters.distribuicao_de}
					onchange={() => applyFilters()}
				/>
			</div>
			<div>
				<label for="processos-ate" class="mb-1 block text-sm font-medium">até</label>
				<Input
					id="processos-ate"
					type="date"
					bind:value={filters.distribuicao_ate}
					onchange={() => applyFilters()}
				/>
			</div>
			<div>
				<span class="mb-1 block text-sm font-medium">Status</span>
				<Select.Root type="single" bind:value={filters.status} onValueChange={() => applyFilters()}>
					<Select.Trigger class="w-[130px]" aria-label="Status">
						{STATUS.find((s) => s.value === filters.status)?.label ?? 'Ativos'}
					</Select.Trigger>
					<Select.Content>
						{#each STATUS as s (s.value)}
							<Select.Item value={s.value}>{s.label}</Select.Item>
						{/each}
					</Select.Content>
				</Select.Root>
			</div>
			<div>
				<span class="mb-1 block text-sm font-medium">Caso</span>
				<Select.Root
					type="single"
					bind:value={filters.com_caso}
					onValueChange={() => applyFilters()}
				>
					<Select.Trigger class="w-[160px]" aria-label="Com ou sem caso">
						{COM_CASO.find((s) => s.value === filters.com_caso)?.label ?? 'Com e sem caso'}
					</Select.Trigger>
					<Select.Content>
						{#each COM_CASO as s (s.value)}
							<Select.Item value={s.value}>{s.label}</Select.Item>
						{/each}
					</Select.Content>
				</Select.Root>
			</div>
			<div class="w-full min-w-0 sm:min-w-72 sm:flex-1">
				<label for="processos-etiquetas" class="mb-1 block text-sm font-medium">
					Etiquetas <span class="font-normal text-muted-foreground">(qualquer uma)</span>
				</label>
				<EtiquetasInput
					id="processos-etiquetas"
					catalogo={etiquetas}
					selecionadas={etiquetasFiltro}
					onchange={filtrarEtiquetas}
					placeholder="Filtrar por etiquetas"
				/>
			</div>
		</div>

		<!-- Texto longo quebra em até duas linhas; o completo fica no title. -->
		{#snippet longo(texto: string)}
			<span class="line-clamp-2 min-w-32 text-sm whitespace-normal" title={texto}>
				{texto || '--'}
			</span>
		{/snippet}
		{#snippet celulaPartes(p: ProcessoListItem)}{@render longo(p.partes.join('; '))}{/snippet}
		{#snippet celulaEspecie(p: ProcessoListItem)}{@render longo(p.especie)}{/snippet}
		{#snippet celulaVara(p: ProcessoListItem)}{@render longo(p.vara ?? '')}{/snippet}

		{#snippet celulaEtiquetas(p: ProcessoListItem)}
			<div class="flex flex-wrap gap-1">
				{#each p.etiquetas.slice(0, MAX_CHIPS) as etiqueta (etiqueta.id)}
					<EtiquetaChip
						{etiqueta}
						title="Filtrar por {etiqueta.nome}"
						onclick={() => adicionarAoFiltro(etiqueta)}
					/>
				{/each}
				{#if p.etiquetas.length > MAX_CHIPS}
					<span
						class="rounded-md border px-1.5 py-0.5 text-xs text-muted-foreground"
						title={p.etiquetas
							.slice(MAX_CHIPS)
							.map((e) => e.nome)
							.join(', ')}
					>
						+{p.etiquetas.length - MAX_CHIPS}
					</span>
				{/if}
			</div>
		{/snippet}

		<DataTable
			data={linhas}
			emptyText="Nenhum processo encontrado."
			onPageChange={(p) => applyFilters({ page: p })}
			columns={[
				{ header: 'Número', key: 'numero_exibido', type: 'mono' },
				{ header: 'Partes', key: 'partes', cell: celulaPartes },
				{ header: 'Etiquetas', key: 'etiquetas', cell: celulaEtiquetas },
				{ header: 'Espécie', key: 'especie', cell: celulaEspecie },
				{ header: 'Vara', key: 'vara', cell: celulaVara },
				{ header: 'Distribuição', key: 'data_distribuicao', type: 'date' },
				{ header: 'Caso', key: 'caso' },
				{ header: 'DJEN', key: 'total_publicacoes' },
				{ header: 'Ativo', key: 'status', type: 'status' }
			]}
			actions={{
				class: 'w-[120px] text-right',
				buttons: [
					{ title: 'Ver processo', href: (p) => `/processos/${p.id}`, icon: Eye },
					{
						title: 'Editar processo',
						href: urlEditar,
						icon: Pencil,
						exigeUnidade: true,
						// Processo de caso: quem vê, edita. Sem caso: só os papéis da unidade.
						show: (p) => p.id_caso !== null || podeCadastrar
					},
					{
						title: 'Abrir caso',
						href: (p) => `/casos/${p.id_caso}`,
						icon: Briefcase,
						show: (p) => p.id_caso !== null
					}
				]
			}}
		/>
	</div>
</div>
