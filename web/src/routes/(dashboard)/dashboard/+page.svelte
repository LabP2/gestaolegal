<script lang="ts">
	import GraficoBarras from '#lib/components/grafico-barras.svelte';
	import * as Card from '#lib/components/ui/card/index.ts';
	import { Input } from '#lib/components/ui/input/index.ts';
	import { Label } from '#lib/components/ui/label/index.ts';
	import * as Select from '#lib/components/ui/select/index.ts';
	import * as Table from '#lib/components/ui/table/index.ts';
	import { AREA_DIREITO_OPTIONS } from '#lib/constants/index.ts';
	import { unidadeAtiva } from '#lib/stores/unidade.ts';
	import type { QuantidadePorArea } from '#lib/types/index.ts';
	import { goto } from '$app/navigation';
	import { navigating, page } from '$app/state';
	import { onDestroy } from 'svelte';
	import { toast } from 'svelte-sonner';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();

	const TODOS = 'todos';

	const dashboard = $derived(data.dashboard);
	const unidade = $derived(data.me.unidades?.find((u) => u.id === data.unidadeId));
	// Na troca de unidade o seletor muda antes de os números chegarem.
	const atualizando = $derived(!!navigating.to || data.unidadeId !== $unidadeAtiva);
	// Rascunho local: só navega quando o período fica válido.
	let dataInicio = $derived(data.filtros.data_inicio);
	let dataFinal = $derived(data.filtros.data_final);

	const areaLabels = Object.fromEntries(AREA_DIREITO_OPTIONS.map((o) => [o.value, o.label]));
	const carga = $derived(
		dashboard.carga.map((linha) => ({
			...linha,
			rotulo: linha.disponivel ? linha.nome : `${linha.nome} (inativo ou sem vínculo)`
		}))
	);
	const seletores = $derived([
		{
			parametro: 'areas',
			rotulo: 'Área do Direito',
			todos: 'Todas',
			opcoes: AREA_DIREITO_OPTIONS.map((o) => ({ valor: o.value as string, nome: o.label }))
		},
		{
			parametro: 'orientador',
			rotulo: 'Orientador',
			todos: 'Todos',
			opcoes: dashboard.opcoes.orientadores.map((o) => ({ valor: String(o.id), nome: o.nome }))
		},
		{
			parametro: 'estagiario',
			rotulo: 'Estagiário',
			todos: 'Todos',
			opcoes: dashboard.opcoes.estagiarios.map((o) => ({ valor: String(o.id), nome: o.nome }))
		}
	] as const);
	const totais = $derived([
		{ rotulo: 'Casos no período', valor: dashboard.totais.casos },
		{ rotulo: 'Orientações no período', valor: dashboard.totais.orientacoes },
		{ rotulo: 'Usuários ativos na unidade', valor: dashboard.totais.usuarios_ativos }
	]);

	let espera: ReturnType<typeof setTimeout> | undefined;
	onDestroy(() => clearTimeout(espera));

	function filtrar(mudancas: Record<string, string>) {
		// Um filtro escolhido durante o carregamento do anterior soma-se a ele.
		const destino = navigating.to?.url;
		const params = new URLSearchParams(
			destino?.pathname === page.url.pathname ? destino.search : page.url.search
		);
		if (espera && periodoValido()) {
			mudancas = { data_inicio: dataInicio, data_final: dataFinal, ...mudancas };
		}
		clearTimeout(espera);
		espera = undefined;
		for (const [chave, valor] of Object.entries(mudancas)) {
			if (valor && valor !== TODOS) params.set(chave, valor);
			else params.delete(chave);
		}
		goto(`/dashboard?${params}`, { reset: false, replace: true });
	}

	function periodoValido(): boolean {
		// Ano ainda sendo digitado chega como 0002, 0020, 0202.
		return dataInicio >= '1900' && dataFinal >= '1900' && dataInicio <= dataFinal;
	}

	// O campo de data dispara a cada tecla: espera a digitação terminar.
	function agendarPeriodo() {
		clearTimeout(espera);
		espera = setTimeout(() => {
			espera = undefined;
			if (periodoValido()) filtrar({ data_inicio: dataInicio, data_final: dataFinal });
			else if (dataFinal >= '1900' && dataInicio > dataFinal)
				toast.error('A data final deve ser maior ou igual à data inicial.');
		}, 600);
	}

	// O mesmo recorte da barra (em andamento, como estagiário), sem o filtro de área.
	function linkCasos(idUsuario: number): string {
		return `/casos?estagiario=${idUsuario}&situacao_deferimento=em_andamento`;
	}

	function nomeArea(area: string): string {
		return areaLabels[area] ?? area;
	}
</script>

{#snippet tabela(colunas: string[], linhas: (string | number)[][], links: string[] = [])}
	<details class="mt-2 text-sm">
		<summary class="cursor-pointer text-muted-foreground">Ver tabela</summary>
		<Table.Root>
			<Table.Header>
				<Table.Row>
					{#each colunas as coluna, i (coluna)}
						<Table.Head class={i ? 'text-right' : ''}>{coluna}</Table.Head>
					{/each}
				</Table.Row>
			</Table.Header>
			<Table.Body>
				{#each linhas as linha, l (l)}
					<Table.Row>
						{#each linha as valor, i (i)}
							<Table.Cell class={i ? 'text-right tabular-nums' : 'whitespace-normal'}>
								{#if i === 0 && links[l]}
									<a href={links[l]} class="underline underline-offset-4">{valor}</a>
								{:else}
									{valor}
								{/if}
							</Table.Cell>
						{/each}
					</Table.Row>
				{/each}
			</Table.Body>
		</Table.Root>
	</details>
{/snippet}

{#snippet porArea(titulo: string, itens: QuantidadePorArea[])}
	<section aria-label={titulo} class="min-w-0">
		<Card.Root class="h-full">
			<Card.Header><Card.Title>{titulo}</Card.Title></Card.Header>
			<Card.Content>
				{#if itens.length === 0}
					<p class="text-sm text-muted-foreground">Nenhum registro no período.</p>
				{:else}
					<GraficoBarras
						rotulo={titulo}
						categorias={itens.map((i) => nomeArea(i.area_direito))}
						series={[{ nome: 'Quantidade', valores: itens.map((i) => i.quantidade) }]}
					/>
					{@render tabela(
						['Área do Direito', 'Quantidade'],
						itens.map((i) => [nomeArea(i.area_direito), i.quantidade])
					)}
				{/if}
			</Card.Content>
		</Card.Root>
	</section>
{/snippet}

<div class="w-full min-w-0 space-y-6" aria-busy={atualizando}>
	<div class="flex flex-wrap items-baseline justify-between gap-2">
		<h1 class="text-3xl font-bold tracking-tight">Dashboard</h1>
		<p class="text-muted-foreground" role="status">
			{#if atualizando}Atualizando...{:else if unidade}Unidade: {unidade.nome}{/if}
		</p>
	</div>

	<div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
		<div class="space-y-1">
			<Label for="data-inicio">Data Inicial</Label>
			<Input id="data-inicio" type="date" bind:value={dataInicio} onchange={agendarPeriodo} />
		</div>
		<div class="space-y-1">
			<Label for="data-final">Data Final</Label>
			<Input id="data-final" type="date" bind:value={dataFinal} onchange={agendarPeriodo} />
		</div>
		{#each seletores as seletor (seletor.parametro)}
			{@const valor = data.filtros[seletor.parametro]}
			<div class="min-w-0 space-y-1">
				<Label>{seletor.rotulo}</Label>
				<Select.Root
					type="single"
					value={valor || TODOS}
					onValueChange={(novo) => filtrar({ [seletor.parametro]: novo })}
				>
					<Select.Trigger class="w-full" aria-label={seletor.rotulo}>
						<span class="truncate">
							{valor
								? (seletor.opcoes.find((o) => o.valor === valor)?.nome ?? 'Fora desta unidade')
								: seletor.todos}
						</span>
					</Select.Trigger>
					<Select.Content>
						<Select.Item value={TODOS}>{seletor.todos}</Select.Item>
						{#each seletor.opcoes as opcao (opcao.valor)}
							<Select.Item value={opcao.valor}>{opcao.nome}</Select.Item>
						{/each}
					</Select.Content>
				</Select.Root>
			</div>
		{/each}
	</div>

	<div class="grid gap-4 sm:grid-cols-3">
		{#each totais as total (total.rotulo)}
			<Card.Root>
				<Card.Content>
					<p class="text-sm text-muted-foreground">{total.rotulo}</p>
					<p class="text-3xl font-semibold">{total.valor.toLocaleString('pt-BR')}</p>
				</Card.Content>
			</Card.Root>
		{/each}
	</div>

	<section aria-label="Carga por estagiário" class="min-w-0">
		<Card.Root>
			<Card.Header>
				<Card.Title class="flex flex-wrap items-baseline justify-between gap-2">
					<span>Carga por estagiário (hoje)</span>
					{#if dashboard.sem_estagiario !== null}
						<span class="text-sm font-normal text-muted-foreground">
							sem estagiário: {dashboard.sem_estagiario}
						</span>
					{/if}
				</Card.Title>
				<Card.Description>
					Casos em andamento, sem considerar o período. Clique no nome para ver os casos.
					{#if data.filtros.areas}
						Carga parcial: só os casos da área selecionada.
					{/if}
				</Card.Description>
			</Card.Header>
			<Card.Content>
				{#if carga.length === 0}
					<p class="text-sm text-muted-foreground">Nenhum estagiário encontrado.</p>
				{:else}
					<GraficoBarras
						rotulo="Carga por estagiário"
						categorias={carga.map((c) => (c.disponivel ? c.nome : `* ${c.nome}`))}
						series={[
							{ nome: 'Ativo', valores: carga.map((c) => c.ativos) },
							{ nome: 'Aguardando Deferimento', valores: carga.map((c) => c.aguardando) }
						]}
						aoClicarCategoria={(i) => goto(linkCasos(carga[i].id_usuario))}
					/>
					{#if carga.some((c) => !c.disponivel)}
						<p class="text-xs text-muted-foreground">* inativo ou sem vínculo com a unidade</p>
					{/if}
					{@render tabela(
						['Estagiário', 'Ativo', 'Aguardando Deferimento', 'Total'],
						carga.map((c) => [c.rotulo, c.ativos, c.aguardando, c.total]),
						carga.map((c) => linkCasos(c.id_usuario))
					)}
				{/if}
			</Card.Content>
		</Card.Root>
	</section>

	<div class="grid gap-6 lg:grid-cols-2">
		{@render porArea('Casos por área', dashboard.casos_por_area)}
		{@render porArea('Orientações por área', dashboard.orientacoes_por_area)}
	</div>
</div>
