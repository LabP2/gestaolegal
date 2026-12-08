<script lang="ts">
	import { formatDateOnly, formatInstanteBrasilia } from '#lib/utils/date.ts';
	import { formatarCnj, mascararCnjParcial } from '#lib/utils/cnj.ts';
	import ProgressoBusca from '#lib/components/djen/progresso-busca.svelte';
	import { api } from '#lib/api-client.ts';
	import { definirUnidadeAtiva } from '#lib/stores/unidade.ts';
	import { goto, refreshAll } from '$app/navigation';
	import { page } from '$app/state';
	import { Button } from '#lib/components/ui/button/index.ts';
	import { Input } from '#lib/components/ui/input/index.ts';
	import * as Select from '#lib/components/ui/select/index.ts';
	import FiltrosBusca from '#lib/components/djen/filtros-busca.svelte';
	import Search from '@lucide/svelte/icons/search';
	import CircleHelp from '@lucide/svelte/icons/circle-help';
	import History from '@lucide/svelte/icons/history';
	import * as Dialog from '#lib/components/ui/dialog/index.ts';
	import { BUSCA_PARTE_MAX_DIAS } from '#lib/types/index.ts';
	import BuscaParte from '#lib/components/djen/busca-parte.svelte';
	import AjudaBotao from '#lib/components/djen/ajuda-botao.svelte';
	import { MAX_TRIBUNAIS } from '#lib/utils/tribunais-djen.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { toast } from 'svelte-sonner';
	import Paginacao from '#lib/components/paginacao.svelte';
	import { Badge } from '#lib/components/ui/badge/index.ts';
	import type { Monitoramento, LogsMonitoramento, PaginaMonitoramentos } from '#lib/types/djen.ts';
	import type { PageProps } from './$types';
	let { data }: PageProps = $props();
	const abas = [
		{ id: 'oab', nome: 'OAB' },
		{ id: 'parte', nome: 'Nome da Parte' },
		{ id: 'processo', nome: 'Número do Processo' },
		{ id: 'logs', nome: 'Logs de varredura' }
	];
	const aba = $derived(page.url.searchParams.get('aba') || 'oab');
	type ModoProcesso = 'historico' | 'periodo';
	const MODOS: Record<ModoProcesso, string> = {
		historico: 'Histórico disponível',
		periodo: 'Só um período'
	};
	let modoProcesso = $state<ModoProcesso>('historico');
	const historicoProcesso = $derived(aba === 'processo' && modoProcesso === 'historico');
	// Aviso persistente: o toast some, e o teto quer dizer cobertura não confirmada.
	let tetoAtingido = $state(false);
	type ResultadoBusca = {
		status: string;
		encontradas: number;
		vinculadas: number;
		teto_atingido?: boolean;
	};
	let valor = $state('');
	let tribunais = $state<string[]>([]);
	let ocupado = $state(false);
	let ajudaAberta = $state(false);
	let parteOcupada = $state(false);
	const bloqueado = $derived(ocupado || parteOcupada);
	let buscaEmAndamento = $state<string | null>(null);
	let de = $state(new Date(Date.now() - 6 * 86400000).toLocaleDateString('en-CA'));
	let ate = $state(new Date().toLocaleDateString('en-CA'));
	let logs = $state<LogsMonitoramento>({
		items: [],
		total: 0,
		page: 1,
		per_page: 30,
		retencao_dias: 90
	});
	let status = $state('todos');
	let origem = $state('todos');
	let modo = $state('todos');
	let logDe = $state('');
	let logAte = $state('');
	let logUnidade = $state<number | undefined>(undefined);
	$effect(() => {
		logs = data.logs;
	});
	const itens = $derived(data.monitoramentos.items);
	const tipoAba = $derived(aba as Monitoramento['tipo']);
	const totalAtivos = $derived(data.monitoramentos.ativos[tipoAba] ?? 0);
	const totalGeral = $derived(
		Object.values(data.monitoramentos.totais).reduce((soma, n) => soma + n, 0)
	);
	// "Buscar todos" cobre todos os itens ativos da aba, não só a página exibida.
	async function ativosDaAba() {
		const lista: Monitoramento[] = [];
		for (let pagina = 1; ; pagina++) {
			const r = await api.get<PaginaMonitoramentos>(
				`djen/monitoramentos?tipo=${aba}&ativo=true&per_page=100&page=${pagina}`
			);
			lista.push(...r.items);
			if (!r.items.length || pagina * r.per_page >= r.total) return lista;
		}
	}
	type Filtros = { tribunais: string[]; de: string; ate: string; modo: ModoProcesso };
	function corpo(
		item?: Monitoramento,
		f: Filtros = { tribunais: [...tribunais], de, ate, modo: modoProcesso }
	) {
		const tipo = item?.tipo || aba;
		const base = {
			tipo,
			valor: item?.valor || valor,
			...(item ? { unidade_id: item.unidade_id } : {})
		};
		if (tipo === 'processo' && f.modo === 'historico') return { ...base, historico_completo: true };
		// Processo não leva tribunal: o CNJ não limita quais tribunais publicam sobre ele.
		return { ...base, tribunais: tipo === 'processo' ? [] : f.tribunais, de: f.de, ate: f.ate };
	}
	const resumoLote = $derived(
		[
			`${totalAtivos} ${totalAtivos === 1 ? 'item ativo' : 'itens ativos'}`,
			historicoProcesso
				? 'histórico disponível no DJEN'
				: `período de ${formatDateOnly(de)} a ${formatDateOnly(ate)}`,
			aba !== 'processo' && tribunais.length ? tribunais.join(', ') : 'todos os tribunais'
		].join(' · ')
	);
	const MENSAGEM_TETO =
		'O DJEN devolve no máximo 10 mil resultados por consulta e esse teto foi atingido: parte das publicações pode ter ficado de fora. Reduza o período.';
	async function cadastrar() {
		ocupado = true;
		try {
			await api.post('djen/monitoramentos', corpo());
			toast.success('Item adicionado ao monitoramento');
			valor = '';
			await refreshAll();
		} catch (e) {
			toast.error(mensagemDeErro(e, 'Não foi possível cadastrar'));
		} finally {
			ocupado = false;
		}
	}
	async function buscar(item?: Monitoramento) {
		if (bloqueado) return;
		const pedido = corpo(item);
		const numeroConsultado = pedido.valor.replace(/\D/g, '');
		ocupado = true;
		buscaEmAndamento =
			('historico_completo' in pedido ? 'todo o histórico de ' : '') + formatarCnj(pedido.valor);
		try {
			const resultado = await api.post<ResultadoBusca[]>('djen/monitoramentos/buscar', pedido);
			tetoAtingido = resultado.some((r) => r.teto_atingido);
			const n = resultado.reduce((total, r) => total + r.encontradas, 0);
			const vinculadas = resultado.reduce((total, r) => total + (r.vinculadas ?? 0), 0);
			if (n === 0 && resultado.some((r) => r.status === 'erro'))
				toast.error(
					'Não foi possível consultar o DJEN. Tente novamente; o motivo está em Logs de varredura.'
				);
			else if (tetoAtingido) toast.warning(MENSAGEM_TETO);
			else if (resultado.some((r) => r.status !== 'ok'))
				toast.warning(`Busca incompleta. ${n} resultados recebidos. Consulte os logs.`);
			else
				toast.success(
					`Busca concluída: ${n} resultados salvos; ${vinculadas} publicação(ões) vinculada(s) automaticamente.`
				);
			if (pedido.tipo === 'processo' && resultado.every((r) => r.status === 'ok')) {
				if (item) definirUnidadeAtiva(item.unidade_id);
				await goto(`/djen?numero_processo=${encodeURIComponent(numeroConsultado)}`, {
					refreshAll: true
				});
			} else {
				await refreshAll();
			}
		} catch (e) {
			toast.error(mensagemDeErro(e, 'Não foi possível consultar'));
		} finally {
			ocupado = false;
			buscaEmAndamento = null;
		}
	}
	async function buscarTodos() {
		if (bloqueado || !totalAtivos) return;
		ocupado = true;
		// Congela a lista e os filtros: mudanças na tela não alteram o lote em curso.
		const filtros: Filtros = { tribunais: [...tribunais], de, ate, modo: modoProcesso };
		let fila: ReturnType<typeof corpo>[];
		try {
			fila = (await ativosDaAba()).map((item) => corpo(item, filtros));
		} catch (e) {
			toast.error(mensagemDeErro(e, 'Não foi possível carregar os itens ativos'));
			ocupado = false;
			return;
		}
		let encontradas = 0;
		let vinculadas = 0;
		let falhas = 0;
		tetoAtingido = false;
		try {
			for (const [indice, pedido] of fila.entries()) {
				buscaEmAndamento = `item ${indice + 1} de ${fila.length}: ${formatarCnj(pedido.valor)}`;
				try {
					const resultados = await api.post<ResultadoBusca[]>('djen/monitoramentos/buscar', pedido);
					if (resultados.some((r) => r.teto_atingido)) tetoAtingido = true;
					encontradas += resultados.reduce((n, r) => n + r.encontradas, 0);
					vinculadas += resultados.reduce((n, r) => n + (r.vinculadas ?? 0), 0);
					if (resultados.some((r) => r.status !== 'ok')) falhas++;
				} catch {
					falhas++;
				}
			}
			const resumo = `${fila.length} itens consultados: ${encontradas} resultados recebidos; ${vinculadas} publicações vinculadas automaticamente.`;
			if (tetoAtingido) toast.warning(`${resumo} ${MENSAGEM_TETO}`);
			else if (falhas)
				toast.warning(
					`${resumo} ${falhas} item(ns) com falha ou consulta incompleta. Consulte os logs e tente novamente.`
				);
			else toast.success(resumo);
			await refreshAll();
		} catch (e) {
			toast.error(mensagemDeErro(e, 'Não foi possível atualizar a lista após a busca'));
		} finally {
			ocupado = false;
			buscaEmAndamento = null;
		}
	}

	async function alterar(item: Monitoramento, remover = false) {
		ocupado = true;
		try {
			if (remover) await api.delete(`djen/monitoramentos/${item.id}`);
			else await api.patch(`djen/monitoramentos/${item.id}`, { ativo: !item.ativo });
			toast.success(
				remover ? 'Monitoramento removido; publicações preservadas' : 'Monitoramento atualizado'
			);
			await refreshAll();
		} catch (e) {
			toast.error(mensagemDeErro(e, 'Não foi possível atualizar'));
		} finally {
			ocupado = false;
		}
	}
	async function filtrarLogs(pagina = 1) {
		ocupado = true;
		try {
			const p = new URLSearchParams({ page: String(pagina) });
			for (const [k, v] of Object.entries({
				status,
				origem,
				modo,
				de: logDe,
				ate: logAte,
				unidade_id: logUnidade ? String(logUnidade) : ''
			}))
				if (v && v !== 'todos') p.set(k, v);
			logs = await api.get<LogsMonitoramento>(`djen/monitoramentos/logs?${p}`);
		} catch (e) {
			toast.error(mensagemDeErro(e, 'Não foi possível carregar os logs'));
		} finally {
			ocupado = false;
		}
	}
	function unidadeNome(id: number) {
		return data.me.unidades?.find((u) => u.id === id)?.nome || `Unidade ${id}`;
	}
</script>

{#if buscaEmAndamento !== null}
	<ProgressoBusca detalhe={`Consultando ${buscaEmAndamento} e salvando as publicações.`} />
{/if}

<div class="space-y-6">
	<div>
		<div class="flex flex-wrap items-center gap-2">
			<h1 class="text-2xl font-semibold">Monitoramento do DJEN</h1>
			<Button
				variant="ghost"
				size="icon"
				aria-label="Ajuda sobre o monitoramento"
				title="Ajuda"
				onclick={() => (ajudaAberta = true)}
			>
				<CircleHelp class="size-5" />
			</Button>
			<Button variant="outline" size="sm" href="/djen/monitoramento/execucoes" class="ml-auto">
				<History /> Ver execuções
			</Button>
		</div>
		<p class="text-muted-foreground">
			Rotina diária: 04h ({data.logs.agendamento?.janela_dias ?? 7} dias), 10h e 16h ({data.logs
				.agendamento?.janela_diurna_dias ?? 3} dias), horário de Brasília. As buscas preservam as decisões
			anteriores.
		</p>
	</div>
	{#if data.logs.agendamento?.habilitado === false}
		<p class="rounded-lg border bg-muted p-3 text-sm">
			O monitoramento automático está desligado neste ambiente. As buscas manuais continuam
			disponíveis.
		</p>
	{/if}

	<nav aria-label="Tipos de monitoramento" class="flex flex-wrap gap-2 border-b pb-3">
		{#each abas as item}<Button
				variant={aba === item.id ? 'default' : 'outline'}
				href={`/djen/monitoramento?aba=${item.id}`}
			>
				{item.nome}
			</Button>{/each}
	</nav>
	{#if aba !== 'logs'}
		{#if aba === 'parte'}<BuscaParte
				data={{ me: data.me }}
				monitoramento
				ocupadoExterno={ocupado}
				onOcupado={(valor) => (parteOcupada = valor)}
				onFiltros={(f) => {
					de = f.de;
					ate = f.ate;
					tribunais = f.tribunais;
				}}
			/>{:else}
			<div class="space-y-6">
				<div>
					<p class="text-muted-foreground">
						Todas as publicações recebidas são salvas no acervo, mesmo sem importação ou
						classificação.
					</p>
				</div>
				<form
					class="space-y-4 rounded-lg border bg-card p-6"
					onsubmit={(event) => {
						event.preventDefault();
						if (valor.trim()) void buscar();
					}}
				>
					<div class="flex flex-wrap items-end gap-3">
						<div class="w-full min-w-0 flex-1 sm:min-w-72">
							<label for="monitoramento-item" class="mb-1 block text-sm font-medium">
								{aba === 'oab' ? 'OAB (número/UF)' : 'Número CNJ'}
							</label>
							<Input
								id="monitoramento-item"
								bind:value={
									() => valor, (v: string) => (valor = aba === 'oab' ? v : mascararCnjParcial(v))
								}
								placeholder={aba === 'oab' ? '123456/MG' : '0000000-00.0000.0.00.0000'}
							/>
						</div>
						{#if aba === 'processo'}<div>
								<span class="mb-1 block text-sm font-medium">Modo da busca</span>
								<Select.Root type="single" bind:value={modoProcesso}>
									<Select.Trigger class="w-52" aria-label="Modo da busca">
										{MODOS[modoProcesso]}
									</Select.Trigger>
									<Select.Content>
										{#each Object.entries(MODOS) as [id, nome] (id)}<Select.Item value={id}>
												{nome}
											</Select.Item>{/each}
									</Select.Content>
								</Select.Root>
							</div>{/if}
						<div class="flex items-center gap-1">
							<Button type="submit" disabled={bloqueado || !valor.trim()}>
								<Search class="mr-2 h-4 w-4" />{buscaEmAndamento ? 'Consultando…' : 'Buscar agora'}
							</Button>
							<AjudaBotao
								acao="Buscar agora"
								texto={aba === 'oab'
									? `Consulta só a OAB digitada, no período (máximo de ${BUSCA_PARTE_MAX_DIAS} dias) e nos tribunais escolhidos.`
									: `Consulta só o processo digitado, em todos os tribunais. “Histórico disponível” traz todo o histórico dele no DJEN, sem filtro de data; “Só um período” traz apenas o período escolhido (máximo de ${BUSCA_PARTE_MAX_DIAS} dias).`}
							/>
						</div>
					</div>
					<div class="flex flex-wrap items-end gap-3">
						<FiltrosBusca
							bind:de
							bind:ate
							bind:tribunais
							unidades={data.me.unidades}
							comTribunais={aba !== 'processo'}
							comPeriodo={!historicoProcesso}
						/>
						<Button
							type="button"
							variant="outline"
							disabled={bloqueado || !valor.trim()}
							onclick={cadastrar}
						>
							Adicionar ao monitoramento
						</Button>
					</div>
					<p class="text-xs text-muted-foreground">
						{#if aba === 'oab'}Período de até {BUSCA_PARTE_MAX_DIAS} dias, contando início e fim, e até
							{MAX_TRIBUNAIS} tribunais por busca. Sem tribunal marcado, busca em todos. Na rotina automática,
							OABs consultam todos os tribunais.{:else}O processo é consultado em todos os
							tribunais: o CNJ não limita quais tribunais publicam sobre ele. O CNJ da lista abre os
							detalhes quando há um processo cadastrado na mesma unidade.{/if}
					</p>
				</form>
			</div>
		{/if}
		<section class="space-y-3 rounded-lg border bg-card p-6">
			<div class="flex flex-wrap items-center gap-2">
				<h2 class="text-lg font-semibold">Itens monitorados</h2>
				<Badge variant="secondary" title="Itens monitorados nesta aba">
					{data.monitoramentos.total}
				</Badge>
				<span class="text-sm text-muted-foreground">
					{totalAtivos} ativos · {totalGeral} em todas as abas
				</span>
				<div class="flex items-center gap-1 sm:ml-auto">
					<Button variant="outline" disabled={bloqueado || !totalAtivos} onclick={buscarTodos}>
						Buscar itens ativos desta aba
					</Button>
					<AjudaBotao
						acao="Buscar itens ativos desta aba"
						texto={aba === 'processo'
							? 'Consulta, um por um, todos os processos ativos desta aba, em todos os tribunais, no modo de busca escolhido no formulário.'
							: `Consulta, um por um, todos os itens ativos desta aba, usando o mesmo período (máximo de ${BUSCA_PARTE_MAX_DIAS} dias) e os tribunais do formulário.`}
					/>
				</div>
			</div>
			<p class="text-sm text-muted-foreground">
				Escopo do lote: {resumoLote}. Cada item usa a própria unidade. Pausar ou remover mantém as
				publicações.
			</p>
			{#if tetoAtingido}<p
					role="alert"
					class="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100"
				>
					{MENSAGEM_TETO}
				</p>{/if}
			{#each itens as item}<div
					class="flex flex-wrap items-center justify-between gap-3 border-b py-3"
				>
					<div>
						{#if item.tipo === 'processo' && item.processo_id}
							<a
								class="font-semibold text-primary underline-offset-4 hover:underline"
								href={`/processos/${item.processo_id}`}
								onclick={() => definirUnidadeAtiva(item.unidade_id)}
							>
								{formatarCnj(item.valor)}
							</a>
						{:else}<strong>{formatarCnj(item.valor)}</strong>{/if}
						<p class="text-sm text-muted-foreground">
							{unidadeNome(item.unidade_id)} · {item.ativo ? 'Ativo' : 'Pausado'}{item.automatico
								? ' · Cadastro automático'
								: ''}
						</p>
						<p class="text-sm">
							{item.tribunais.join(', ') || 'Todos os tribunais'} · Último sucesso: {item.ultimo_sucesso ||
								'Ainda não consultado'}
						</p>
					</div>
					<div class="flex flex-wrap gap-2">
						<Button size="sm" variant="outline" disabled={bloqueado} onclick={() => buscar(item)}>
							Buscar agora
						</Button><Button
							size="sm"
							variant="outline"
							disabled={bloqueado}
							onclick={() => alterar(item)}
						>
							{item.ativo ? 'Pausar' : 'Retomar'}
						</Button><Button
							size="sm"
							variant="ghost"
							disabled={bloqueado}
							onclick={() => alterar(item, true)}
						>
							Remover
						</Button>
					</div>
				</div>{:else}<p class="text-muted-foreground">Nenhum item monitorado nesta aba.</p>{/each}
			{#if data.monitoramentos.total > data.monitoramentos.per_page}<Paginacao
					total={data.monitoramentos.total}
					page={data.monitoramentos.page}
					per_page={data.monitoramentos.per_page}
					disabled={bloqueado}
				/>{/if}
		</section>
	{:else}
		<section class="space-y-4 rounded-lg border bg-card p-6">
			<h2 class="text-lg font-semibold">Logs de varredura</h2>
			<p class="text-muted-foreground">
				Histórico mantido por {logs.retencao_dias} dias. Horários de Brasília.
			</p>
			<div class="flex flex-wrap items-end gap-3">
				<label>De<Input type="date" bind:value={logDe} /></label><label>
					Até<Input type="date" bind:value={logAte} />
				</label>
				<Select.Root type="single" bind:value={status}>
					<Select.Trigger aria-label="Status">
						{status === 'todos' ? 'Todos os status' : status}
					</Select.Trigger><Select.Content>
						{#each ['todos', 'aguardando', 'executando', 'ok', 'parcial', 'erro', 'interrompida'] as v}<Select.Item
								value={v}
							>
								{v}
							</Select.Item>{/each}
					</Select.Content>
				</Select.Root>
				<Select.Root type="single" bind:value={origem}>
					<Select.Trigger aria-label="Tipo">
						{origem === 'todos' ? 'Todos os tipos' : origem}
					</Select.Trigger><Select.Content>
						{#each ['todos', 'oab', 'parte', 'processo'] as v}<Select.Item value={v}>
								{v}
							</Select.Item>{/each}
					</Select.Content>
				</Select.Root>
				<Select.Root type="single" bind:value={modo}>
					<Select.Trigger aria-label="Execução">
						{modo === 'todos' ? 'Manual e automática' : modo}
					</Select.Trigger><Select.Content>
						{#each ['todos', 'manual', 'automatico'] as v}<Select.Item value={v}>
								{v}
							</Select.Item>{/each}
					</Select.Content>
				</Select.Root>
				<Input
					aria-label="ID da unidade"
					placeholder="ID da unidade"
					type="number"
					bind:value={logUnidade}
					class="w-40"
				/>
				<Button disabled={bloqueado} onclick={() => filtrarLogs()}>Filtrar / atualizar</Button>
			</div>
			{#each logs.items as log}<details class="rounded border p-3">
					<summary class="cursor-pointer">
						{formatInstanteBrasilia(log.inicio)} · {log.origem} · {log.modo} · {log.status} · {log.encontradas}
						encontradas / {log.novas} novas
					</summary>
					<div class="mt-3 space-y-1 text-sm">
						<p>{unidadeNome(log.unidade_id)} · Execução: {log.execucao_id || 'Avulsa'}</p>
						<p>
							Fim: {formatInstanteBrasilia(log.fim)} · Duração: {log.duracao_segundos === null
								? 'Em andamento'
								: `${log.duracao_segundos}s`}
						</p>
						{#each Object.entries(log.parametros) as [chave, valor]}<p>
								{chave}: {valor == null ? 'Todos' : formatarCnj(String(valor))}
							</p>{/each}{#if log.mensagem}<p class="text-destructive">{log.mensagem}</p>{/if}
					</div>
				</details>{:else}<p>Nenhuma consulta encontrada.</p>{/each}
			<div class="flex items-center gap-3">
				<Button
					variant="outline"
					disabled={bloqueado || logs.page <= 1}
					onclick={() => filtrarLogs(logs.page - 1)}
				>
					Anterior
				</Button><span>{logs.total} consultas · Página {logs.page}</span><Button
					variant="outline"
					disabled={bloqueado || logs.page * logs.per_page >= logs.total}
					onclick={() => filtrarLogs(logs.page + 1)}
				>
					Próxima
				</Button>
			</div>
		</section>
	{/if}
</div>

<Dialog.Root bind:open={ajudaAberta}>
	<Dialog.Content class="sm:max-w-lg">
		<Dialog.Header>
			<Dialog.Title>Como funciona o monitoramento</Dialog.Title>
			<Dialog.Description>
				O que vale na busca manual e o que vale no cadastro e na rotina automática.
			</Dialog.Description>
		</Dialog.Header>
		<div class="space-y-3 text-sm">
			<p class="font-semibold">Busca manual (“Buscar agora” e “Buscar itens ativos desta aba”)</p>
			<p>
				<strong>OAB e nome da parte:</strong> usam o período (até {BUSCA_PARTE_MAX_DIAS} dias) e os tribunais
				do formulário. Sem tribunal marcado, a busca abrange todos. Cada tribunal marcado gera uma consulta
				separada: marcar TJMG e TRT3 faz duas consultas.
			</p>
			<p>
				<strong>Número do processo:</strong> sempre em todos os tribunais. “Histórico disponível” traz
				todo o histórico do processo no DJEN; “Só um período” traz apenas o período escolhido.
			</p>
			<p class="font-semibold">Cadastro e rotina automática</p>
			<p>
				<strong>Nome da parte:</strong> para monitorar, selecionar ao menos um tribunal é obrigatório,
				e a rotina consulta só os tribunais cadastrados. Isso evita trazer publicações de homônimos do
				país inteiro e estourar o limite de páginas da API. Se o mesmo nome for monitorado mais de uma
				vez com tribunais diferentes (por exemplo, em unidades diferentes), a rotina consulta a união
				desses tribunais.
			</p>
			<p>
				<strong>OAB e número do processo:</strong> o monitoramento não guarda tribunal; a rotina consulta
				todos os tribunais. Processos são consultados sem filtro de data.
			</p>
			<p>
				<strong>Horários:</strong> às 04h (últimos {data.logs.agendamento?.janela_dias ?? 7} dias), 10h
				e 16h (últimos {data.logs.agendamento?.janela_diurna_dias ?? 3} dias), horário de Brasília. Processos
				ativos dos casos entram no monitoramento automaticamente.
			</p>
		</div>
		<Dialog.Footer>
			<Button onclick={() => (ajudaAberta = false)}>Entendi</Button>
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>
