<script lang="ts">
	import { soConsulta } from '#lib/stores/unidade.ts';
	import { formatarCnj } from '#lib/utils/cnj.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { Button, buttonVariants } from '#lib/components/ui/button/index.ts';
	import * as Card from '#lib/components/ui/card/index.ts';
	import ConfirmAction from '#lib/components/confirm-action.svelte';
	import { cn } from '#lib/utils.ts';
	import InfoCard from '#lib/components/ui/info-card.svelte';
	import type { PageProps } from './$types';
	import { SITUACAO_DEFERIMENTO_BADGE_MAP } from '#lib/constants/situacao-deferimento.ts';
	import { ABAS_CASO, abaCaso, sufixoAba, type AbaCaso } from '#lib/constants/caso-abas.ts';
	import { Badge } from '#lib/components/ui/badge/index.ts';
	import Paginacao from '#lib/components/paginacao.svelte';
	import { page } from '$app/state';
	import Edit from '@lucide/svelte/icons/edit';
	import User from '@lucide/svelte/icons/user';
	import { Eye, File, Plus, Trash2 } from '@lucide/svelte';
	import DataTable, { type Column } from '#lib/components/data-table.svelte';
	import EventoDialog from '#lib/components/evento-dialog.svelte';
	import ProcessoDialog from '#lib/components/processo-dialog.svelte';
	import type { ListEvento as Evento } from '#lib/types/evento.ts';
	import type { Processo } from '#lib/types/index.ts';
	import type { TipoEvento } from '#lib/constants/tipo_evento.ts';
	import { TIPO_EVENTO, TIPO_EVENTO_OPTIONS } from '#lib/constants/tipo_evento.ts';
	import * as Select from '#lib/components/ui/select/index.ts';
	import type { BadgeVariant } from '#lib/components/ui/badge/index.ts';
	import { toast } from 'svelte-sonner';
	import { api } from '#lib/api-client.ts';
	import { ApiException, CASO_PAPEIS_ANEXAM, CASO_PAPEIS_GEREM_ANEXOS } from '#lib/types/index.ts';
	import LembreteDialog from '#lib/components/lembrete-dialog.svelte';
	import ArquivosCaso from '#lib/components/casos/arquivos/navegador-arquivos.svelte';
	import type { Lembrete } from '#lib/types/index.ts';
	import { goto, refreshAll } from '$app/navigation';
	import { onMount } from 'svelte';
	import { existeRascunho } from '#lib/forms/rascunho.svelte.ts';
	import { Bell, History, Newspaper } from '@lucide/svelte';
	import { formatDateOnly } from '#lib/utils/date.ts';

	let { data }: PageProps = $props();
	const { caso, eventoFormData, eventos } = $derived(data);
	const unidadeCaso = $derived(
		data.me?.unidades?.find((unidade) => unidade.id === caso.unidade_id)
	);
	const lembretes = $derived(data.lembretes ?? []);
	const historico = $derived(data.historico?.items ?? []);

	// Aba e filtros moram na URL: link direto, recarga e Voltar/Avançar restauram a seção.
	const aba = $derived(abaCaso(page.url.searchParams.get('aba')));

	/** Query atual com as mudanças pedidas (null remove o parâmetro). */
	function urlCom(mudancas: Record<string, string | null>): string {
		const q = new URLSearchParams(page.url.search);
		for (const [chave, valor] of Object.entries(mudancas)) {
			if (valor) q.set(chave, valor);
			else q.delete(chave);
		}
		const query = q.toString();
		return query ? `?${query}` : page.url.pathname;
	}

	// Filtro e página trocam a lista sem criar passo no histórico; trocar de aba cria.
	function filtrar(mudancas: Record<string, string | null>) {
		return goto(urlCom(mudancas), { replace: true, reset: false });
	}

	function abrirAba(alvo: AbaCaso) {
		return goto(urlCom({ aba: alvo === 'caso' ? null : alvo }), {
			replace: true,
			reset: false
		});
	}

	let navAbas = $state<HTMLElement>();
	// No celular a faixa de abas rola sozinha; o item ativo precisa ficar à vista.
	// Mede depois das fontes: antes delas, a largura das abas ainda muda.
	$effect(() => {
		const nav = navAbas;
		const ativo = nav?.querySelector<HTMLElement>(`[data-aba="${aba}"]`);
		if (!nav || !ativo) return;
		document.fonts.ready.then(() => {
			const fim = ativo.offsetLeft + ativo.offsetWidth;
			if (ativo.offsetLeft < nav.scrollLeft || fim > nav.scrollLeft + nav.clientWidth)
				nav.scrollLeft = ativo.offsetLeft - 16;
		});
	});

	let lembreteDialogOpen = $state(false);
	let editingLembrete = $state<Lembrete | null>(null);

	function openNewLembrete() {
		editingLembrete = null;
		lembreteDialogOpen = true;
	}

	function openEditLembrete(lembrete: Lembrete) {
		editingLembrete = lembrete;
		lembreteDialogOpen = true;
	}

	async function refreshLembretes() {
		await refreshAll();
	}

	async function deleteLembrete(lembreteId: number) {
		try {
			await api.delete(`caso/${caso.id}/lembretes/${lembreteId}`);
			toast.success('Lembrete removido');
			await refreshAll();
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Erro ao remover lembrete'));
		}
	}

	const acaoLabels: Record<string, string> = {
		criacao: 'Criação',
		edicao: 'Edição',
		deferimento: 'Deferimento',
		indeferimento: 'Indeferimento',
		arquivo_envio: 'Arquivo enviado',
		arquivo_substituicao: 'Arquivo substituído',
		arquivo_renomeado: 'Arquivo renomeado',
		arquivo_exclusao: 'Arquivo excluído'
	};

	// Lista local: o painel atualiza o contador da aba depois de subir, trocar ou excluir.
	let arquivos = $derived(caso.arquivos || []);

	function formatDateTime(dateString: string) {
		const date = new Date(dateString);
		return date.toLocaleString('pt-BR');
	}

	const area = $derived(
		caso.area_direito ? caso.area_direito.charAt(0).toUpperCase() + caso.area_direito.slice(1) : ''
	);
	// Mesmo mapa da listagem; valor desconhecido aparece como veio, em selo neutro.
	const deferimento = $derived(
		SITUACAO_DEFERIMENTO_BADGE_MAP[
			caso.situacao_deferimento as keyof typeof SITUACAO_DEFERIMENTO_BADGE_MAP
		] ?? {
			text: caso.situacao_deferimento || 'Não informado',
			variant: 'outline' as const,
			class: ''
		}
	);

	// #324: cada nome abre o contato da pessoa, autorizado pelo vínculo com este caso.
	const responsaveis = $derived([
		{ label: 'Usuário responsável', pessoa: caso.usuario_responsavel },
		{ label: 'Orientador', pessoa: caso.orientador },
		{ label: 'Estagiário', pessoa: caso.estagiario },
		{ label: 'Colaborador', pessoa: caso.colaborador }
	]);

	function hrefContato(id: number) {
		// Responsáveis só aparecem na aba Caso, a padrão: o retorno é o próprio caso.
		return `/usuarios/${id}?caso=${caso.id}`;
	}

	const auditInfoData = $derived([
		{ label: 'Criado Por', value: caso.criado_por?.nome },
		{ label: 'Data de Criação', value: caso.data_criacao, formatter: formatDateTime },
		...(caso.modificado_por ? [{ label: 'Modificado Por', value: caso.modificado_por.nome }] : []),
		...(caso.data_modificacao
			? [{ label: 'Data de Modificação', value: caso.data_modificacao, formatter: formatDateTime }]
			: [])
	]);

	const badges: Record<TipoEvento, { text: string; variant: BadgeVariant }> = {
		[TIPO_EVENTO.AUDIENCIA]: { text: 'Audiência', variant: 'default' },
		[TIPO_EVENTO.CONCILIACAO]: { text: 'Conciliação', variant: 'default' },
		[TIPO_EVENTO.DECISAO_JUDICIAL]: { text: 'Decisão Judicial', variant: 'default' },
		[TIPO_EVENTO.REDISTRIBUICAO_DO_CASO]: { text: 'Redistribuição do Caso', variant: 'default' },
		[TIPO_EVENTO.ENCERRAMENTO_DO_CASO]: { text: 'Encerramento do Caso', variant: 'default' },
		[TIPO_EVENTO.DOCUMENTOS]: { text: 'Documentos', variant: 'default' },
		[TIPO_EVENTO.PROTOCOLO_DE_PETICAO]: { text: 'Protocolo de Petição', variant: 'default' },
		[TIPO_EVENTO.DILIGENCIA_EXTERNA]: { text: 'Diligência Externa', variant: 'default' },
		[TIPO_EVENTO.CONTATO]: { text: 'Contato', variant: 'default' },
		[TIPO_EVENTO.REUNIAO]: { text: 'Reunião', variant: 'default' },
		[TIPO_EVENTO.OUTROS]: { text: 'Outros', variant: 'default' }
	};

	// Selo de origem: evento vindo do DJEN (e se a publicação foi cancelada).
	const origemBadges: Record<string, { text: string; variant: BadgeVariant }> = {
		djen: { text: 'DJEN', variant: 'outline' },
		djen_cancelada: { text: 'DJEN · cancelada', variant: 'destructive' }
	};

	const eventoColumns: Column[] = [
		{ header: 'Nº', key: 'num_evento', class: 'w-[60px] whitespace-nowrap' },
		{ header: 'Tipo', key: 'tipo', type: 'badge', badgeMap: badges, class: 'w-[200px]' },
		{
			header: 'Origem',
			key: 'origem_selo',
			type: 'badge',
			badgeMap: origemBadges,
			class: 'w-[130px]'
		},
		{ header: 'Descrição', key: 'descricao', type: 'preview', previewClass: 'max-w-[520px]' },
		{ header: 'Data', key: 'data_evento', type: 'date', class: 'w-[120px] whitespace-nowrap' },
		{ header: 'Responsável', key: 'usuario_responsavel', class: 'w-[200px]' }
	];

	const isAdmin = $derived(data.me?.urole === 'admin');
	const podeAnexar = $derived(CASO_PAPEIS_ANEXAM.includes(data.me?.urole ?? ''));
	const podeGerirAnexos = $derived(CASO_PAPEIS_GEREM_ANEXOS.includes(data.me?.urole ?? ''));

	// Regra herdada da v2: só o admin ou quem criou o evento pode excluí-lo.
	function podeExcluirEvento(evento: Evento): boolean {
		return isAdmin || evento.id_criado_por === data.me?.id;
	}

	async function deleteEvento(evento: Evento) {
		try {
			await api.delete(`caso/${caso.id}/eventos/${evento.id}`);
			toast.success('Evento excluído com sucesso');
			await refreshAll();
		} catch (err) {
			if (err instanceof ApiException) toast.error(err.message);
			else toast.error('Erro ao excluir evento');
		}
	}

	const djenAtivo = $derived(data.me?.tenant?.djen_ativo === true);

	const eventoButtons = [
		{ title: 'Ver', icon: Eye, href: (v: Evento) => `/casos/${caso.id}/eventos/${v.id}` },
		{
			title: 'Ver publicação no DJEN',
			icon: Newspaper,
			show: (v: Evento) => djenAtivo && !!v.id_djen_comunicacao,
			href: (v: Evento) => `/djen/publicacoes/${v.id_djen_comunicacao}`
		},
		{
			title: 'Excluir',
			exigeUnidade: true,
			icon: Trash2,
			show: (v: Evento) => podeExcluirEvento(v),
			onClick: (v: Evento) => deleteEvento(v),
			confirm: {
				title: 'Excluir evento?',
				description: 'O evento deixará de aparecer no caso e o arquivo anexado será apagado.',
				confirmText: 'Excluir'
			},
			class: 'h-8 w-8 p-0 text-destructive hover:text-destructive'
		}
	];

	let eventoDialogOpen = $state(false);

	const eventoTipoFiltro = $derived(page.url.searchParams.get('evento_tipo') || 'todos');
	const eventoOrigemFiltro = $derived(page.url.searchParams.get('evento_origem') || 'todos');

	const eventoTipoOptions = [{ value: 'todos', label: 'Todos os tipos' }, ...TIPO_EVENTO_OPTIONS];
	const eventoOrigemOptions = [
		{ value: 'todos', label: 'Todas as origens' },
		{ value: 'manual', label: 'Cadastrados à mão' },
		{ value: 'djen', label: 'Vindos do DJEN' }
	];

	const eventosListados = $derived({
		...eventos,
		items: eventos.items.map((e) => ({
			...e,
			origem_selo: e.origem === 'djen' ? (e.djen_ativa === false ? 'djen_cancelada' : 'djen') : ''
		}))
	});

	function filtrarEventos(chave: 'evento_tipo' | 'evento_origem', valor: string) {
		return filtrar({ [chave]: valor === 'todos' ? null : valor, eventos_page: null });
	}

	function paginar(chave: 'eventos_page' | 'historico_page', n: number) {
		return filtrar({ [chave]: n > 1 ? String(n) : null });
	}

	// --- Processos (CRUD via modal) ---
	const processos = $derived((data.caso.processos ?? []).filter((processo) => processo.status));
	let processoDialogOpen = $state(false);
	let editingProcesso = $state<Processo | undefined>(undefined);

	function openNewProcesso() {
		editingProcesso = undefined;
		processoDialogOpen = true;
	}

	function openEditProcesso(processo: Processo) {
		editingProcesso = processo;
		processoDialogOpen = true;
	}

	// #326: depois do novo login a tela volta, mas o diálogo não; reabre o que tem rascunho,
	// na aba dele. A chave do rascunho usa só o caminho, então `?aba=` não a altera.
	onMount(async () => {
		const editado = processos.find((p) => existeRascunho(`processo:${p.id}`));
		let alvo: AbaCaso = 'processos';
		let abrir: (() => void) | null = null;
		if (existeRascunho(`processo:novo:${caso.id}`)) abrir = openNewProcesso;
		else if (editado) abrir = () => openEditProcesso(editado);
		else if (existeRascunho('evento:novo')) {
			alvo = 'eventos';
			abrir = () => (eventoDialogOpen = true);
		}
		if (!abrir) return;
		// Troca a aba antes de abrir: com o rascunho restaurado, o formulário de processo
		// bloqueia a navegação ("alterações não salvas").
		if (alvo !== aba) await abrirAba(alvo);
		abrir();
	});

	const contadores = $derived<Record<AbaCaso, number | null>>({
		caso: null,
		processos: processos.length,
		arquivos: arquivos.length,
		eventos: data.totalEventos,
		lembretes: lembretes.length,
		historico: data.historico?.total ?? 0,
		auditoria: null
	});

	async function deleteProcesso(processoId: number) {
		try {
			await api.delete(`caso/${caso.id}/processos/${processoId}`);
			toast.success('Processo inativado com sucesso');
			await refreshAll();
		} catch (err) {
			if (err instanceof ApiException) {
				toast.error(err.message);
			} else {
				toast.error('Erro ao inativar processo');
				console.error(err);
			}
		}
	}
</script>

<div class="min-w-0 space-y-6">
	<div class="flex flex-wrap items-start justify-between gap-4">
		<div class="min-w-0 space-y-1">
			<div class="flex flex-wrap items-center gap-2">
				<h1 class="text-3xl font-bold tracking-tight">Caso #{caso.id}</h1>
				<Badge variant={caso.status ? 'default' : 'secondary'} data-testid="selo-status">
					Status: {caso.status ? 'Ativo' : 'Inativo'}
				</Badge>
				<Badge
					variant={deferimento.variant}
					class={deferimento.class}
					data-testid="selo-deferimento"
				>
					Deferimento: {deferimento.text}
				</Badge>
			</div>
			{#if caso.clientes?.length}
				<p class="text-lg font-medium break-words" data-testid="atendidos-caso">
					{caso.clientes.map((cliente) => cliente.nome).join(', ')}
				</p>
			{/if}
			<p class="text-muted-foreground">
				{area}{#if caso.sub_area}&nbsp;· {caso.sub_area}{/if}
			</p>
			<p class="font-medium">Unidade: {unidadeCaso?.nome ?? 'Não informada'}</p>
		</div>
		<div class="flex gap-2">
			<Button variant="outline" href="/casos">Voltar</Button>
			<Button href="/casos/{caso.id}/editar{sufixoAba(aba)}" {...$soConsulta}>
				<Edit class="mr-2 h-4 w-4" />
				Editar
			</Button>
		</div>
	</div>

	<nav
		aria-label="Seções do caso"
		bind:this={navAbas}
		class="relative overflow-x-auto border-b"
		data-testid="abas-caso"
	>
		<div class="flex w-max gap-1">
			{#each ABAS_CASO as item (item.id)}
				{@const atual = aba === item.id}
				<a
					href={urlCom({ aba: item.id })}
					data-aba={item.id}
					data-sveltekit-reset="false"
					aria-current={atual ? 'page' : undefined}
					class="-mb-px flex items-center gap-1.5 border-b-2 px-3 py-2 text-sm font-medium whitespace-nowrap {atual
						? 'border-primary text-foreground'
						: 'border-transparent text-muted-foreground hover:text-foreground'}"
				>
					{item.nome}
					{#if contadores[item.id] !== null}
						<span class="rounded-full bg-muted px-1.5 text-xs tabular-nums">
							{contadores[item.id]}
						</span>
					{/if}
				</a>
			{/each}
		</div>
	</nav>

	{#if aba === 'caso'}
		<div class="space-y-6">
			<div class="grid gap-6 md:grid-cols-3">
				<Card.Root class="min-w-0 md:col-span-2">
					<Card.Header>
						<Card.Title>Descrição</Card.Title>
					</Card.Header>
					<Card.Content class="space-y-4">
						{#if caso.descricao}
							<p class="text-sm break-words whitespace-pre-line">{caso.descricao}</p>
						{:else}
							<p class="text-sm text-muted-foreground">Sem descrição informada.</p>
						{/if}
						{#if caso.justif_indeferimento}
							<div class="rounded-md border-l-4 border-pink-700 bg-muted/50 p-3">
								<p class="text-sm font-medium">Justificativa de Indeferimento</p>
								<p class="text-sm break-words whitespace-pre-line">{caso.justif_indeferimento}</p>
							</div>
						{/if}
					</Card.Content>
				</Card.Root>

				<Card.Root class="min-w-0">
					<Card.Header>
						<Card.Title>Responsáveis</Card.Title>
					</Card.Header>
					<Card.Content>
						<dl class="space-y-3">
							{#each responsaveis as responsavel (responsavel.label)}
								<div>
									<dt class="text-sm text-muted-foreground">{responsavel.label}</dt>
									<dd class="font-medium break-words">
										{#if responsavel.pessoa?.id}
											<a
												href={hrefContato(responsavel.pessoa.id)}
												class="text-primary underline-offset-4 hover:underline"
											>
												{responsavel.pessoa.nome}
											</a>
										{:else}
											--
										{/if}
									</dd>
								</div>
							{/each}
						</dl>
					</Card.Content>
				</Card.Root>
			</div>

			<Card.Root>
				<Card.Header>
					<Card.Title>Clientes</Card.Title>
				</Card.Header>
				<Card.Content>
					{#if caso.clientes && caso.clientes.length > 0}
						<div class="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
							{#each caso.clientes as cliente (cliente.id)}
								<div
									class="flex min-w-0 items-center justify-between gap-2 rounded-lg bg-muted/50 p-2"
								>
									<div class="flex min-w-0 items-center gap-2">
										<User class="h-4 w-4 shrink-0" />
										<span class="break-words">{cliente.nome}</span>
									</div>
									<Button
										variant="ghost"
										size="sm"
										href="/plantao/atendidos-assistidos/{cliente.id}"
										title="Ver cliente"
									>
										<Eye class="h-4 w-5" />
									</Button>
								</div>
							{/each}
						</div>
					{:else}
						<p class="text-sm text-muted-foreground">Nenhum cliente vinculado a este caso.</p>
					{/if}
				</Card.Content>
			</Card.Root>
		</div>
	{:else if aba === 'processos'}
		<Card.Root>
			<Card.Header>
				<Card.Title class="flex flex-wrap items-center justify-between gap-2">
					<span>Processos</span>
					<Button variant="default" size="sm" onclick={openNewProcesso} {...$soConsulta}>
						<Plus class="h-4 w-4" /> Novo Processo
					</Button>
				</Card.Title>
			</Card.Header>
			<Card.Content>
				<div class="space-y-2">
					{#if processos.length === 0}
						<div class="py-8 text-center text-muted-foreground">
							<p>Nenhum processo associado a este caso.</p>
						</div>
					{:else}
						{#each processos as processo (processo.id)}
							<div class="flex items-center justify-between gap-2 rounded-lg bg-muted/50 p-3">
								<div class="flex min-w-0 items-center gap-2">
									<File class="h-4 w-4 shrink-0" />
									<div class="min-w-0">
										<a
											href="/processos/{processo.id}"
											class="block truncate font-medium hover:underline"
										>
											{processo.especie}{processo.numero
												? ` · Nº ${formatarCnj(processo.numero)}`
												: ''}
										</a>
										<p class="truncate text-xs text-muted-foreground">
											{#if processo.vara}{processo.vara}{/if}
											{#if processo.probabilidade}· Prob.: {processo.probabilidade}{/if}
										</p>
									</div>
								</div>
								<div class="flex shrink-0 gap-1">
									<Button
										variant="ghost"
										size="sm"
										href="/processos/{processo.id}"
										title="Ver detalhes"
									>
										<Eye class="h-4 w-4" />
									</Button>
									{#if caso.pode_editar_processos}
										<Button
											variant="ghost"
											size="sm"
											onclick={() => openEditProcesso(processo)}
											title="Editar"
											{...$soConsulta}
										>
											<Edit class="h-4 w-4" />
										</Button>
									{/if}
									{#if isAdmin}
										<ConfirmAction
											title="Inativar processo?"
											description="O processo será inativado e deixará de aparecer neste caso."
											confirmText="Inativar"
											buttonVariant="destructive"
											onConfirm={() => deleteProcesso(processo.id)}
											bloqueio={$soConsulta}
											triggerClass={cn(
												buttonVariants({ variant: 'ghost', size: 'sm' }),
												'text-destructive hover:text-destructive'
											)}
										>
											{#snippet trigger()}
												<Trash2 class="h-4 w-4" />
											{/snippet}
										</ConfirmAction>
									{/if}
								</div>
							</div>
						{/each}
					{/if}
				</div>
			</Card.Content>
		</Card.Root>
	{:else if aba === 'arquivos'}
		<!-- O painel é o ArquivosCaso, logo abaixo, montado fora das abas. -->
	{:else if aba === 'eventos'}
		<Card.Root class="min-w-0">
			<Card.Header>
				<Card.Title class="flex flex-wrap items-center justify-between gap-2">
					<span>
						Eventos
						{#if eventos.total !== data.totalEventos}
							<span
								class="text-sm font-normal text-muted-foreground"
								data-testid="eventos-filtrados"
							>
								({eventos.total} de {data.totalEventos} com os filtros)
							</span>
						{/if}
					</span>
					<div class="flex w-full flex-col gap-2 sm:w-auto sm:flex-row sm:items-center">
						<Select.Root
							type="single"
							value={eventoTipoFiltro}
							onValueChange={(v) => filtrarEventos('evento_tipo', v)}
						>
							<Select.Trigger class="w-full sm:w-[200px]" aria-label="Filtrar eventos por tipo">
								{eventoTipoOptions.find((o) => o.value === eventoTipoFiltro)?.label ??
									eventoTipoFiltro}
							</Select.Trigger>
							<Select.Content>
								{#each eventoTipoOptions as option (option.value)}
									<Select.Item value={option.value}>{option.label}</Select.Item>
								{/each}
							</Select.Content>
						</Select.Root>
						<Select.Root
							type="single"
							value={eventoOrigemFiltro}
							onValueChange={(v) => filtrarEventos('evento_origem', v)}
						>
							<Select.Trigger class="w-full sm:w-[180px]" aria-label="Filtrar eventos por origem">
								{eventoOrigemOptions.find((o) => o.value === eventoOrigemFiltro)?.label ??
									eventoOrigemFiltro}
							</Select.Trigger>
							<Select.Content>
								{#each eventoOrigemOptions as option (option.value)}
									<Select.Item value={option.value}>{option.label}</Select.Item>
								{/each}
							</Select.Content>
						</Select.Root>
						<Button
							variant="default"
							size="sm"
							onclick={() => (eventoDialogOpen = true)}
							{...$soConsulta}
						>
							<Plus class="h-4 w-4" /> Novo Evento
						</Button>
					</div>
				</Card.Title>
			</Card.Header>
			<Card.Content class="min-w-0">
				<DataTable
					data={eventosListados}
					columns={eventoColumns}
					actions={{ buttons: eventoButtons }}
					emptyText="Nenhum evento associado a este caso."
					onPageChange={(n) => paginar('eventos_page', n)}
				/>
			</Card.Content>
		</Card.Root>
	{:else if aba === 'lembretes'}
		<Card.Root>
			<Card.Header>
				<Card.Title class="flex flex-wrap items-center justify-between gap-2">
					<span class="flex items-center gap-2"><Bell class="h-5 w-5" /> Lembretes</span>
					<Button variant="default" size="sm" onclick={openNewLembrete} {...$soConsulta}>
						<Plus class="h-4 w-4" /> Novo Lembrete
					</Button>
				</Card.Title>
			</Card.Header>
			<Card.Content>
				{#if lembretes.length === 0}
					<p class="text-sm text-muted-foreground">Nenhum lembrete para este caso.</p>
				{:else}
					<div class="space-y-2">
						{#each lembretes as lembrete (lembrete.id)}
							<div class="flex items-start justify-between gap-2 rounded-md border p-3">
								<div class="min-w-0 space-y-1">
									<p class="font-medium break-words">
										#{lembrete.num_lembrete} — {lembrete.descricao}
									</p>
									<p class="text-sm text-muted-foreground">
										Notificar em {formatDateOnly(lembrete.data_lembrete)}
										{#if lembrete.usuario}· Responsável: {lembrete.usuario.nome}{/if}
									</p>
								</div>
								<div class="flex shrink-0 gap-1">
									<Button
										variant="ghost"
										size="sm"
										onclick={() => openEditLembrete(lembrete)}
										title="Editar lembrete"
										{...$soConsulta}
									>
										<Edit class="h-4 w-4" />
									</Button>
									<Button
										variant="ghost"
										size="sm"
										onclick={() => deleteLembrete(lembrete.id)}
										title="Excluir lembrete"
										{...$soConsulta}
									>
										<Trash2 class="h-4 w-4 text-destructive" />
									</Button>
								</div>
							</div>
						{/each}
					</div>
				{/if}
			</Card.Content>
		</Card.Root>
	{:else if aba === 'historico'}
		<Card.Root>
			<Card.Header>
				<Card.Title class="flex items-center gap-2">
					<History class="h-5 w-5" /> Histórico
				</Card.Title>
			</Card.Header>
			<Card.Content>
				{#if historico.length === 0}
					<p class="text-sm text-muted-foreground">Nenhum registro no histórico.</p>
				{:else}
					<div class="space-y-3">
						{#each historico as item (item.id)}
							<div class="flex items-start gap-3 border-l-2 border-muted pl-3">
								<div class="min-w-0 space-y-0.5">
									<p class="text-sm font-medium">
										{acaoLabels[item.acao ?? ''] ?? item.acao ?? 'Alteração'}
										{#if item.usuario}<span class="font-normal text-muted-foreground">
												· {item.usuario.nome}
											</span>{/if}
									</p>
									{#if item.descricao}
										<p class="text-sm break-words text-muted-foreground">{item.descricao}</p>
									{/if}
									<p class="text-xs text-muted-foreground">{formatDateTime(item.data)}</p>
								</div>
							</div>
						{/each}
					</div>
					{#if data.historico.total > data.historico.per_page}
						<Paginacao
							total={data.historico.total}
							page={data.historico.page}
							per_page={data.historico.per_page}
							onPageChange={(n) => paginar('historico_page', n)}
						/>
					{/if}
				{/if}
			</Card.Content>
		</Card.Root>
	{:else}
		<InfoCard title="Informações de Auditoria" items={auditInfoData} />
	{/if}

	<!-- Fora do {#if}: trocar de aba não desmonta um upload em curso. -->
	<ArquivosCaso
		{arquivos}
		casoId={caso.id}
		{podeAnexar}
		{podeGerirAnexos}
		visivel={aba === 'arquivos'}
		onArquivosChange={(lista) => (arquivos = lista)}
	/>
</div>

<!-- Diálogos fora das abas: trocar de seção não desmonta rascunho aberto (#471). -->
<EventoDialog {eventoFormData} bind:open={eventoDialogOpen} onSuccess={refreshAll} />
<ProcessoDialog
	casoId={caso.id}
	clientes={caso.clientes ?? []}
	processo={editingProcesso}
	formData={data.processoFormData}
	bind:open={processoDialogOpen}
	onSuccess={refreshAll}
/>
<LembreteDialog
	casoId={caso.id}
	lembrete={editingLembrete}
	bind:open={lembreteDialogOpen}
	onSuccess={refreshLembretes}
/>
