<script lang="ts">
	import GraficoBarras from '#lib/components/grafico-barras.svelte';
	import GraficoSerie from '#lib/components/grafico-serie.svelte';
	import * as Card from '#lib/components/ui/card/index.ts';
	import { Input } from '#lib/components/ui/input/index.ts';
	import { Label } from '#lib/components/ui/label/index.ts';
	import * as Select from '#lib/components/ui/select/index.ts';
	import * as Table from '#lib/components/ui/table/index.ts';
	import {
		AREA_DIREITO_OPTIONS,
		SUB_AREA_DIREITO_ADMINISTRATIVO_OPTIONS,
		SUB_AREA_DIREITO_CIVEL_OPTIONS
	} from '#lib/constants/area_direito.ts';
	import { SITUACAO_DEFERIMENTO_OPTIONS } from '#lib/constants/situacao-deferimento.ts';
	import { getUserRoleLabel } from '#lib/constants/user-roles.ts';
	import { unidadeAtiva } from '#lib/stores/unidade.ts';
	import type { Distribuicao, PapelCarga, Serie } from '#lib/types/index.ts';
	import { goto } from '$app/navigation';
	import { navigating, page } from '$app/state';
	import { onDestroy } from 'svelte';
	import { toast } from 'svelte-sonner';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();

	const TODOS = 'todos';
	const OUTRA = { outra: 'Outra' };
	const SEM_FICHA = { sem_ficha: 'Sem ficha' };
	const opcoes = (lista: readonly { value: string; label: string }[]) =>
		Object.fromEntries(lista.map((o) => [o.value, o.label]));
	const NOMES = {
		area: { ...opcoes(AREA_DIREITO_OPTIONS), civel: 'Cível', ...OUTRA },
		sub_area: {
			...opcoes(SUB_AREA_DIREITO_ADMINISTRATIVO_OPTIONS),
			...opcoes(SUB_AREA_DIREITO_CIVEL_OPTIONS),
			previdenciario: 'Previdenciário',
			familia: 'Família',
			nao_informada: 'Não informada'
		},
		situacao: { ...opcoes(SITUACAO_DEFERIMENTO_OPTIONS), ...OUTRA },
		sexo: { F: 'Feminino', M: 'Masculino', O: 'Outro', ...OUTRA, ...SEM_FICHA },
		raca: {
			indigena: 'Indígena',
			preta: 'Preta',
			parda: 'Parda',
			amarela: 'Amarela',
			branca: 'Branca',
			nao_declarado: 'Não declarada',
			...OUTRA,
			...SEM_FICHA
		},
		faixa_renda: {
			ate_meio_sm: 'Até ½ SM',
			meio_a_1_sm: '½ a 1 SM',
			'1_a_2_sm': '1 a 2 SM',
			'2_a_3_sm': '2 a 3 SM',
			acima_3_sm: 'Acima de 3 SM',
			sem_renda: 'Sem renda declarada',
			nao_informado: 'Não informado',
			...SEM_FICHA
		}
	} as Record<string, Record<string, string>>;
	const ABAS = [
		{ valor: 'atendimento', nome: 'Atendimento' },
		{ valor: 'carga', nome: 'Carga' },
		{ valor: 'perfil', nome: 'Perfil dos atendidos' },
		{ valor: 'equipe', nome: 'Equipe' }
	];
	const PAPEIS: { valor: PapelCarga; nome: string; plural: string }[] = [
		{ valor: 'estagiario', nome: 'Estagiário', plural: 'estagiário' },
		{ valor: 'orientador', nome: 'Orientador', plural: 'orientador' },
		{ valor: 'colaborador', nome: 'Colaborador', plural: 'colaborador' }
	];

	const dashboard = $derived(data.dashboard);
	const ind = $derived(data.indicadores);
	const unidade = $derived(data.me.unidades?.find((u) => u.id === data.unidadeId));
	// Na troca de unidade o seletor muda antes de os números chegarem.
	const atualizando = $derived(!!navigating.to || data.unidadeId !== $unidadeAtiva);
	// Rascunho local: só navega quando o período fica válido.
	let dataInicio = $derived(data.filtros.data_inicio);
	let dataFinal = $derived(data.filtros.data_final);
	const filtroPessoa = $derived(!!(data.filtros.orientador || data.filtros.estagiario));
	const papel = $derived(PAPEIS.find((p) => p.valor === data.papel)!);
	const carga = $derived.by(() => {
		const itens = data.papel === 'estagiario' ? dashboard.carga : (ind.carga?.itens ?? []);
		return itens.map((linha) => ({
			...linha,
			rotulo: linha.disponivel ? linha.nome : `${linha.nome} (inativo ou sem vínculo)`
		}));
	});
	const semUsuario = $derived(
		data.papel === 'estagiario' ? dashboard.sem_estagiario : (ind.carga?.sem_usuario ?? null)
	);

	type Seletor = {
		parametro: keyof typeof data.filtros;
		rotulo: string;
		todos: string;
		opcoes: { valor: string; nome: string }[];
	};
	const listar = (nomes: Record<string, string>) =>
		Object.entries(nomes).map(([valor, nome]) => ({ valor, nome }));
	const seletores = $derived.by(() => {
		const lista: Seletor[] = [
			{
				parametro: 'areas',
				rotulo: 'Área do Direito',
				todos: 'Todas',
				opcoes: AREA_DIREITO_OPTIONS.map((o) => ({ valor: o.value as string, nome: o.label }))
			}
		];
		if (data.temSubarea)
			lista.push({
				parametro: 'sub_areas',
				rotulo: 'Subárea',
				todos: 'Todas',
				opcoes: (data.filtros.areas === 'civel'
					? SUB_AREA_DIREITO_CIVEL_OPTIONS
					: SUB_AREA_DIREITO_ADMINISTRATIVO_OPTIONS
				).map((o) => ({ valor: o.value as string, nome: o.label }))
			});
		lista.push(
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
		);
		if (data.vePerfil)
			lista.push(
				{ parametro: 'sexo', rotulo: 'Sexo', todos: 'Todos', opcoes: listar(NOMES.sexo) },
				{ parametro: 'raca', rotulo: 'Raça/cor', todos: 'Todas', opcoes: listar(NOMES.raca) },
				{
					parametro: 'faixa_renda',
					rotulo: 'Renda per capita',
					todos: 'Todas',
					opcoes: listar(NOMES.faixa_renda)
				}
			);
		return lista;
	});
	const filtroPerfil = $derived(
		!!(data.filtros.sexo || data.filtros.raca || data.filtros.faixa_renda)
	);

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
		// Subárea só faz sentido dentro da área escolhida.
		if ('areas' in mudancas) mudancas = { sub_areas: '', ...mudancas };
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

	const numero = (valor: number | null) => (valor === null ? '< 5' : valor.toLocaleString('pt-BR'));

	function nome(dimensao: string, item: Distribuicao['itens'][number]): string {
		if (dimensao === 'autor') return item.rotulo ?? 'Autor desconhecido';
		if (dimensao === 'urole') return getUserRoleLabel(item.chave);
		return item.rotulo ?? NOMES[dimensao]?.[item.chave] ?? item.chave;
	}

	function mesAno(periodo: string): string {
		const [ano, mes] = periodo.split('-');
		return mes ? `${mes}/${ano}` : ano;
	}

	/** "< 5" na suprimida; "oculto" na complementar, que pode valer 5 ou mais. */
	function oculto(item: { suprimido: boolean; complementar: boolean }): string | null {
		return item.complementar ? 'oculto' : item.suprimido ? '< 5' : null;
	}

	/** Frase visível com o total e a maior categoria (nunca uma suprimida). */
	function resumo(dimensao: string, dist: Distribuicao, unidade: string): string {
		const total = `${numero(dist.total)} ${unidade}`;
		const maior = dist.itens.find((i) => i.quantidade !== null);
		return maior
			? `${total}; maior: ${nome(dimensao, maior)}, ${numero(maior.quantidade)}.`
			: `${total}.`;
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

{#snippet distribuicao(
	titulo: string,
	dimensao: string,
	dist: Distribuicao | null,
	unidade: string,
	aviso: string = ''
)}
	<section aria-label={titulo} class="min-w-0">
		<Card.Root class="h-full">
			<Card.Header>
				<Card.Title>{titulo}</Card.Title>
				{#if aviso}<Card.Description>{aviso}</Card.Description>{/if}
			</Card.Header>
			<Card.Content>
				{#if !dist || dist.itens.length === 0}
					<p class="text-sm text-muted-foreground">Nenhum registro no período.</p>
				{:else}
					<p class="mb-2 text-sm">{resumo(dimensao, dist, unidade)}</p>
					<GraficoBarras
						rotulo={titulo}
						categorias={dist.itens.map((i) => nome(dimensao, i))}
						series={[{ nome: 'Quantidade', valores: dist.itens.map((i) => i.quantidade ?? 0) }]}
						ocultos={dist.itens.map(oculto)}
					/>
					{@render tabela(
						[titulo.split(' por ')[1] ?? 'Categoria', 'Quantidade'],
						dist.itens.map((i) => [nome(dimensao, i), oculto(i) ?? numero(i.quantidade)])
					)}
				{/if}
			</Card.Content>
		</Card.Root>
	</section>
{/snippet}

{#snippet serie(titulo: string, dados: Serie | null)}
	<section aria-label={titulo} class="min-w-0">
		<Card.Root class="h-full">
			<Card.Header><Card.Title>{titulo}</Card.Title></Card.Header>
			<Card.Content>
				{#if !dados || dados.total === 0}
					<p class="text-sm text-muted-foreground">Nenhum registro no período.</p>
				{:else}
					{@const parcial = data.filtros.data_final >= data.hoje}
					<GraficoSerie
						rotulo={titulo}
						periodos={dados.itens.map((i) => mesAno(i.periodo))}
						valores={dados.itens.map((i) => i.quantidade)}
						ocultos={dados.itens.map(oculto)}
						{parcial}
					/>
					{#if parcial}
						<p class="text-xs text-muted-foreground">* mês em curso</p>
					{/if}
					{@render tabela(
						['Mês', 'Quantidade'],
						dados.itens.map((i) => [mesAno(i.periodo), oculto(i) ?? numero(i.quantidade)])
					)}
				{/if}
			</Card.Content>
		</Card.Root>
	</section>
{/snippet}

{#snippet totais(lista: { rotulo: string; valor: number | null }[])}
	<div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
		{#each lista as total (total.rotulo)}
			<Card.Root>
				<Card.Content>
					<p class="text-sm text-muted-foreground">{total.rotulo}</p>
					<p class="text-3xl font-semibold">{numero(total.valor)}</p>
				</Card.Content>
			</Card.Root>
		{/each}
	</div>
{/snippet}

<div class="w-full min-w-0 space-y-6" aria-busy={atualizando}>
	<div class="flex flex-wrap items-baseline justify-between gap-2">
		<h1 class="text-3xl font-bold tracking-tight">Dashboard</h1>
		<p class="text-muted-foreground" role="status">
			{#if atualizando}Atualizando...{:else if unidade}Unidade: {unidade.nome}{:else if data.unidadeId === 'todas'}Todas
				as unidades{/if}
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

	<nav aria-label="Seções do dashboard" class="flex flex-wrap gap-1 border-b">
		{#each ABAS.filter((a) => a.valor !== 'perfil' || data.vePerfil) as aba (aba.valor)}
			{@const atual = data.aba === aba.valor}
			<button
				type="button"
				aria-current={atual ? 'page' : undefined}
				class="-mb-px border-b-2 px-3 py-2 text-sm font-medium {atual
					? 'border-primary text-foreground'
					: 'border-transparent text-muted-foreground hover:text-foreground'}"
				onclick={() => filtrar({ aba: aba.valor === 'atendimento' ? '' : aba.valor })}
			>
				{aba.nome}
			</button>
		{/each}
	</nav>

	{#if filtroPerfil && data.aba !== 'carga' && data.aba !== 'equipe'}
		<p class="text-sm text-muted-foreground">
			Filtro de perfil: conta casos e orientações com ao menos um assistido com esse perfil.
			Contagens de 1 a 4 aparecem como "&lt; 5".
		</p>
	{/if}

	{#if data.aba === 'atendimento'}
		{@render totais([
			{ rotulo: 'Casos no período', valor: ind.casos?.total ?? null },
			{ rotulo: 'Orientações no período', valor: ind.orientacoes?.total ?? null },
			{ rotulo: 'Pessoas atendidas no período', valor: ind.atendidos?.total ?? null },
			{ rotulo: 'Equipe ativa na unidade', valor: dashboard.totais.usuarios_ativos }
		])}
		{#if filtroPessoa}
			<p class="text-sm text-muted-foreground">
				Orientações não têm orientador nem estagiário: o filtro de pessoa não se aplica a elas, e as
				pessoas atendidas contam só os casos.
			</p>
		{/if}
		<div class="grid gap-6 lg:grid-cols-2">
			{@render serie('Casos por mês', ind.casos)}
			{@render serie('Orientações por mês', ind.orientacoes)}
			{@render distribuicao('Casos por área', 'area', ind.casosPorArea, 'casos')}
			{@render distribuicao('Casos por situação', 'situacao', ind.casosPorSituacao, 'casos')}
			{#if data.temSubarea}
				{@render distribuicao('Casos por subárea', 'sub_area', ind.casosPorSubarea, 'casos')}
			{/if}
			{#if ind.casosPorUnidade}
				{@render distribuicao('Casos por unidade', 'unidade', ind.casosPorUnidade, 'casos')}
			{/if}
			{@render distribuicao('Orientações por área', 'area', ind.orientacoesPorArea, 'orientações')}
			{@render distribuicao(
				'Orientações por quem registrou',
				'autor',
				ind.orientacoesPorAutor,
				'orientações'
			)}
		</div>
	{:else if data.aba === 'carga'}
		<div class="max-w-xs space-y-1">
			<Label>Papel no caso</Label>
			<Select.Root
				type="single"
				value={data.papel}
				onValueChange={(novo) => filtrar({ papel: novo === 'estagiario' ? '' : novo })}
			>
				<Select.Trigger class="w-full" aria-label="Papel no caso">{papel.nome}</Select.Trigger>
				<Select.Content>
					{#each PAPEIS as opcao (opcao.valor)}
						<Select.Item value={opcao.valor}>{opcao.nome}</Select.Item>
					{/each}
				</Select.Content>
			</Select.Root>
		</div>
		<section aria-label="Carga por {papel.plural}" class="min-w-0">
			<Card.Root>
				<Card.Header>
					<Card.Title class="flex flex-wrap items-baseline justify-between gap-2">
						<span>Carga por {papel.plural} (hoje)</span>
						{#if semUsuario !== null}
							<span class="text-sm font-normal text-muted-foreground">
								sem {papel.plural}: {semUsuario}
							</span>
						{/if}
					</Card.Title>
					<Card.Description>
						Casos em andamento, sem considerar o período.
						{#if data.papel === 'estagiario'}Clique no nome para ver os casos.{/if}
						{#if data.filtros.areas}
							Carga parcial: só os casos da área selecionada.
						{/if}
					</Card.Description>
				</Card.Header>
				<Card.Content>
					{#if carga.length === 0}
						<p class="text-sm text-muted-foreground">Nenhum {papel.plural} encontrado.</p>
					{:else}
						{@const links =
							data.papel === 'estagiario' ? carga.map((c) => linkCasos(c.id_usuario)) : []}
						<GraficoBarras
							rotulo="Carga por {papel.plural}"
							categorias={carga.map((c) => (c.disponivel ? c.nome : `* ${c.nome}`))}
							series={[
								{ nome: 'Ativo', valores: carga.map((c) => c.ativos) },
								{ nome: 'Aguardando Deferimento', valores: carga.map((c) => c.aguardando) }
							]}
							aoClicarCategoria={links.length ? (i) => goto(links[i]) : undefined}
						/>
						{#if carga.some((c) => !c.disponivel)}
							<p class="text-xs text-muted-foreground">* inativo ou sem vínculo com a unidade</p>
						{/if}
						{@render tabela(
							[papel.nome, 'Ativo', 'Aguardando Deferimento', 'Total'],
							carga.map((c) => [c.rotulo, c.ativos, c.aguardando, c.total]),
							links
						)}
					{/if}
				</Card.Content>
			</Card.Root>
		</section>
	{:else if data.aba === 'perfil'}
		<div class="flex flex-wrap items-end gap-4">
			<div class="w-56 space-y-1">
				<Label>Contar pessoas de</Label>
				<Select.Root
					type="single"
					value={data.metricaPerfil}
					onValueChange={(novo) => filtrar({ metrica: novo === 'casos' ? '' : novo })}
				>
					<Select.Trigger class="w-full" aria-label="Contar pessoas de">
						{data.metricaPerfil === 'casos' ? 'Casos' : 'Orientações'}
					</Select.Trigger>
					<Select.Content>
						<Select.Item value="casos">Casos</Select.Item>
						<Select.Item value="orientacoes">Orientações</Select.Item>
					</Select.Content>
				</Select.Root>
			</div>
			<p class="max-w-prose text-sm text-muted-foreground">
				Dados da ficha socioeconômica, só agregados. Conta pessoas: um caso com vários assistidos
				conta cada um, e as barras podem somar mais que o total de casos. Contagens de 1 a 4
				aparecem como "&lt; 5".
				{#if data.metricaPerfil === 'orientacoes'}
					A maioria das pessoas com orientação não passou pela triagem: "Sem ficha" domina.
				{/if}
			</p>
		</div>
		<div class="grid gap-6 lg:grid-cols-3">
			{@render distribuicao(
				'Pessoas por sexo',
				'sexo',
				ind.sexo,
				'pessoas',
				'Sexo (ficha socioeconômica).'
			)}
			{@render distribuicao('Pessoas por raça/cor', 'raca', ind.raca, 'pessoas')}
			{@render distribuicao(
				'Pessoas por renda per capita',
				'faixa_renda',
				ind.renda,
				'pessoas',
				'Renda familiar por morador, em salários mínimos. Pessoa jurídica fica de fora.'
			)}
		</div>
	{:else if data.aba === 'equipe'}
		{@render totais([{ rotulo: 'Equipe ativa na unidade', valor: ind.equipe?.total ?? null }])}
		{@render distribuicao('Equipe ativa por papel', 'urole', ind.equipe, 'usuários')}
	{/if}
</div>
