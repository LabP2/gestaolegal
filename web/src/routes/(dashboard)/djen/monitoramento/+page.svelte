<script lang="ts">
	import { untrack } from 'svelte';
	import { formatDateOnly, formatInstanteBrasilia } from '#lib/utils/date.ts';
	import { formatarCnj, mascararCnjParcial } from '#lib/utils/cnj.ts';
	import ProgressoBusca from '#lib/components/djen/progresso-busca.svelte';
	import Abas from '#lib/components/abas.svelte';
	import { api } from '#lib/api-client.ts';
	import { definirUnidadeAtiva, soConsulta, TODAS, unidadeAtiva } from '#lib/stores/unidade.ts';
	import { afterNavigate, beforeNavigate, goto } from '$app/navigation';
	import { navigating, page } from '$app/state';
	import { Button, buttonVariants } from '#lib/components/ui/button/index.ts';
	import { Input } from '#lib/components/ui/input/index.ts';
	import * as Select from '#lib/components/ui/select/index.ts';
	import FiltrosBusca from '#lib/components/djen/filtros-busca.svelte';
	import DateRangePicker from '#lib/components/date-range-picker.svelte';
	import Search from '@lucide/svelte/icons/search';
	import CircleHelp from '@lucide/svelte/icons/circle-help';
	import History from '@lucide/svelte/icons/history';
	import * as Dialog from '#lib/components/ui/dialog/index.ts';
	import { BUSCA_PARTE_MAX_DIAS } from '#lib/types/index.ts';
	import AjudaBotao from '#lib/components/djen/ajuda-botao.svelte';
	import VincularParte from '#lib/components/djen/vincular-parte.svelte';
	import { MAX_TRIBUNAIS } from '#lib/utils/tribunais-djen.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { ApiException } from '#lib/types/api-response.ts';
	import {
		buscarPorJanelas,
		erroPeriodoBusca,
		janelasBusca,
		linkAcervoBusca,
		periodoPadraoBusca,
		proximaVarredura,
		resumoBuscaDjen,
		somar,
		type ResultadoBusca,
		type ResumoBusca
	} from '#lib/utils/djen-busca.ts';
	import { toast } from 'svelte-sonner';
	import Paginacao from '#lib/components/paginacao.svelte';
	import type { Monitoramento, LogsMonitoramento, PaginaMonitoramentos } from '#lib/types/djen.ts';
	import type { PageProps } from './$types';
	let { data }: PageProps = $props();

	const ABAS = [
		{ id: 'buscar', nome: 'Buscar agora' },
		{ id: 'monitorados', nome: 'Monitorados' },
		{ id: 'logs', nome: 'Logs de varredura' }
	];
	const TIPOS = [
		{ id: 'parte', nome: 'Nome da parte' },
		{ id: 'oab', nome: 'OAB' },
		{ id: 'processo', nome: 'Número do processo' }
	];
	type Tipo = Monitoramento['tipo'];
	const aba = $derived(data.aba);
	const tipo = $derived(data.tipo);
	// Trocar de aba ou de tipo volta à primeira página e limpa o que foi preenchido.
	function urlCom(valores: Record<string, string>) {
		const url = new URL(page.url.href);
		for (const chave of ['page', 'valor', 'tribunal', ...FILTROS]) url.searchParams.delete(chave);
		for (const [chave, v] of Object.entries(valores)) url.searchParams.set(chave, v);
		// Sem `aba`, "Todas as unidades" abre Monitorados; a busca pede uma unidade.
		if (url.searchParams.get('aba') === 'buscar' && $unidadeAtiva !== TODAS)
			url.searchParams.delete('aba');
		return url.pathname + url.search;
	}
	function urlBusca(item: Monitoramento) {
		const p = new URLSearchParams({ tipo: item.tipo, valor: item.valor });
		item.tribunais.forEach((t) => p.append('tribunal', t));
		return `/djen/monitoramento?${p}`;
	}
	const unidadeNome = (id: number) =>
		data.me.unidades?.find((u) => u.id === id)?.nome || `Unidade ${id}`;
	const agendamentoLigado = $derived(data.logs.agendamento?.habilitado !== false);
	const MENSAGEM_TETO =
		'O DJEN devolve no máximo 10 mil resultados por consulta e esse teto foi atingido: parte das publicações pode ter ficado de fora. Reduza o período.';
	let ajudaAberta = $state(false);
	let ocupado = $state(false);
	let buscaEmAndamento = $state<string | null>(null);

	// --- Buscar agora --------------------------------------------------------
	type ModoProcesso = 'historico' | 'periodo';
	const MODOS: Record<ModoProcesso, string> = {
		historico: 'Histórico disponível',
		periodo: 'Só um período'
	};
	let modoProcesso = $state<ModoProcesso>('historico');
	let valor = $state('');
	let tribunais = $state<string[]>([]);
	const padrao = periodoPadraoBusca();
	let de = $state(padrao.de);
	let ate = $state(padrao.ate);
	// O pedido fica guardado como foi feito: repetir e monitorar usam ele, não o formulário atual.
	type Pedido = {
		tipo: Tipo;
		valor: string;
		tribunais: string[];
		historico: boolean;
		unidade_id?: number;
		de?: string;
		ate?: string;
	};
	type Resumo = ResumoBusca &
		Pedido & { repeticao: boolean; monitorado?: 'ja' | 'adicionado' | 'incerto' };
	let resumo = $state<Resumo | null>(null);
	// "Buscar agora" de um item monitorado chega pela URL, já preenchido.
	// Só uma navegação nova (outra URL) refaz o formulário: o refresh de dados,
	// como o da troca de unidade, não apaga o resultado de uma busca concluída.
	const enderecoBusca = $derived(page.url.search);
	$effect(() => {
		const p = new URLSearchParams(enderecoBusca);
		const v = p.get('valor') ?? '';
		valor = untrack(() => tipo) === 'processo' ? mascararCnjParcial(v) : v;
		tribunais = p.getAll('tribunal');
		resumo = null;
		tentouMonitorar = false;
		erroValor = '';
	});
	const historico = $derived(tipo === 'processo' && modoProcesso === 'historico');
	const erroPeriodo = $derived(historico ? '' : erroPeriodoBusca(de, ate));

	// `repetir`: só as janelas que falharam na busca anterior, com o pedido dela.
	async function buscar(event?: SubmitEvent, repetir?: [string, string][]) {
		event?.preventDefault();
		if (ocupado) return;
		let p: Pedido;
		if (repetir && resumo) {
			const { tipo, valor, tribunais, historico, unidade_id, de, ate } = resumo;
			p = { tipo, valor, tribunais, historico, unidade_id, de, ate };
		} else {
			const alvo = valor.trim();
			if (!alvo || erroPeriodo) return;
			// A unidade é fixada no início: trocar a ativa no meio não divide a busca entre acervos.
			const ativa = $unidadeAtiva;
			p = {
				tipo,
				valor: alvo,
				tribunais: tipo === 'processo' ? [] : [...tribunais],
				historico,
				...(historico ? {} : { de, ate }),
				...(typeof ativa === 'number' ? { unidade_id: ativa } : {})
			};
		}
		const unidade = p.unidade_id === undefined ? {} : { unidade_id: p.unidade_id };
		ocupado = true;
		resumo = null;
		let total: ResumoBusca;
		try {
			if (p.historico) {
				buscaEmAndamento = `todo o histórico de ${formatarCnj(p.valor)}`;
				total = { encontradas: 0, novas: 0, vinculadas: 0, falhas: [], teto: false, erro: false };
				try {
					const r = await api.post<ResultadoBusca[]>('djen/monitoramentos/buscar', {
						tipo: p.tipo,
						valor: p.valor,
						...unidade,
						historico_completo: true
					});
					somar(total, r);
					if (r.some((x) => x.status !== 'ok')) total.falhas.push(['', '']);
				} catch (e) {
					total.erro = true;
					total.falhas.push(['', '']);
					toast.error(mensagemDeErro(e, 'Não foi possível consultar'));
				}
			} else {
				const fila = repetir ?? janelasBusca(p.de!, p.ate!);
				total = await buscarPorJanelas(
					{ tipo: p.tipo, valor: p.valor, tribunais: p.tribunais, ...unidade },
					fila,
					(indice, [inicio, fim]) =>
						(buscaEmAndamento = `${formatarCnj(p.valor)}, período ${indice + 1} de ${fila.length}: ${formatDateOnly(inicio)} a ${formatDateOnly(fim)}`),
					([inicio], e) =>
						toast.error(mensagemDeErro(e, `Falha no período de ${formatDateOnly(inicio)}.`))
				);
			}
			resumo = { ...total, ...p, repeticao: !!repetir };
			void conferirMonitorado(resumo);
			if (total.erro && total.encontradas === 0)
				toast.error(
					'Não foi possível consultar o DJEN. Tente novamente; o motivo está em Logs de varredura.'
				);
			else if (total.falhas.length)
				toast.warning(
					`Busca incompleta. ${total.encontradas} resultados recebidos. Consulte os logs.`
				);
		} finally {
			ocupado = false;
			buscaEmAndamento = null;
		}
	}

	// Monitorar nome pede tribunal; OAB e processo são monitorados em todos.
	let monitorando = $state(false);
	let tribunaisMonitor = $state<string[]>([]);
	let tentouMonitorar = $state(false);
	// A API normaliza e procura o item na unidade da busca, não na ativa agora.
	// Falha não é ausência: "incerto" mantém a inclusão, que a API recusa se já existir.
	async function conferirMonitorado(r: Resumo) {
		if (r.unidade_id === undefined) return;
		const q = new URLSearchParams({ tipo: r.tipo, valor: r.valor, per_page: '1' });
		try {
			const pagina = await api.get<PaginaMonitoramentos>(`djen/monitoramentos?${q}`, {
				headers: { 'X-Unidade-Id': String(r.unidade_id) }
			});
			if (pagina.total) r.monitorado ??= 'ja';
		} catch {
			r.monitorado ??= 'incerto';
		}
	}
	async function monitorarResumo(r: Resumo, lista: string[]) {
		const res = await monitorar(r, lista);
		if (res === 'ok' || res === 'ja') {
			r.monitorado = res === 'ok' ? 'adicionado' : 'ja';
			monitorando = false;
		}
	}
	function pedirMonitoramento(r: Resumo) {
		if (r.tipo !== 'parte') return monitorarResumo(r, []);
		tribunaisMonitor = [...r.tribunais];
		tentouMonitorar = false;
		monitorando = true;
	}
	// 'ja': a API recusou porque o item já existe na unidade (ativo ou pausado).
	let erroInclusao = '';
	async function monitorar(
		r: Pick<Pedido, 'tipo' | 'valor' | 'unidade_id'>,
		lista: string[]
	): Promise<'ok' | 'ja' | 'erro'> {
		if (r.tipo === 'parte' && !lista.length) {
			tentouMonitorar = true;
			return 'erro';
		}
		ocupado = true;
		try {
			try {
				await api.post('djen/monitoramentos', {
					tipo: r.tipo,
					valor: r.valor,
					tribunais: lista,
					...(r.unidade_id === undefined ? {} : { unidade_id: r.unidade_id })
				});
			} catch (e) {
				erroInclusao = mensagemDeErro(e, 'Não foi possível monitorar');
				toast.error(erroInclusao);
				return e instanceof ApiException && e.statusCode === 409 ? 'ja' : 'erro';
			}
			toast.success(`${formatarCnj(r.valor)} passa a ser monitorado no DJEN`);
			tentouMonitorar = false;
			// A gravação já valeu: falha aqui é só da lista na tela.
			await recarregar().catch(() =>
				toast.error('Incluído, mas a lista não foi atualizada. Recarregue a página.')
			);
			return 'ok';
		} finally {
			ocupado = false;
		}
	}

	// --- Monitorados ---------------------------------------------------------
	// Inclusão avulsa (sem parte vinculada) na unidade ativa, com o formulário da busca.
	let adicionando = $state(false);
	let erroValor = $state('');
	async function adicionar(event: SubmitEvent) {
		event.preventDefault();
		const [ativa, bruto, t] = [$unidadeAtiva, valor, tipo];
		if (ocupado || !bruto.trim() || typeof ativa !== 'number') return;
		erroValor = '';
		adicionando = true;
		const lista = t === 'parte' ? [...tribunais] : [];
		const res = await monitorar({ tipo: t, valor: bruto.trim(), unidade_id: ativa }, lista);
		adicionando = false;
		// O que foi digitado durante o envio, em outro tipo ou em outra unidade, fica onde está.
		if (valor !== bruto || tipo !== t || $unidadeAtiva !== ativa) return;
		if (res === 'ok') valor = '';
		else if (t !== 'parte' || lista.length) erroValor = erroInclusao;
	}
	const itens = $derived(data.monitoramentos.items);
	// Filtros da lista, no servidor e na URL; mudar um volta à primeira página.
	const FILTROS = ['q', 'ativo', 'sem_parte', 'automatico'];
	const filtrando = $derived(FILTROS.some((c) => page.url.searchParams.has(c)));
	const SITUACOES = { todos: 'Todos', true: 'Ativo', false: 'Pausado' };
	const daUrl = () =>
		Object.fromEntries(FILTROS.map((c) => [c, page.url.searchParams.get(c) ?? '']));
	// Os controles valem pelo estado local, não pela URL: uma mudança feita antes de a
	// anterior carregar soma-se a ela em vez de partir da URL antiga.
	let filtros = $state(daUrl());
	let pendente: URL | null = null; // a URL pedida e ainda não carregada
	afterNavigate((nav) => {
		pendente = null;
		if (nav.type !== 'goto') filtros = daUrl();
	});
	// Debounce da busca aqui, para poder cancelar: a busca que vence o prazo durante
	// uma troca de tipo (link, voltar) não pode cancelar essa troca.
	let espera: ReturnType<typeof setTimeout> | undefined;
	beforeNavigate((nav) => {
		if (nav.type !== 'goto') clearTimeout(espera);
	});
	const saindo = () => !!navigating.type && navigating.type !== 'goto';
	function urlFiltrada() {
		const url = new URL(pendente ?? page.url.href);
		for (const c of FILTROS)
			if (filtros[c].trim()) url.searchParams.set(c, filtros[c].trim());
			else url.searchParams.delete(c);
		return url;
	}
	function filtrar() {
		clearTimeout(espera);
		if (saindo()) return;
		pendente = urlFiltrada();
		pendente.searchParams.delete('page');
		goto(pendente.pathname + pendente.search, { replace: true, reset: false });
	}
	// Recarrega a lista depois de uma ação, sem perder filtro ainda não carregado.
	function recarregar() {
		if (saindo()) return Promise.resolve(); // a página nova já vem atualizada
		const url = urlFiltrada();
		return goto(url.pathname + url.search, { replace: true, reset: false, refreshAll: true });
	}
	const totalAtivos = $derived(data.monitoramentos.ativos[tipo] ?? 0);
	let loteDe = $state(new Date(Date.now() - 6 * 86400000).toLocaleDateString('en-CA'));
	let loteAte = $state(new Date().toLocaleDateString('en-CA'));
	// Cobre todos os itens ativos do tipo, não só a página exibida.
	async function ativosDoTipo() {
		const lista: Monitoramento[] = [];
		for (let pagina = 1; ; pagina++) {
			const r = await api.get<PaginaMonitoramentos>(
				`djen/monitoramentos?tipo=${tipo}&ativo=true&per_page=100&page=${pagina}`
			);
			lista.push(...r.items);
			if (!r.items.length || pagina * r.per_page >= r.total) return lista;
		}
	}
	// Cada item usa a própria unidade; nomes, os tribunais cadastrados neles.
	function pedidoLote(item: Monitoramento, de: string, ate: string) {
		const base = { tipo: item.tipo, valor: item.valor, unidade_id: item.unidade_id };
		if (item.tipo === 'processo') return { ...base, historico_completo: true };
		return { ...base, tribunais: item.tipo === 'parte' ? item.tribunais : [], de, ate };
	}
	let tetoLote = $state(false);
	async function buscarTodos() {
		if (ocupado || !totalAtivos) return;
		ocupado = true;
		const [de, ate] = [loteDe, loteAte];
		let fila: Monitoramento[];
		try {
			fila = await ativosDoTipo();
		} catch (e) {
			toast.error(mensagemDeErro(e, 'Não foi possível carregar os itens ativos'));
			ocupado = false;
			return;
		}
		const total: ResumoBusca = {
			encontradas: 0,
			novas: 0,
			vinculadas: 0,
			falhas: [],
			teto: false,
			erro: false
		};
		let falhas = 0;
		try {
			for (const [indice, item] of fila.entries()) {
				buscaEmAndamento = `item ${indice + 1} de ${fila.length}: ${formatarCnj(item.valor)}`;
				try {
					const r = await api.post<ResultadoBusca[]>(
						'djen/monitoramentos/buscar',
						pedidoLote(item, de, ate)
					);
					somar(total, r);
					if (r.some((x) => x.status !== 'ok')) falhas++;
				} catch {
					falhas++;
				}
			}
			tetoLote = total.teto;
			const texto = `${fila.length} itens consultados. ${resumoBuscaDjen(total, [])}`;
			if (total.teto) toast.warning(`${texto} ${MENSAGEM_TETO}`);
			else if (falhas)
				toast.warning(
					`${texto} ${falhas} item(ns) com falha ou consulta incompleta. Consulte os logs e tente novamente.`
				);
			else toast.success(texto);
			await recarregar();
		} catch (e) {
			toast.error(mensagemDeErro(e, 'Não foi possível atualizar a lista após a busca'));
		} finally {
			ocupado = false;
			buscaEmAndamento = null;
		}
	}
	// Editar a grafia mantém a parte vinculada (o vínculo não depende do nome).
	let editando = $state<number | null>(null);
	let novoNome = $state('');
	async function salvarNome(item: Monitoramento) {
		ocupado = true;
		try {
			await api.patch(`djen/monitoramentos/${item.id}`, { valor: novoNome });
			toast.success('Nome atualizado. As publicações já capturadas ficam como estão.');
			editando = null;
			await recarregar();
		} catch (e) {
			toast.error(mensagemDeErro(e, 'Não foi possível editar o nome'));
		} finally {
			ocupado = false;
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
			await recarregar();
		} catch (e) {
			toast.error(mensagemDeErro(e, 'Não foi possível atualizar'));
		} finally {
			ocupado = false;
		}
	}
	// Relógio da tela: a próxima varredura prevista avança sozinha com a tela aberta.
	let agora = $state(new Date());
	$effect(() => {
		const relogio = setInterval(() => (agora = new Date()), 30_000);
		return () => clearInterval(relogio);
	});
	// A busca manual não conta como varredura: o texto diz o que a rotina já fez e quando volta.
	function situacaoVarredura(item: Monitoramento) {
		if (!item.ativo) return 'Pausado: fica fora da varredura automática';
		const ultima = item.ultimo_sucesso
			? `Última varredura automática: ${formatDateOnly(item.ultimo_sucesso)}`
			: 'Ainda sem varredura automática';
		return agendamentoLigado
			? `${ultima} · Próxima prevista: ${proximaVarredura(agora)}`
			: `${ultima} · Varredura automática desligada neste ambiente`;
	}

	// --- Logs ----------------------------------------------------------------
	let logs = $state<LogsMonitoramento>({
		items: [],
		total: 0,
		page: 1,
		per_page: 30,
		retencao_dias: 90
	});
	$effect(() => {
		logs = data.logs;
	});
	let status = $state('todos');
	let origem = $state('todos');
	let modo = $state('todos');
	let logDe = $state('');
	let logAte = $state('');
	let logUnidade = $state<number | undefined>(undefined);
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
</script>

<svelte:head>
	<title>Busca e monitoramento do DJEN - Gestão Legal</title>
</svelte:head>

{#if buscaEmAndamento !== null}
	<ProgressoBusca detalhe={`Consultando ${buscaEmAndamento} e salvando as publicações.`} />
{/if}

<div class="space-y-6">
	<div>
		<div class="flex flex-wrap items-center gap-2">
			<h1 class="text-2xl font-semibold">Busca e monitoramento</h1>
			<Button
				variant="ghost"
				size="icon"
				aria-label="Ajuda sobre busca e monitoramento"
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
			Varredura automática diária: 04h ({data.logs.agendamento?.janela_dias ?? 7} dias), 10h e 16h ({data
				.logs.agendamento?.janela_diurna_dias ?? 3} dias), horário de Brasília. As buscas preservam as
			decisões anteriores.
		</p>
	</div>
	{#if !agendamentoLigado}
		<p class="rounded-lg border bg-muted p-3 text-sm">
			O monitoramento automático está desligado neste ambiente. As buscas manuais continuam
			disponíveis.
		</p>
	{/if}

	<Abas
		itens={ABAS}
		atual={aba}
		rotulo="Seções do DJEN"
		testid="abas-monitoramento"
		href={(id) => urlCom({ aba: id })}
	/>

	{#if aba === 'buscar'}
		<Abas
			itens={TIPOS}
			atual={tipo}
			rotulo="Buscar por"
			href={(id) => urlCom({ aba: 'buscar', tipo: id })}
		/>
		<form class="space-y-4 rounded-lg border bg-card p-6" onsubmit={buscar}>
			<p class="text-sm text-muted-foreground">
				Realiza uma consulta única ao DJEN, sem criar monitoramento. As publicações encontradas são
				incluídas no acervo da unidade ativa.
			</p>
			<div class="flex flex-wrap items-end gap-3">
				<div class="w-full min-w-0 flex-1 sm:min-w-72">
					<label for="busca-valor" class="mb-1 block text-sm font-medium">
						{tipo === 'parte' ? 'Nome da parte' : tipo === 'oab' ? 'OAB (número/UF)' : 'Número CNJ'}
					</label>
					<Input
						id="busca-valor"
						maxlength={tipo === 'parte' ? 150 : undefined}
						bind:value={
							() => valor, (v: string) => (valor = tipo === 'processo' ? mascararCnjParcial(v) : v)
						}
						placeholder={tipo === 'oab'
							? '123456/MG'
							: tipo === 'processo'
								? '0000000-00.0000.0.00.0000'
								: 'Como aparece nas publicações'}
					/>
				</div>
				{#if tipo === 'processo'}<div>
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
					<Button type="submit" disabled={ocupado || !valor.trim() || !!erroPeriodo}>
						<Search class="mr-2 h-4 w-4" />{buscaEmAndamento ? 'Consultando…' : 'Buscar agora'}
					</Button>
					<AjudaBotao
						acao="Buscar agora"
						texto={tipo === 'processo'
							? '“Histórico disponível” traz todo o histórico do processo no DJEN, sem filtro de data; “Só um período” traz apenas o período escolhido. O processo é consultado em todos os tribunais.'
							: `Consulta ${tipo === 'oab' ? 'a OAB digitada' : 'o nome digitado'} no período e nos tribunais escolhidos. Períodos longos são consultados de ${BUSCA_PARTE_MAX_DIAS} em ${BUSCA_PARTE_MAX_DIAS} dias.`}
					/>
				</div>
			</div>
			<div class="flex flex-wrap items-end gap-3">
				{#if !historico}
					<div>
						<label for="busca-de" class="mb-1 block text-sm font-medium">De</label>
						<Input id="busca-de" type="date" bind:value={de} disabled={ocupado} />
					</div>
					<div>
						<label for="busca-ate" class="mb-1 block text-sm font-medium">Até</label>
						<Input id="busca-ate" type="date" bind:value={ate} disabled={ocupado} />
					</div>
				{/if}
				<FiltrosBusca
					id="busca"
					bind:de
					bind:ate
					bind:tribunais
					unidades={data.me.unidades}
					comPeriodo={false}
					comTribunais={tipo !== 'processo'}
				/>
			</div>
			{#if erroPeriodo}<p class="text-sm text-destructive" role="alert">{erroPeriodo}</p>{/if}
			<p class="text-xs text-muted-foreground">
				{#if tipo === 'processo'}O processo é consultado em todos os tribunais: o CNJ não limita
					quais tribunais publicam sobre ele.{:else}Período de até dois anos e até {MAX_TRIBUNAIS} tribunais
					por busca. Sem tribunal marcado, busca em todos.{/if}
				{#if tipo === 'parte'}Para ver cada publicação e importar para processos, use a
					<a class="underline" href="/djen/busca-parte">busca com importação</a>.{/if}
			</p>
			{#if resumo}
				{@const r = resumo}
				<div class="space-y-2 rounded-md border p-3 text-sm" role="status">
					<p>
						{r.repeticao
							? r.historico
								? 'Repetição do histórico completo: '
								: 'Repetição dos períodos com falha: '
							: ''}{resumoBuscaDjen(r, r.tribunais)}
					</p>
					{#if r.repeticao && !r.historico}<p class="text-muted-foreground">
							A contagem acima é só da repetição; o restante do período foi consultado antes.
						</p>{/if}
					{#if r.teto}<p
							role="alert"
							class="rounded-md border border-amber-300 bg-amber-50 p-3 text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100"
						>
							{MENSAGEM_TETO}
						</p>{/if}
					{#if r.falhas.length && r.historico}
						<p class="text-destructive">
							O histórico veio incompleto: parte das publicações pode ter ficado de fora.
						</p>
						<Button
							type="button"
							size="sm"
							variant="outline"
							disabled={ocupado}
							onclick={() => buscar(undefined, r.falhas)}
						>
							Repetir a busca do histórico
						</Button>
					{:else if r.falhas.length}
						<p class="text-destructive">
							{r.falhas.length === 1 ? 'Este período falhou' : 'Estes períodos falharam'} ou vieram incompletos:
						</p>
						<ul class="list-disc pl-5 text-destructive" aria-label="Períodos com falha">
							{#each r.falhas as [inicio, fim] (inicio)}
								<li>{formatDateOnly(inicio)} a {formatDateOnly(fim)}</li>
							{/each}
						</ul>
						<Button
							type="button"
							size="sm"
							variant="outline"
							disabled={ocupado}
							onclick={() => buscar(undefined, r.falhas)}
						>
							Repetir só {r.falhas.length === 1 ? 'este período' : 'estes períodos'}
						</Button>
					{/if}
					<div class="flex flex-wrap items-center gap-3">
						{#if r.encontradas}<a
								class="underline"
								href={linkAcervoBusca(r)}
								data-sveltekit-preload-data="off"
								onclick={() => r.unidade_id !== undefined && definirUnidadeAtiva(r.unidade_id)}
							>
								Ver no acervo
							</a>{/if}
						{#if r.monitorado === 'ja' || r.monitorado === 'adicionado'}<a
								class={buttonVariants({ variant: 'outline', size: 'sm' })}
								href={urlCom({ aba: 'monitorados', tipo: r.tipo })}
								data-sveltekit-preload-data="off"
								onclick={() => r.unidade_id !== undefined && definirUnidadeAtiva(r.unidade_id)}
							>
								{r.monitorado === 'ja' ? 'Já monitorado' : 'Adicionado ao monitoramento'} · ver em Monitorados
							</a>{:else}{#if r.monitorado === 'incerto'}<span class="text-muted-foreground">
									Não foi possível conferir se já é monitorado.
								</span>{/if}<Button
								type="button"
								size="sm"
								variant="outline"
								disabled={ocupado}
								onclick={() => pedirMonitoramento(r)}
							>
								Adicionar ao monitoramento
							</Button>{/if}
					</div>
				</div>
			{/if}
		</form>
	{:else if aba === 'monitorados'}
		<Abas
			itens={TIPOS}
			atual={tipo}
			contadores={data.monitoramentos.totais}
			rotulo="Tipos monitorados"
			href={(id) => urlCom({ aba: 'monitorados', tipo: id })}
		/>
		<form
			class="space-y-3 rounded-lg border bg-card p-6"
			aria-label="Adicionar ao monitoramento"
			aria-busy={adicionando}
			onsubmit={adicionar}
		>
			<div class="flex flex-wrap items-end gap-3">
				<div class="w-full min-w-0 flex-1 sm:min-w-72">
					<label for="novo-valor" class="mb-1 block text-sm font-medium">
						{tipo === 'parte' ? 'Nome' : tipo === 'oab' ? 'OAB (número/UF)' : 'Número CNJ'}
					</label>
					<Input
						id="novo-valor"
						maxlength={tipo === 'parte' ? 150 : undefined}
						aria-invalid={!!erroValor || undefined}
						aria-describedby={erroValor ? 'novo-valor-erro' : undefined}
						bind:value={
							() => valor,
							(v: string) => {
								valor = tipo === 'processo' ? mascararCnjParcial(v) : v;
								erroValor = '';
							}
						}
						placeholder={tipo === 'oab'
							? '123456/MG'
							: tipo === 'processo'
								? '0000000-00.0000.0.00.0000'
								: 'Como aparece nas publicações'}
					/>
				</div>
				<FiltrosBusca
					id="novo"
					bind:de
					bind:ate
					bind:tribunais
					unidades={data.me.unidades}
					comPeriodo={false}
					comTribunais={tipo === 'parte'}
					exigirTribunalMonitoramento
					erroTribunais={tentouMonitorar && !tribunais.length}
				/>
				<Button type="submit" disabled={ocupado || !valor.trim()} {...$soConsulta}>
					{adicionando ? 'Adicionando…' : 'Adicionar ao monitoramento'}
				</Button>
			</div>
			{#if erroValor}<p id="novo-valor-erro" role="alert" class="text-sm text-destructive">
					{erroValor}
				</p>{/if}
			<p class="sr-only" role="status">{adicionando ? 'Adicionando ao monitoramento' : ''}</p>
			<p class="text-xs text-muted-foreground">
				{$unidadeAtiva === TODAS
					? 'Escolha uma unidade em “Unidade ativa” para adicionar.'
					: 'Entra na varredura automática da unidade ativa.'}
				{tipo === 'parte'
					? 'O nome é consultado só nos tribunais escolhidos. Se for o nome de uma única parte cadastrada, já entra vinculado a ela; senão, use “Vincular à parte” na lista.'
					: 'Consultado em todos os tribunais.'}
			</p>
		</form>
		<section class="space-y-3 rounded-lg border bg-card p-6">
			<div class="flex flex-wrap items-end gap-3" role="search" aria-label="Filtrar monitorados">
				<div class="min-w-full flex-1 sm:min-w-72">
					<label for="filtro-busca" class="mb-1 block text-sm font-medium">Procurar</label>
					<Input
						id="filtro-busca"
						type="search"
						bind:value={filtros.q}
						oninput={() => {
							clearTimeout(espera);
							espera = setTimeout(filtrar, 500);
						}}
						placeholder={tipo === 'parte'
							? 'Nome monitorado'
							: tipo === 'oab'
								? 'Número da OAB'
								: 'Número do processo, com ou sem pontuação'}
					/>
				</div>
				<div>
					<span class="mb-1 block text-sm font-medium">Situação</span>
					<Select.Root
						type="single"
						bind:value={
							() => filtros.ativo || 'todos',
							(v: string) => {
								filtros.ativo = v === 'todos' ? '' : v;
								filtrar();
							}
						}
					>
						<Select.Trigger class="w-36" aria-label="Situação" id="filtro-situacao">
							{SITUACOES[(filtros.ativo || 'todos') as keyof typeof SITUACOES] ?? 'Todos'}
						</Select.Trigger>
						<Select.Content>
							{#each Object.entries(SITUACOES) as [id, nome] (id)}<Select.Item value={id}>
									{nome}
								</Select.Item>{/each}
						</Select.Content>
					</Select.Root>
				</div>
				{#key tipo}{#if tipo !== 'oab'}
						{@const chave = tipo === 'parte' ? 'sem_parte' : 'automatico'}
						<label class="flex h-9 items-center gap-2 text-sm">
							<input
								type="checkbox"
								checked={filtros[chave] === '1'}
								onchange={(e) => {
									filtros[chave] = e.currentTarget.checked ? '1' : '';
									filtrar();
								}}
							/>
							{tipo === 'parte' ? 'Sem parte' : 'Cadastro automático'}
						</label>
					{/if}{/key}
			</div>
			<div class="flex flex-wrap items-end gap-3">
				<!-- Região de anúncio: o leitor de tela ouve o resultado do filtro. -->
				<span class="text-sm text-muted-foreground" role="status">
					{data.monitoramentos.total}{filtrando
						? ` de ${data.monitoramentos.totais[tipo] ?? 0}`
						: ''}
					{data.monitoramentos.total === 1 && !filtrando ? 'item' : 'itens'} · {totalAtivos} ativos
					{#if filtrando && !data.monitoramentos.total}<span class="sr-only">
							· Nenhum item com estes filtros.
						</span>{/if}
				</span>
				<div class="flex flex-wrap items-end gap-2 sm:ml-auto">
					{#if tipo !== 'processo'}<div>
							<label for="lote-periodo" class="mb-1 block text-sm font-medium">Período</label>
							<DateRangePicker
								id="lote-periodo"
								bind:de={loteDe}
								bind:ate={loteAte}
								maxDias={BUSCA_PARTE_MAX_DIAS}
							/>
						</div>{/if}
					<Button
						variant="outline"
						disabled={ocupado || !totalAtivos}
						{...$soConsulta}
						onclick={buscarTodos}
					>
						Buscar itens ativos
					</Button>
					<AjudaBotao
						acao="Buscar itens ativos"
						texto={tipo === 'processo'
							? 'Consulta, um por um, todo o histórico disponível dos processos ativos, em todos os tribunais.'
							: `Consulta, um por um, os itens ativos no período escolhido (máximo de ${BUSCA_PARTE_MAX_DIAS} dias). ${tipo === 'parte' ? 'Cada nome usa os tribunais cadastrados nele.' : 'OABs são consultadas em todos os tribunais.'}`}
					/>
				</div>
			</div>
			<p class="text-sm text-muted-foreground">
				Cada item usa a própria unidade. Pausar ou remover mantém as publicações.
			</p>
			{#if tetoLote}<p
					role="alert"
					class="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100"
				>
					{MENSAGEM_TETO}
				</p>{/if}
			{#each itens as item (item.id)}<div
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
						{:else if editando === item.id}<form
								class="flex flex-wrap items-center gap-2"
								onsubmit={(e) => {
									e.preventDefault();
									salvarNome(item);
								}}
							>
								<Input
									class="h-8 w-72 max-w-full"
									aria-label={`Novo nome para ${item.valor}`}
									maxlength={150}
									bind:value={novoNome}
								/>
								<Button size="sm" type="submit" disabled={ocupado || !novoNome.trim()}>
									Salvar
								</Button>
								<Button size="sm" variant="ghost" type="button" onclick={() => (editando = null)}>
									Cancelar
								</Button>
							</form>
						{:else}<strong>{formatarCnj(item.valor)}</strong>{/if}
						<p class="text-sm text-muted-foreground">
							{unidadeNome(item.unidade_id)} · {item.ativo ? 'Ativo' : 'Pausado'}{item.automatico
								? ' · Cadastro automático'
								: ''} · {item.tribunais.join(', ') || 'Todos os tribunais'}
						</p>
						<p class="text-sm">{situacaoVarredura(item)}</p>
						{#if item.tipo === 'parte'}<p class="text-sm">
								Parte:
								{#if item.parte?.nome}<a
										class="text-primary underline-offset-4 hover:underline"
										href={`/processos/partes/${item.parte.id_parte}`}
									>
										{item.parte.nome}
									</a>{#if !item.parte.ativo}<span class="text-muted-foreground">
											(parte inativa)
										</span>{/if}{:else if item.parte}<span class="text-muted-foreground">
										parte de outra unidade
									</span>{:else}<span class="text-muted-foreground">sem parte</span>{/if}
							</p>{/if}
					</div>
					<div class="flex flex-wrap gap-2">
						{#if item.tipo === 'parte'}<Button
								size="sm"
								variant="outline"
								disabled={ocupado}
								{...$soConsulta}
								onclick={() => {
									editando = item.id;
									novoNome = item.valor;
								}}
							>
								Editar nome
							</Button><VincularParte
								id={item.id}
								grafia={item.valor}
								parte={item.parte}
								disabled={ocupado}
								alterada={recarregar}
							/>{/if}
						<Button
							size="sm"
							variant="outline"
							href={urlBusca(item)}
							onclick={() => definirUnidadeAtiva(item.unidade_id)}
						>
							Buscar agora
						</Button><Button
							size="sm"
							variant="outline"
							disabled={ocupado}
							{...$soConsulta}
							onclick={() => alterar(item)}
						>
							{item.ativo ? 'Pausar' : 'Retomar'}
						</Button><Button
							size="sm"
							variant="ghost"
							disabled={ocupado}
							{...$soConsulta}
							onclick={() => alterar(item, true)}
						>
							Remover
						</Button>
					</div>
				</div>{:else}<p class="text-muted-foreground">
					{filtrando
						? 'Nenhum item com estes filtros.'
						: 'Nada monitorado deste tipo. Adicione acima ou use “Adicionar ao monitoramento” no resultado de “Buscar agora”.'}
				</p>{/each}
			{#if data.monitoramentos.total > data.monitoramentos.per_page}<Paginacao
					total={data.monitoramentos.total}
					page={data.monitoramentos.page}
					per_page={data.monitoramentos.per_page}
					disabled={ocupado}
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
				<Button disabled={ocupado} onclick={() => filtrarLogs()}>Filtrar / atualizar</Button>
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
					disabled={ocupado || logs.page <= 1}
					onclick={() => filtrarLogs(logs.page - 1)}
				>
					Anterior
				</Button><span>{logs.total} consultas · Página {logs.page}</span><Button
					variant="outline"
					disabled={ocupado || logs.page * logs.per_page >= logs.total}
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
			<Dialog.Title>Como funcionam a busca e o monitoramento</Dialog.Title>
			<Dialog.Description>
				O que vale na busca manual e o que vale para os itens monitorados.
			</Dialog.Description>
		</Dialog.Header>
		<div class="space-y-3 text-sm">
			<p class="font-semibold">Busca manual (aba “Buscar agora”)</p>
			<p>
				<strong>OAB e nome da parte:</strong> usam o período (até dois anos, consultados de {BUSCA_PARTE_MAX_DIAS}
				em {BUSCA_PARTE_MAX_DIAS} dias) e os tribunais do formulário. Sem tribunal marcado, a busca abrange
				todos. Cada tribunal marcado gera uma consulta separada: marcar TJMG e TRT3 faz duas consultas.
				A busca não cadastra nada; o resultado vai para o acervo e não conta como varredura automática.
			</p>
			<p>
				<strong>Número do processo:</strong> sempre em todos os tribunais. “Histórico disponível” traz
				todo o histórico do processo no DJEN; “Só um período” traz apenas o período escolhido.
			</p>
			<p class="font-semibold">Monitorados e varredura automática</p>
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

<Dialog.Root bind:open={monitorando}>
	<Dialog.Content class="sm:max-w-lg">
		<Dialog.Header>
			<Dialog.Title>Monitorar no DJEN</Dialog.Title>
			<Dialog.Description>
				A varredura automática passa a consultar “{resumo?.valor}” nos tribunais escolhidos.
			</Dialog.Description>
		</Dialog.Header>
		<FiltrosBusca
			id="monitorar"
			bind:de
			bind:ate
			bind:tribunais={tribunaisMonitor}
			comPeriodo={false}
			exigirTribunalMonitoramento
			erroTribunais={tentouMonitorar && !tribunaisMonitor.length}
		/>
		<Dialog.Footer>
			<Button variant="outline" onclick={() => (monitorando = false)} disabled={ocupado}>
				Cancelar
			</Button>
			<Button
				disabled={ocupado}
				onclick={() => resumo && monitorarResumo(resumo, tribunaisMonitor)}
			>
				Monitorar
			</Button>
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>
