<script lang="ts">
	import DicaAcao, { DICA_DESCARTAR } from '#lib/components/djen/dica-acao.svelte';
	import { formatarCnj } from '#lib/utils/cnj.ts';
	import Contextos from './contextos.svelte';
	import ClassificarBotao from './classificar-botao.svelte';
	import PublicacaoRodape from './publicacao-rodape.svelte';
	import FiltroTribunais from './filtro-tribunais.svelte';
	import OrigensPublicacao, { rotuloOrigem } from './origens-publicacao.svelte';
	import PublicacoesTabela from './publicacoes-tabela.svelte';
	import Paginacao from '#lib/components/paginacao.svelte';
	import { onDestroy, tick } from 'svelte';
	import { slide } from 'svelte/transition';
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
	import { Badge } from '#lib/components/ui/badge/index.ts';
	import ImportarPublicacao from './importar-publicacao.svelte';
	import { corpoParte, type EscolhaParte } from './seletor-parte.svelte';
	import ImportarLote from './importar-lote.svelte';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { formatDateOnly } from '#lib/utils/date.ts';
	import { gerarCsv } from '#lib/utils/csv.ts';
	import { sugerirNomeContexto } from '#lib/utils/contexto-djen.ts';
	import Download from '@lucide/svelte/icons/download';
	import { toast } from 'svelte-sonner';
	import type {
		AcervoDetalhe,
		AcervoItem,
		AcervoPagina,
		ClassificacaoContextoResposta,
		ContextoDjen,
		CriteriosContexto,
		RotuloExemplo
	} from '#lib/types/djen.ts';
	let { dados, treino = false }: { dados: AcervoPagina; treino?: boolean } = $props();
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
	let filtroContexto = $state('todos');
	let filtroRotulo = $state('todos');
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
		filtroSituacao =
			(treino ? page.url.searchParams.get('situacao_operacional') : null) ||
			page.url.searchParams.get('situacao') ||
			'todos';
		filtroFonte = page.url.searchParams.get('fonte') || 'todos';
		filtroOrigem = page.url.searchParams.get('origem_item') || 'todos';
		filtroSugestao = page.url.searchParams.get('sugestao') || 'todos';
		filtroContexto = page.url.searchParams.get('contexto_id') || 'todos';
		filtroRotulo = page.url.searchParams.get('rotulo') || 'todos';
	});
	const contextoId = $derived(page.url.searchParams.get('contexto_id') || '');
	let contextosAvaliados = $state<number[]>([]);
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
		contextosAvaliados = [];
	});
	const rotulos = {
		relevante: 'Relevante',
		irrelevante: 'Irrelevante',
		nao_classificado: 'Não analisado'
	};
	const estilosPublicacao: Record<RotuloExemplo, string> = {
		relevante: 'border-green-600 bg-card dark:border-green-500',
		nao_classificado: 'border-red-500 bg-card dark:border-red-400',
		irrelevante:
			'border-slate-200 bg-slate-100 text-slate-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300'
	};
	const estilosRotulo: Record<RotuloExemplo, string> = {
		relevante:
			'border-green-200 bg-green-50 text-green-800 dark:border-green-800 dark:bg-green-950 dark:text-green-200',
		nao_classificado:
			'border-red-200 bg-red-50 text-red-800 dark:border-red-800 dark:bg-red-950 dark:text-red-200',
		irrelevante:
			'border-slate-300 bg-slate-200 text-slate-700 dark:border-slate-600 dark:bg-slate-700 dark:text-slate-200'
	};
	const estilosSituacao: Record<string, string> = {
		nao_importada:
			'border-slate-300 bg-slate-50 text-slate-700 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-200',
		pendente:
			'border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-200',
		vinculada:
			'border-blue-200 bg-blue-50 text-blue-800 dark:border-blue-800 dark:bg-blue-950 dark:text-blue-200',
		descartada:
			'border-slate-300 bg-slate-200 text-slate-700 dark:border-slate-600 dark:bg-slate-700 dark:text-slate-200'
	};
	const situacoesOperacionais: Record<string, string> = {
		nao_importada: 'Não importada',
		pendente: 'Pendente de vinculação',
		vinculada: 'Vinculada ao processo',
		descartada: 'Descartada'
	};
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
	function partesPorPolo(item: AcervoItem): Record<string, string[]> {
		if (!item.partes_com_polo)
			return item.partes?.length ? { 'Polos ainda não carregados': item.partes } : {};
		const partes = item.partes_com_polo;
		const grupos: Record<string, string[]> = {};
		for (const polo of ['A', 'P', '']) {
			const nomes = [
				...new Set(
					partes
						.filter((parte) =>
							polo ? parte.polo === polo : !['A', 'P'].includes(parte.polo ?? '')
						)
						.map((parte) => parte.nome)
						.filter((nome): nome is string => !!nome)
				)
			];
			if (nomes.length)
				grupos[polo === 'A' ? 'Polo ativo' : polo === 'P' ? 'Polo passivo' : 'Polo não informado'] =
					nomes;
		}
		return grupos;
	}
	function selecionar(id: number, valor: boolean) {
		if (todasDoFiltro) {
			excluidos = valor ? excluidos.filter((x) => x !== id) : [...new Set([...excluidos, id])];
			return;
		}
		selecionados = valor
			? [...new Set([...selecionados, id])]
			: selecionados.filter((x) => x !== id);
	}
	let classificacoesSalvas = $state<Record<number, RotuloExemplo>>({});
	let retirados = $state<number[]>([]);
	$effect(() => {
		page.url.href;
		classificacoesSalvas = {};
		retirados = [];
		toast.dismiss('classificacao-rapida');
	});
	const itensTreino = $derived(
		dados.items
			.filter((item) => !retirados.includes(item.id_djen))
			.map((item) =>
				classificacoesSalvas[item.id_djen]
					? { ...item, rotulo: classificacoesSalvas[item.id_djen] }
					: item
			)
	);
	function recolher(node: HTMLElement) {
		const transicao = slide(node, {
			duration: matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 250
		});
		return { ...transicao, css: (t: number, u: number) => `${transicao.css?.(t, u)};opacity:${t}` };
	}
	async function classificarPublicacao(item: AcervoItem, rotulo: RotuloExemplo) {
		if (ocupado || !contextoId) return;
		const contexto = contextoId;
		// Identifica a mudança gravada; ausente quando o rótulo já era o mesmo.
		let historicoId: number | undefined;
		ocupado = true;
		clearTimeout(timer);
		toast.dismiss('classificacao-rapida');
		progressoAcao = 'Salvando classificação…';
		let salvo = false;
		try {
			const resposta = await api.post<ClassificacaoContextoResposta>(
				`djen/contextos/${contexto}/classificar`,
				{ ids: [item.id_djen], rotulo }
			);
			historicoId = resposta?.historico?.[item.id_djen];
			salvo = true;
			classificacoesSalvas = { ...classificacoesSalvas, [item.id_djen]: rotulo };
			progressoAcao = `${rotulos[rotulo]}: classificação salva.`;
			await tick();
			await new Promise((resolve) => setTimeout(resolve, 500));
			const filtro = page.url.searchParams.get('rotulo');
			if (filtro && filtro !== rotulo) {
				retirados = [...retirados, item.id_djen];
				await tick();
				await new Promise((resolve) => setTimeout(resolve, 250));
			}
			await refreshAll();
			classificacoesSalvas = {};
			retirados = [];
		} catch (err) {
			toast.error(
				mensagemDeErro(
					err,
					salvo
						? 'Classificação salva, mas não foi possível atualizar a lista.'
						: 'Não foi possível salvar a classificação. Tente novamente.'
				)
			);
		} finally {
			ocupado = false;
			progressoAcao = '';
		}
		if (salvo && historicoId === undefined)
			toast.success(`Publicação marcada como ${rotulos[rotulo].toLowerCase()}.`, {
				id: 'classificacao-rapida',
				duration: 6000
			});
		else if (salvo) {
			const oferecerDesfazer = () =>
				toast.success(`Publicação marcada como ${rotulos[rotulo].toLowerCase()}.`, {
					id: 'classificacao-rapida',
					duration: 6000,
					action: {
						label: 'Desfazer',
						onClick: async () => {
							if (ocupado) {
								oferecerDesfazer();
								return;
							}
							ocupado = true;
							try {
								// O servidor restaura rótulo e origem; reenviar o rótulo criaria
								// uma nova avaliação manual.
								await api.post(`djen/contextos/${contexto}/desfazer`, {
									historico_id: historicoId
								});
								classificacoesSalvas = {};
								retirados = [];
								await refreshAll();
								toast.success('Classificação anterior restaurada.');
							} catch (err) {
								toast.error(mensagemDeErro(err, 'Não foi possível desfazer.'));
								oferecerDesfazer();
							} finally {
								ocupado = false;
							}
						}
					}
				});
			oferecerDesfazer();
		}
	}
	async function agir(
		acao: string,
		rotulo?: RotuloExemplo,
		ids?: number[],
		parte: EscolhaParte | null = null
	) {
		if (ocupado || (acao === 'classificar' && !contextoId)) return;
		toast.dismiss('classificacao-rapida');
		ocupado = true;
		let concluidas = 0;
		const criados: number[] = [];
		progressoAcao = 'Preparando ação…';
		try {
			const alvos = ids ?? (await obterSelecionadas()).map((item) => item.id_djen);
			const url =
				acao === 'classificar'
					? `djen/contextos/${contextoId}/classificar`
					: acao === 'importar'
						? 'djen/busca-parte/importar'
						: `djen/acervo/${acao}`;
			for (let inicio = 0; inicio < alvos.length; inicio += 100) {
				const lote = alvos.slice(inicio, inicio + 100);
				const resposta = await api.post<Partial<ImportacaoBuscaParte>>(url, {
					ids: lote,
					rotulo,
					contexto_ids: contextoId ? [Number(contextoId)] : contextosAvaliados,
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
	async function limparContexto() {
		const params = new URLSearchParams(page.url.search);
		params.delete('contexto_id');
		params.delete('page');
		await goto(`?${params}`);
	}
	let formulario = $state<HTMLFormElement>();
	let timer: ReturnType<typeof setTimeout>;
	onDestroy(() => {
		clearTimeout(timer);
		toast.dismiss('classificacao-rapida');
	});
	async function filtrar() {
		clearTimeout(timer);
		if (ocupado || !formulario) return;
		const params = new URLSearchParams();
		for (const [chave, valor] of new FormData(formulario)) {
			if (chave === 'nomes') {
				for (const nome of separarNomes(String(valor))) params.append('nomes', nome);
			} else if (String(valor).trim() || (treino && chave === 'rotulo'))
				params.set(chave, String(valor).trim());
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
	let criandoContexto = $state(false);
	let nomeContexto = $state('');
	let descricaoContexto = $state('');
	let erroContexto = $state('');
	async function iniciarContexto() {
		await tick();
		if (!formulario || ocupado) return;
		const filtros = new FormData(formulario);
		const valor = (chave: string) => String(filtros.get(chave) ?? '').trim();
		nomeContexto = sugerirNomeContexto({
			nome_parte: valor('nome_parte'),
			nomes: separarNomes(valor('nomes')),
			tribunal: tribunais,
			polo: valor('polo'),
			numero_processo: valor('numero_processo'),
			oab: valor('oab'),
			fonte: valor('fonte'),
			inicio: valor('inicio'),
			fim: valor('fim')
		});
		criandoContexto = true;
		erroContexto = '';
	}
	async function salvarContexto(event: SubmitEvent) {
		event.preventDefault();
		if (ocupado || !formulario) return;
		clearTimeout(timer);
		await tick();
		const filtros = new FormData(formulario);
		const criterios: CriteriosContexto = {};
		for (const chave of [
			'nome_parte',
			'polo',
			'numero_processo',
			'oab',
			'inicio',
			'fim',
			'fonte'
		] as const) {
			const valor = String(filtros.get(chave) ?? '').trim();
			if (valor) criterios[chave] = valor;
		}
		const variacoes = separarNomes(String(filtros.get('nomes') ?? ''));
		if (variacoes.length) {
			criterios.nomes = [
				...new Set([criterios.nome_parte, ...variacoes].filter((n): n is string => !!n))
			];
			delete criterios.nome_parte;
		}
		criterios.tribunal = [...tribunais];
		ocupado = true;
		erroContexto = '';
		try {
			const ctx = await api.post<ContextoDjen>('djen/contextos', {
				nome: nomeContexto.trim(),
				descricao: descricaoContexto.trim(),
				criterios
			});
			criandoContexto = false;
			nomeContexto = descricaoContexto = '';
			// Entrar em contexto abre a fila limpa: os critérios já estão no contexto e,
			// se ficassem na URL, seriam herdados pelo próximo contexto escolhido.
			const params = new URLSearchParams();
			params.set('per_page', page.url.searchParams.get('per_page') || '20');
			params.set('contexto_id', String(ctx.id));
			params.set('rotulo', 'nao_classificado');
			ocupado = false;
			await goto(`?${params}`);
			await refreshAll();
			toast.success('Contexto salvo.');
		} catch (e) {
			erroContexto = mensagemDeErro(e, 'Não foi possível salvar o contexto.');
		} finally {
			ocupado = false;
		}
	}
	async function limparFiltros() {
		clearTimeout(timer);
		await goto(`?per_page=${dados.per_page}`, { reset: false });
	}
</script>

<HistoricoCriados bind:this={historico} />

<div class="space-y-6">
	<header class="space-y-2">
		<h1 class="text-3xl font-bold" tabindex="-1" bind:this={titulo}>
			{treino ? 'Acervo para treino' : 'Publicações do DJEN'}
		</h1>
		<p class="text-muted-foreground">
			{treino
				? 'Classifique a relevância sem criar vínculos com processos ou casos.'
				: 'Todas as publicações capturadas ficam salvas para importar e trabalhar depois.'}
		</p>
	</header>
	{#if treino}<Contextos contextos={dados.contextos ?? []} {treino} ocupadoExterno={ocupado} />{/if}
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
				{#if treino}<h2 class="w-full font-medium">Critérios do contexto</h2>{/if}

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

				{#if treino}<div class="w-full border-t pt-4">
						<h2 class="font-medium">Filtros de revisão</h2>
						<p class="text-sm text-muted-foreground">
							Situação operacional e avaliação no contexto são independentes. Estes filtros e as
							sugestões do modelo não definem os critérios de novos contextos.
						</p>
					</div>{/if}
				{#if treino}
					<input type="hidden" name="contexto_id" value={contextoId} />
					{#if contextoId}
						<div class="w-full sm:w-48">
							<label for="treino-rotulo" class="mb-1 block text-sm font-medium">
								Avaliação neste contexto
							</label>
							<input
								type="hidden"
								name="rotulo"
								value={filtroRotulo === 'todos' ? '' : filtroRotulo}
							/>
							<Select.Root
								type="single"
								bind:value={filtroRotulo}
								onValueChange={() => agendarFiltro(0)}
							>
								<Select.Trigger
									id="treino-rotulo"
									class="w-full"
									aria-label="Avaliação neste contexto"
								>
									{rotulos[filtroRotulo as RotuloExemplo] ?? 'Todas'}
								</Select.Trigger>
								<Select.Content>
									<Select.Item value="todos">
										Todas
									</Select.Item>{#each Object.entries(rotulos) as [id, nome]}<Select.Item
											value={id}
										>
											{nome}
										</Select.Item>{/each}
								</Select.Content>
							</Select.Root>
						</div>
					{/if}
				{/if}
				<div class="w-full sm:w-[220px]">
					<span class="mb-1 block text-sm font-medium">
						{treino ? 'Situação operacional' : 'Situação'}
					</span>
					<input
						type="hidden"
						name={treino ? 'situacao_operacional' : 'situacao'}
						value={filtroSituacao === 'todos' ? '' : filtroSituacao}
					/>
					<Select.Root
						type="single"
						bind:value={filtroSituacao}
						onValueChange={() => agendarFiltro(0)}
					>
						<Select.Trigger
							class="w-full data-[placeholder]:text-foreground"
							aria-label={treino ? 'Situação operacional' : 'Situação'}
						>
							{(treino ? situacoesOperacionais : situacoes)[filtroSituacao] ?? 'Todas'}
						</Select.Trigger>
						<Select.Content>
							<Select.Item value="todos">Todas</Select.Item>
							{#each Object.entries(treino ? situacoesOperacionais : situacoes).filter(([k]) => treino || k !== 'pendente') as [valor, nome]}<Select.Item
									value={valor}
								>
									{nome}
								</Select.Item>{/each}
						</Select.Content>
					</Select.Root>
				</div>
				<details
					class="w-full border-t pt-3"
					open={!!contextoId || !!page.url.searchParams.get('sugestao')}
				>
					<summary class="cursor-pointer text-sm text-muted-foreground">Filtros avançados</summary>
					<div class="mt-3 flex flex-wrap items-end gap-3">
						{#if !treino}
							<div class="w-full sm:w-64">
								<label for="contexto-operacional" class="mb-1 block text-sm font-medium">
									Contexto de classificação
								</label>
								<input
									type="hidden"
									name="contexto_id"
									value={filtroContexto === 'todos' ? '' : filtroContexto}
								/>
								<Select.Root
									type="single"
									bind:value={filtroContexto}
									onValueChange={() => agendarFiltro(0)}
									disabled={ocupado}
								>
									<Select.Trigger
										id="contexto-operacional"
										class="w-full"
										aria-label="Contexto de classificação"
									>
										<span class="truncate">
											{dados.contextos?.find((c) => String(c.id) === filtroContexto)?.nome ??
												'Todos os contextos'}
										</span>
									</Select.Trigger>
									<Select.Content>
										<Select.Item value="todos">Todos os contextos</Select.Item>
										{#each dados.contextos ?? [] as ctx}<Select.Item value={String(ctx.id)}>
												{ctx.nome}
											</Select.Item>{/each}
									</Select.Content>
								</Select.Root>
							</div>
						{/if}
						<div class="w-full sm:w-52">
							<label for="sugestao-djen" class="mb-1 block text-sm font-medium">
								Sugestão do modelo
							</label>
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
								<Select.Trigger id="sugestao-djen" class="w-full" aria-label="Sugestão do modelo">
									{filtroSugestao === 'todos'
										? 'Todas'
										: filtroSugestao === 'sem_sugestao'
											? 'Sem sugestão'
											: rotulos[filtroSugestao as RotuloExemplo]}
								</Select.Trigger>
								<Select.Content>
									<Select.Item value="todos">Todas</Select.Item><Select.Item value="relevante">
										Relevante
									</Select.Item><Select.Item value="irrelevante">
										Irrelevante
									</Select.Item><Select.Item value="sem_sugestao">Sem sugestão</Select.Item>
								</Select.Content>
							</Select.Root>
						</div>
					</div>
				</details>
				<Button type="button" variant="ghost" disabled={ocupado} onclick={limparFiltros}>
					Limpar filtros
				</Button>
				{#if treino && !criandoContexto}<Button
						type="button"
						variant="outline"
						disabled={ocupado}
						onclick={iniciarContexto}
					>
						Criar contexto
					</Button>{/if}
			</fieldset>
		</form>
		{#if treino && criandoContexto}
			<form onsubmit={salvarContexto} aria-label="Criar contexto" class="space-y-4 border-t pt-4">
				<fieldset disabled={ocupado} class="space-y-4">
					<label class="block text-sm">
						Nome do contexto<Input
							bind:value={nomeContexto}
							required
							minlength={3}
							maxlength={150}
						/>
					</label>
					<label class="block text-sm">
						Descrição<textarea
							bind:value={descricaoContexto}
							maxlength={2000}
							class="mt-1 block w-full rounded-md border bg-background p-2"
							placeholder="Descreva o que é relevante neste contexto."></textarea>
					</label>
					<p class="text-sm text-muted-foreground">
						O contexto usará os critérios preenchidos acima. Situação operacional, classificação,
						sugestão do modelo e contexto selecionado apenas filtram a revisão e não serão
						incluídos. Por isso, o contexto pode abranger mais publicações que a lista atual. Sem
						critérios, abrangerá todo o acervo da unidade.
					</p>
					<p class="text-sm text-muted-foreground">
						Novas publicações compatíveis entram automaticamente. Datas preenchidas delimitam um
						período fixo. Salvar não classifica publicações nem inicia o treinamento.
					</p>
					{#if erroContexto}<p role="alert" class="text-sm text-destructive">{erroContexto}</p>{/if}
					<div class="flex gap-2">
						<Button type="submit">{ocupado ? 'Salvando…' : 'Salvar contexto'}</Button><Button
							type="button"
							variant="ghost"
							onclick={() => {
								criandoContexto = false;
								nomeContexto = descricaoContexto = erroContexto = '';
							}}
						>
							Cancelar
						</Button>
					</div>
				</fieldset>
			</form>
		{/if}
	</section>
	{#if !treino && contextoId}
		<div class="flex flex-wrap items-center gap-2 text-sm">
			<Badge variant="secondary" class="max-w-full gap-2 rounded-full px-3 py-1">
				<span class="break-words">
					Contexto: {dados.contextos?.find((c) => String(c.id) === contextoId)?.nome ?? contextoId}
				</span>
				<button
					type="button"
					class="shrink-0 rounded px-1 hover:bg-muted"
					aria-label="Limpar contexto de classificação"
					onclick={limparContexto}
					disabled={ocupado}
				>
					×
				</button>
			</Badge>
		</div>
	{/if}
	{#if true}
		<div
			class={`flex flex-wrap items-end gap-3 ${treino ? 'py-2' : 'rounded-lg border bg-card p-3'}`}
		>
			<span class="text-sm text-muted-foreground">
				{quantidadeSelecionada ? `${quantidadeSelecionada} selecionadas` : 'Nenhuma selecionada'}
			</span>
			{#if treino}
				<div class="w-full space-y-1">
					<h2 class="font-medium">Classificar selecionadas ({quantidadeSelecionada})</h2>
				</div>
				{#each Object.entries(rotulos) as [rotulo, nome]}
					<ClassificarBotao
						texto={nome}
						motivo={ocupado
							? 'Aguarde a conclusão da ação.'
							: !contextoId
								? 'Selecione ou crie um contexto para classificar.'
								: !quantidadeSelecionada
									? 'Marque os checkboxes das publicações que deseja classificar.'
									: ''}
						onclick={() => agir('classificar', rotulo as RotuloExemplo)}
					/>
				{/each}
			{:else}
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
					contextoIds={contextoId ? [Number(contextoId)] : contextosAvaliados}
					bind:ocupado
				/>
				<DicaAcao texto={DICA_DESCARTAR}>
					{#snippet children(props)}<Button
							{...props}
							variant="outline"
							disabled={ocupado || !quantidadeSelecionada}
							onclick={() => agir('descartar')}
						>
							Descartar
						</Button>{/snippet}
				</DicaAcao>
				{#if !contextoId && dados.contextos?.length}
					<details class="w-full text-sm">
						<summary class="cursor-pointer text-muted-foreground">
							Avaliar contextos ao importar ou descartar{contextosAvaliados.length
								? ` (${contextosAvaliados.length} selecionado(s))`
								: ''}
						</summary>
						<fieldset class="mt-3 space-y-2 rounded-md border p-3">
							<legend class="text-sm">Aplicar avaliação também aos contextos selecionados</legend>
							<p class="text-xs text-muted-foreground">
								Sem seleção, apenas importa ou descarta. Avaliações manuais anteriores são
								preservadas.
							</p>
							{#each dados.contextos as ctx}<label
									class="mr-4 inline-flex items-center gap-2 text-sm"
								>
									<input type="checkbox" value={ctx.id} bind:group={contextosAvaliados} />{ctx.nome}
								</label>{/each}
						</fieldset>
					</details>
				{/if}
			{/if}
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
		{#if !treino}
			<PublicacoesTabela
				itens={dados.items}
				selecionados={selecionadosVisiveis}
				{ocupado}
				{selecionar}
				importar={(id, parte) => agir('importar', undefined, [id], parte)}
			/>
		{:else}
			<ul class="space-y-3">
				{#each itensTreino as item (item.id)}
					<li
						out:recolher
						class={`flex gap-3 rounded-lg border-2 p-4 transition-colors ${estilosPublicacao[treino ? (contextoId ? item.rotulo : 'nao_classificado') : item.situacao === 'vinculada' ? 'relevante' : item.situacao === 'descartada' ? 'irrelevante' : 'nao_classificado']}`}
					>
						<Checkbox
							class="mt-1"
							aria-label={`Selecionar publicação ${item.id_djen}`}
							disabled={ocupado}
							checked={selecionadosVisiveis.includes(item.id_djen)}
							onCheckedChange={(checked) => selecionar(item.id_djen, checked === true)}
						/>
						<div class="min-w-0 flex-1 space-y-2">
							<div class="flex flex-wrap gap-3 text-sm">
								<strong>{formatarCnj(item.numero_processo)}</strong><span>
									{formatDateOnly(item.data_disponibilizacao)}
								</span><span>{item.sigla_tribunal}</span>
							</div>
							<div class="flex flex-wrap gap-2">
								{#if treino && contextoId}
									<Badge
										variant="outline"
										class={`rounded-full px-3 py-1 ${estilosRotulo[item.rotulo]}`}
										title="Avaliação no contexto selecionado"
									>
										<span aria-hidden="true" class="size-1.5 rounded-full bg-current"
										></span>{item.rotulo === 'nao_classificado'
											? 'Não avaliada neste contexto'
											: `${rotulos[item.rotulo]} neste contexto`}
									</Badge>
								{/if}
								<Badge
									variant="outline"
									class={`rounded-full px-3 py-1 ${estilosSituacao[item.situacao] ?? ''}`}
									title="Situação da importação"
								>
									{treino
										? ({
												vinculada: 'Vinculada ao processo',
												descartada: 'Descartada',
												pendente: 'Pendente de vinculação',
												nao_importada: 'Não importada'
											}[item.situacao] ?? item.situacao)
										: situacoes[item.situacao]}
								</Badge>
							</div>
							{#if !treino}
								{#if new Set((item.contextos ?? [])
										.map((c) => c.sugestao)
										.filter(Boolean)).size > 1}<Badge variant="outline">
										Sugestões divergentes
									</Badge>{/if}
								{#each item.contextos ?? [] as ctx}<p class="text-sm">
										<strong>{ctx.nome}:</strong>
										{ctx.sugestao
											? `Sugestão: ${rotulos[ctx.sugestao]} · modelo #${ctx.modelo_id}`
											: 'Sem sugestão'}{#if ctx.rotulo !== 'nao_classificado'}
											· Avaliação registrada: {rotulos[ctx.rotulo]}{/if}
									</p>{/each}
							{/if}
							<OrigensPublicacao origens={item.origens} />
							<div class="space-y-1 text-sm" aria-label="Partes da publicação">
								<strong>Partes</strong>
								{#each Object.entries(partesPorPolo(item)) as [polo, nomes]}
									<p><span class="font-medium">{polo}:</span> {nomes.join(' · ')}</p>
								{:else}<p>Não informadas pelo DJEN</p>{/each}
							</div>
							<p class="text-sm text-muted-foreground">{item.nome_orgao}</p>
							{#if treino}
								<div
									class="text-sm leading-relaxed break-words whitespace-pre-wrap"
									aria-label="Texto integral da publicação"
								>
									{item.texto_plano || 'Texto integral não disponível no acervo.'}
								</div>
								<div
									class="flex flex-wrap gap-2 pt-3"
									role="group"
									aria-label={`Classificar publicação ${item.id_djen}`}
								>
									{#each ['relevante', 'irrelevante'] as rotulo}
										<ClassificarBotao
											texto={rotulos[rotulo as RotuloExemplo]}
											label={`Marcar publicação ${item.id_djen} como ${rotulo}`}
											motivo={ocupado
												? 'Aguarde a conclusão da ação.'
												: !contextoId
													? 'Selecione ou crie um contexto para classificar.'
													: ''}
											onclick={() => classificarPublicacao(item, rotulo as RotuloExemplo)}
										/>
									{/each}
								</div>
							{:else}
								<p class="line-clamp-3 text-sm">{item.resumo}</p>
							{/if}
							{#if !treino && item.situacao !== 'vinculada'}
								<ImportarPublicacao
									{item}
									{ocupado}
									importar={(parte) => agir('importar', undefined, [item.id_djen], parte)}
								/>
							{/if}
							<PublicacaoRodape {item} />
						</div>
					</li>
				{:else}<li class="p-6">Nenhuma publicação neste filtro.</li>{/each}
			</ul>
		{/if}
		<Paginacao
			total={dados.total}
			page={dados.page}
			per_page={dados.per_page}
			disabled={ocupado}
			tamanhos={true}
		/>
	{/if}
</div>
