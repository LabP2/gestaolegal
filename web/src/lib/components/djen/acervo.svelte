<script lang="ts">
	import DicaAcao, { DICA_DESCARTAR } from '#lib/components/djen/dica-acao.svelte';
	import FiltroTribunais from './filtro-tribunais.svelte';
	import { rotuloOrigem } from './origens-publicacao.svelte';
	import PublicacoesTabela from './publicacoes-tabela.svelte';
	import Paginacao from '#lib/components/paginacao.svelte';
	import { onDestroy, tick } from 'svelte';
	import { beforeNavigate, goto, refreshAll } from '$app/navigation';
	import { page } from '$app/state';
	import { api } from '#lib/api-client.ts';
	import { manterFoco } from '#lib/utils/djen-busca.ts';
	import HistoricoCriados from '#lib/components/djen/historico-criados.svelte';
	import type { ImportacaoBuscaParte } from '#lib/types/djen.ts';
	import { Input } from '#lib/components/ui/input/index.ts';
	import * as Select from '#lib/components/ui/select/index.ts';
	import * as Tooltip from '#lib/components/ui/tooltip/index.ts';
	import Checkbox from '#lib/components/ui/checkbox/checkbox.svelte';
	import { Button } from '#lib/components/ui/button/index.ts';
	import * as AlertDialog from '#lib/components/ui/alert-dialog/index.ts';
	import { corpoParte, type EscolhaParte } from './seletor-parte.svelte';
	import ImportarLote from './importar-lote.svelte';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { formatDateOnly } from '#lib/utils/date.ts';
	import { gerarCsv } from '#lib/utils/csv.ts';
	import Download from '@lucide/svelte/icons/download';
	import { toast } from 'svelte-sonner';
	import type { AcervoDetalhe, AcervoItem, AcervoPagina } from '#lib/types/djen.ts';
	let { dados }: { dados: AcervoPagina } = $props();
	let selecionados = $state<number[]>([]);
	let todasDoFiltro = $state(false);
	let excluidos = $state<number[]>([]);
	const quantidadeSelecionada = $derived(
		todasDoFiltro ? Math.max(0, dados.total - excluidos.length) : selecionados.length
	);
	const selecionadosVisiveis = $derived(
		todasDoFiltro
			? dados.items.filter((item) => !excluidos.includes(item.id_djen)).map((item) => item.id_djen)
			: selecionados
	);
	let progressoAcao = $state('');
	let historico = $state<HistoricoCriados>();
	let titulo = $state<HTMLElement>();
	function selecionarTodas(marcar: boolean) {
		if (ocupado) return;
		todasDoFiltro = marcar;
		excluidos = [];
		selecionados = [];
	}
	async function obterSelecionadas(): Promise<AcervoItem[]> {
		if (!todasDoFiltro) return dados.items.filter((item) => selecionados.includes(item.id_djen));
		const origem = dados;
		const urlOrigem = page.url.href;
		const params = new URLSearchParams(page.url.search);
		const ignorados = new Set(excluidos);
		params.set('per_page', '100');
		const itens = new Map<number, AcervoItem>();
		for (let pagina = 1; ; pagina++) {
			params.set('page', String(pagina));
			const resultado = await api.get<AcervoPagina>(`djen/acervo?${params}`);
			if (dados !== origem || page.url.href !== urlOrigem)
				throw new Error('Os filtros mudaram. Selecione as publicações novamente.');
			for (const item of resultado.items)
				if (!ignorados.has(item.id_djen)) itens.set(item.id_djen, item);
			progressoAcao = `Preparando ação: ${itens.size} publicações carregadas…`;
			if (pagina * resultado.per_page >= resultado.total || !resultado.items.length) break;
		}
		return [...itens.values()];
	}
	let tribunais = $state<string[]>([]);
	let filtroPolo = $state('todos');
	let filtroSituacao = $state('todos');
	let filtroFonte = $state('todos');
	let filtroOrigem = $state('todos');
	let filtroSugestao = $state('todos');
	let filtroOrdem = $state('recentes');
	const fontes: Record<string, string> = {
		parte: 'Nome da parte',
		oab: 'OAB',
		processo: 'Número do processo'
	};
	$effect(() => {
		tribunais = page.url.searchParams
			.getAll('tribunal')
			.flatMap((t) => t.split(','))
			.filter(Boolean);
		filtroPolo = page.url.searchParams.get('polo') || 'todos';
		filtroSituacao = page.url.searchParams.get('situacao') || 'todos';
		filtroFonte = page.url.searchParams.get('fonte') || 'todos';
		filtroOrigem = page.url.searchParams.get('origem_item') || 'todos';
		filtroSugestao = page.url.searchParams.get('sugestao') || 'todos';
		filtroOrdem = page.url.searchParams.get('ordem') === 'sugestao' ? 'sugestao' : 'recentes';
	});
	const sugestaoAtiva = $derived(!!dados.sugestao?.ativa);
	const filtrandoSugestao = $derived(sugestaoAtiva && !!page.url.searchParams.get('sugestao'));
	const opcoesSugestao: Record<string, string> = {
		todos: 'Todas',
		interessa: 'Sugestão: interessa',
		nao_interessa: 'Sugestão: não interessa',
		sem: 'Sem sugestão'
	};
	let ocupado = $state(false);
	let exportando = $state(false);
	beforeNavigate(({ cancel }) => {
		if (ocupado) {
			cancel();
			toast.info('Aguarde a conclusão da ação antes de sair.');
		}
	});
	async function exportarSelecionadas() {
		if (ocupado || !quantidadeSelecionada) return;
		ocupado = exportando = true;
		progressoAcao = 'Preparando exportação…';
		try {
			const itens = await obterSelecionadas();
			const linhas: (string | number | null | undefined)[][] = [
				[
					'ID DJEN',
					'Data de disponibilização',
					'Tribunal',
					'Órgão',
					'Número do processo',
					'Partes',
					'Situação',
					'ID do processo',
					'ID do caso',
					'Texto completo',
					'Link do documento',
					'Link da certidão'
				]
			];
			// Limita as consultas simultâneas e só baixa quando todos os detalhes chegam.
			for (let inicio = 0; inicio < itens.length; inicio += 5) {
				const lote = itens.slice(inicio, inicio + 5);
				const detalhes = await Promise.all(
					lote.map((item) => api.get<AcervoDetalhe>(`djen/acervo/${item.id}`))
				);
				lote.forEach((item, indice) => {
					const detalhe = detalhes[indice];
					// Máscara CNJ evita que planilhas arredondem os 20 dígitos do processo.
					const numero = item.numero_processo.replace(
						/^(\d{7})(\d{2})(\d{4})(\d)(\d{2})(\d{4})$/,
						'$1-$2.$3.$4.$5.$6'
					);
					linhas.push([
						item.id_djen,
						formatDateOnly(item.data_disponibilizacao),
						item.sigla_tribunal,
						item.nome_orgao,
						numero,
						(item.partes ?? []).join(' · '),
						situacoes[item.situacao] ?? item.situacao,
						item.id_processo,
						item.id_caso,
						detalhe.texto_plano,
						detalhe.link,
						detalhe.link_certidao
					]);
				});
				progressoAcao = `Exportando: ${Math.min(inicio + 5, itens.length)} de ${itens.length} publicações…`;
			}
			const url = URL.createObjectURL(
				new Blob([gerarCsv(linhas)], { type: 'text/csv;charset=utf-8' })
			);
			const link = document.createElement('a');
			link.href = url;
			link.download = `publicacoes-djen-${new Date().toISOString().slice(0, 10)}.csv`;
			document.body.appendChild(link);
			link.click();
			link.remove();
			setTimeout(() => URL.revokeObjectURL(url), 1000);
			toast.success(`${itens.length} publicação(ões) exportada(s).`);
		} catch (err) {
			toast.error(
				mensagemDeErro(err, 'Não foi possível exportar as publicações. Tente novamente.')
			);
		} finally {
			ocupado = exportando = false;
		}
	}
	$effect(() => {
		dados;
		selecionados = [];
		todasDoFiltro = false;
		excluidos = [];
	});
	function separarNomes(valor: string): string[] {
		return [
			...new Set(
				valor
					.split(/[;\n]/)
					.map((n) => n.trim())
					.filter(Boolean)
			)
		];
	}
	const situacoes: Record<string, string> = {
		nao_importada: 'Não analisado',
		pendente: 'Não analisado',
		vinculada: 'Importado',
		descartada: 'Descartado'
	};
	function selecionar(id: number, valor: boolean) {
		if (todasDoFiltro) {
			excluidos = valor ? excluidos.filter((x) => x !== id) : [...new Set([...excluidos, id])];
			return;
		}
		selecionados = valor
			? [...new Set([...selecionados, id])]
			: selecionados.filter((x) => x !== id);
	}
	async function agir(acao: string, ids?: number[], parte: EscolhaParte | null = null) {
		if (ocupado) return;
		ocupado = true;
		let concluidas = 0;
		const criados: number[] = [];
		progressoAcao = 'Preparando ação…';
		try {
			const alvos = ids ?? (await obterSelecionadas()).map((item) => item.id_djen);
			const url = acao === 'importar' ? 'djen/busca-parte/importar' : `djen/acervo/${acao}`;
			for (let inicio = 0; inicio < alvos.length; inicio += 100) {
				const lote = alvos.slice(inicio, inicio + 100);
				const resposta = await api.post<Partial<ImportacaoBuscaParte>>(url, {
					ids: lote,
					...(acao === 'importar' ? corpoParte(parte) : {})
				});
				criados.push(...(resposta?.processos_criados ?? []));
				concluidas += lote.length;
				if (todasDoFiltro) excluidos = [...new Set([...excluidos, ...lote])];
				else selecionados = selecionados.filter((id) => !lote.includes(id));
				progressoAcao = `${concluidas} de ${alvos.length} publicações salvas…`;
			}
			selecionados = [];
			await refreshAll();
			toast.success('Alterações salvas.');
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível salvar.'));
			if (concluidas)
				toast.info(
					`${concluidas} publicações já foram salvas. As restantes continuam selecionadas.`
				);
		} finally {
			ocupado = false;
		}
		if (acao === 'importar') {
			await tick();
			manterFoco(titulo);
			// Depois de gravar e liberar a tela: sair dela interrompe a fila.
			await historico?.buscar(criados);
		}
	}
	let formulario = $state<HTMLFormElement>();
	let timer: ReturnType<typeof setTimeout>;
	onDestroy(() => clearTimeout(timer));
	async function filtrar() {
		clearTimeout(timer);
		if (ocupado || !formulario) return;
		const params = new URLSearchParams();
		for (const [chave, valor] of new FormData(formulario)) {
			if (chave === 'nomes') {
				for (const nome of separarNomes(String(valor))) params.append('nomes', nome);
			} else if (String(valor).trim()) params.set(chave, String(valor).trim());
		}
		params.set('per_page', page.url.searchParams.get('per_page') || '20');
		await goto(`?${params}`, { reset: false, replace: true });
	}
	function agendarFiltro(atraso = 500) {
		clearTimeout(timer);
		timer = setTimeout(async () => {
			await tick();
			await filtrar();
		}, atraso);
	}
	async function limparFiltros() {
		clearTimeout(timer);
		await goto(`?per_page=${dados.per_page}`, { reset: false });
	}
	async function removerFiltroSugestao() {
		const params = new URLSearchParams(page.url.search);
		params.delete('sugestao');
		params.delete('page');
		await goto(`?${params}`, { reset: false });
	}
	let confirmarDescarte = $state(false);
	function descartar() {
		// Filtrar pela sugestão e descartar em lote junta dois erros: pede confirmação.
		if (filtrandoSugestao) confirmarDescarte = true;
		else agir('descartar');
	}
</script>

<HistoricoCriados bind:this={historico} />

<div class="space-y-6">
	<header class="space-y-2">
		<h1 class="text-3xl font-bold" tabindex="-1" bind:this={titulo}>Publicações do DJEN</h1>
		<p class="text-muted-foreground">
			Todas as publicações capturadas ficam salvas para importar e trabalhar depois.
		</p>
	</header>
	<section class="space-y-4 rounded-lg border bg-card p-6" aria-label="Filtros de publicações">
		<form
			class="flex flex-wrap items-end gap-3"
			method="GET"
			bind:this={formulario}
			oninput={() => agendarFiltro()}
			onsubmit={(e) => {
				e.preventDefault();
				filtrar();
			}}
		>
			<fieldset disabled={ocupado} class="contents">
				<div class="w-full sm:w-64">
					<label for="djen-nome_parte" class="mb-1 block text-sm font-medium">
						Nome da parte
					</label><Input
						id="djen-nome_parte"
						name="nome_parte"
						value={page.url.searchParams.get('nome_parte') ?? ''}
						placeholder="Nome completo ou parte do nome"
					/>
				</div>
				<div class="w-full sm:w-80">
					<div class="mb-1 flex items-center gap-1 text-sm font-medium">
						<label for="djen-variacoes">Variações do nome</label>
						<Tooltip.Root>
							<Tooltip.Trigger
								type="button"
								aria-label="Como informar variações do nome"
								class="text-muted-foreground"
							>
								ⓘ
							</Tooltip.Trigger>
							<Tooltip.Content role="tooltip" class="max-w-xs">
								Separe por ponto e vírgula ou uma por linha. Busca qualquer um dos nomes, incluindo
								o nome da parte. Até 20 nomes no total.
							</Tooltip.Content>
						</Tooltip.Root>
					</div>
					<textarea
						id="djen-variacoes"
						name="nomes"
						class="block h-9 min-h-9 w-full rounded-md border bg-background px-3 py-1 text-sm"
						rows="1"
						value={page.url.searchParams.getAll('nomes').join('; ')}
						placeholder="Sigla; Nome por extenso…"></textarea>
				</div>
				<div class="w-full sm:w-40">
					<span class="mb-1 block text-sm font-medium">Polo da parte</span>
					<input type="hidden" name="polo" value={filtroPolo === 'todos' ? '' : filtroPolo} />
					<Select.Root
						type="single"
						bind:value={filtroPolo}
						disabled={ocupado}
						onValueChange={() => agendarFiltro(0)}
					>
						<Select.Trigger class="w-full" aria-label="Polo da parte">
							{filtroPolo === 'A' ? 'Ativo' : filtroPolo === 'P' ? 'Passivo' : 'Todos'}
						</Select.Trigger>
						<Select.Content>
							<Select.Item value="todos">Todos</Select.Item><Select.Item value="A">
								Ativo
							</Select.Item><Select.Item value="P">Passivo</Select.Item>
						</Select.Content>
					</Select.Root>
				</div>
				<div class="w-full sm:w-64">
					<label for="djen-numero_processo" class="mb-1 block text-sm font-medium">
						Número do processo
					</label><Input
						id="djen-numero_processo"
						name="numero_processo"
						value={page.url.searchParams.get('numero_processo') ?? ''}
						placeholder="Com ou sem máscara"
					/>
				</div>
				<div class="w-full sm:w-64">
					<label for="djen-oab" class="mb-1 block text-sm font-medium">OAB</label><Input
						id="djen-oab"
						name="oab"
						value={page.url.searchParams.get('oab') ?? ''}
						placeholder="Número ou número/UF"
					/>
				</div>

				<div class="w-full sm:w-[200px]">
					<span class="mb-1 block text-sm font-medium">Origem da consulta</span>
					<input type="hidden" name="fonte" value={filtroFonte === 'todos' ? '' : filtroFonte} />
					<Select.Root
						type="single"
						bind:value={filtroFonte}
						onValueChange={() => agendarFiltro(0)}
					>
						<Select.Trigger
							class="w-full data-[placeholder]:text-foreground"
							aria-label="Origem da consulta"
						>
							{fontes[filtroFonte] ?? 'Todas'}
						</Select.Trigger>
						<Select.Content>
							<Select.Item value="todos">Todas</Select.Item>
							{#each Object.entries(fontes) as [valor, nome]}<Select.Item value={valor}>
									{nome}
								</Select.Item>{/each}
						</Select.Content>
					</Select.Root>
				</div>
				{#if dados.origens?.length}
					<div class="w-full sm:w-64">
						<span class="mb-1 block text-sm font-medium">Origem (nome ou OAB)</span>
						<input
							type="hidden"
							name="origem_item"
							value={filtroOrigem === 'todos' ? '' : filtroOrigem}
						/>
						<Select.Root
							type="single"
							bind:value={filtroOrigem}
							onValueChange={() => agendarFiltro(0)}
						>
							<Select.Trigger
								class="w-full data-[placeholder]:text-foreground"
								aria-label="Filtrar por origem"
							>
								<span class="truncate">
									{filtroOrigem === 'todos'
										? 'Todas'
										: rotuloOrigem({
												tipo: filtroOrigem.split(':')[0] as 'nome' | 'oab',
												valor: filtroOrigem.slice(filtroOrigem.indexOf(':') + 1)
											})}
								</span>
							</Select.Trigger>
							<Select.Content>
								<Select.Item value="todos">Todas</Select.Item>
								{#each dados.origens as origem}<Select.Item
										value={`${origem.tipo}:${origem.valor}`}
									>
										{rotuloOrigem(origem)}
									</Select.Item>{/each}
							</Select.Content>
						</Select.Root>
					</div>
				{/if}
				<div class="w-full sm:w-56">
					<input type="hidden" name="tribunal" value={tribunais.join(',')} />
					<FiltroTribunais
						bind:value={tribunais}
						disabled={ocupado}
						onchange={() => agendarFiltro(0)}
					/>
				</div>
				<div class="w-full sm:w-auto">
					<label for="djen-inicio" class="mb-1 block text-sm font-medium">De</label>
					<Input
						id="djen-inicio"
						type="date"
						name="inicio"
						value={page.url.searchParams.get('inicio') ?? ''}
					/>
				</div>
				<div class="w-full sm:w-auto">
					<label for="djen-fim" class="mb-1 block text-sm font-medium">Até</label>
					<Input
						id="djen-fim"
						type="date"
						name="fim"
						value={page.url.searchParams.get('fim') ?? ''}
					/>
				</div>

				<div class="w-full sm:w-[220px]">
					<span class="mb-1 block text-sm font-medium">Situação</span>
					<input
						type="hidden"
						name="situacao"
						value={filtroSituacao === 'todos' ? '' : filtroSituacao}
					/>
					<Select.Root
						type="single"
						bind:value={filtroSituacao}
						onValueChange={() => agendarFiltro(0)}
					>
						<Select.Trigger class="w-full data-[placeholder]:text-foreground" aria-label="Situação">
							{situacoes[filtroSituacao] ?? 'Todas'}
						</Select.Trigger>
						<Select.Content>
							<Select.Item value="todos">Todas</Select.Item>
							{#each Object.entries(situacoes).filter(([k]) => k !== 'pendente') as [valor, nome]}<Select.Item
									value={valor}
								>
									{nome}
								</Select.Item>{/each}
						</Select.Content>
					</Select.Root>
				</div>
				{#if sugestaoAtiva}
					<div class="w-full sm:w-[220px]">
						<span class="mb-1 block text-sm font-medium">Sugestão</span>
						<input
							type="hidden"
							name="sugestao"
							value={filtroSugestao === 'todos' ? '' : filtroSugestao}
						/>
						<Select.Root
							type="single"
							bind:value={filtroSugestao}
							onValueChange={() => agendarFiltro(0)}
						>
							<Select.Trigger class="w-full" aria-label="Sugestão">
								{opcoesSugestao[filtroSugestao] ?? 'Todas'}
							</Select.Trigger>
							<Select.Content>
								{#each Object.entries(opcoesSugestao) as [valor, nome]}<Select.Item value={valor}>
										{nome}
									</Select.Item>{/each}
							</Select.Content>
						</Select.Root>
					</div>
					<div class="w-full sm:w-[240px]">
						<span class="mb-1 block text-sm font-medium">Ordem</span>
						<input
							type="hidden"
							name="ordem"
							value={filtroOrdem === 'sugestao' ? 'sugestao' : ''}
						/>
						<Select.Root
							type="single"
							bind:value={filtroOrdem}
							onValueChange={() => agendarFiltro(0)}
						>
							<Select.Trigger class="w-full" aria-label="Ordem">
								{filtroOrdem === 'sugestao' ? 'Sugestão de interesse primeiro' : 'Mais recentes'}
							</Select.Trigger>
							<Select.Content>
								<Select.Item value="recentes">Mais recentes</Select.Item><Select.Item
									value="sugestao"
								>
									Sugestão de interesse primeiro
								</Select.Item>
							</Select.Content>
						</Select.Root>
					</div>
				{/if}
				<Button type="button" variant="ghost" disabled={ocupado} onclick={limparFiltros}>
					Limpar filtros
				</Button>
			</fieldset>
		</form>
	</section>
	{#if filtrandoSugestao}
		<div
			role="status"
			class="flex flex-wrap items-center gap-2 rounded-lg border border-amber-300 bg-amber-50 px-4 py-2 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100"
		>
			<span>Filtrando pela sugestão do modelo, que erra.</span>
			<Button
				type="button"
				variant="link"
				class="h-auto p-0"
				disabled={ocupado}
				onclick={removerFiltroSugestao}
			>
				Remover filtro
			</Button>
		</div>
	{/if}
	{#if dados.sugestao?.atualizando}
		<p class="text-sm text-muted-foreground">
			Atualizando sugestões: publicações novas recebem a sugestão em alguns minutos.
		</p>
	{/if}
	<div class="flex flex-wrap items-end gap-3 rounded-lg border bg-card p-3">
		<span class="text-sm text-muted-foreground">
			{quantidadeSelecionada ? `${quantidadeSelecionada} selecionadas` : 'Nenhuma selecionada'}
		</span>
		<Button
			variant="outline"
			disabled={ocupado || !quantidadeSelecionada}
			onclick={exportarSelecionadas}
		>
			<Download class="size-4" />
			{exportando ? 'Exportando…' : 'Exportar selecionadas'}
		</Button>
		<ImportarLote
			itens={dados.items}
			{obterSelecionadas}
			{quantidadeSelecionada}
			{selecionados}
			total={dados.total}
			bind:ocupado
		/>
		<DicaAcao texto={DICA_DESCARTAR}>
			{#snippet children(props)}<Button
					{...props}
					variant="outline"
					disabled={ocupado || !quantidadeSelecionada}
					onclick={descartar}
				>
					Descartar
				</Button>{/snippet}
		</DicaAcao>
	</div>
	<p class="text-sm text-muted-foreground">
		{dados.total} publicações encontradas.
	</p>
	<label class="flex items-center gap-2 text-sm">
		<Checkbox
			disabled={ocupado || !dados.total}
			checked={dados.total > 0 && quantidadeSelecionada === dados.total}
			onCheckedChange={(checked) => selecionarTodas(checked === true)}
		/>Selecionar todas ({dados.total})
	</label>
	{#if ocupado && progressoAcao}<p role="status" class="text-sm text-muted-foreground">
			{progressoAcao}
		</p>{/if}
	<label class="flex items-center gap-2 text-sm">
		<Checkbox
			disabled={ocupado || !dados.items.length}
			checked={dados.items.length > 0 &&
				dados.items.every((i) => selecionadosVisiveis.includes(i.id_djen))}
			onCheckedChange={(checked) => {
				for (const item of dados.items) selecionar(item.id_djen, checked === true);
			}}
		/>Selecionar esta página
	</label>
	<PublicacoesTabela
		itens={dados.items}
		selecionados={selecionadosVisiveis}
		{ocupado}
		{selecionar}
		importar={(id, parte) => agir('importar', [id], parte)}
	/>
	<Paginacao
		total={dados.total}
		page={dados.page}
		per_page={dados.per_page}
		disabled={ocupado}
		tamanhos={true}
	/>
	<AlertDialog.Root bind:open={confirmarDescarte}>
		<AlertDialog.Content>
			<AlertDialog.Header>
				<AlertDialog.Title>
					Descartar {quantidadeSelecionada}
					{quantidadeSelecionada === 1 ? 'publicação' : 'publicações'}?
				</AlertDialog.Title>
				<AlertDialog.Description>
					Você filtrou pela sugestão do modelo, que erra: publicações que interessam podem estar
					entre elas. Cada descarte ensina o modelo no próximo treino.
				</AlertDialog.Description>
			</AlertDialog.Header>
			<AlertDialog.Footer>
				<AlertDialog.Cancel>Cancelar</AlertDialog.Cancel>
				<AlertDialog.Action
					onclick={() => {
						confirmarDescarte = false;
						agir('descartar');
					}}
				>
					Descartar {quantidadeSelecionada}
				</AlertDialog.Action>
			</AlertDialog.Footer>
		</AlertDialog.Content>
	</AlertDialog.Root>
</div>
