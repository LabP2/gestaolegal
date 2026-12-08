<script lang="ts">
	import { soConsulta } from '#lib/stores/unidade.ts';
	import { formatarCnj } from '#lib/utils/cnj.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { nomeOriginalArquivo } from '#lib/utils/arquivos.ts';
	import { Button, buttonVariants } from '#lib/components/ui/button/index.ts';
	import * as Card from '#lib/components/ui/card/index.ts';
	import ConfirmAction from '#lib/components/confirm-action.svelte';
	import { cn } from '#lib/utils.ts';
	import InfoCard from '#lib/components/ui/info-card.svelte';
	import type { PageProps } from './$types';
	import { SITUACAO_DEFERIMENTO_OPTIONS } from '#lib/constants/situacao-deferimento.ts';
	import Edit from '@lucide/svelte/icons/edit';
	import User from '@lucide/svelte/icons/user';
	import { Eye, File, Plus, FileText, Download, Upload, Trash2 } from '@lucide/svelte';
	import DataTable, { type Column } from '#lib/components/data-table.svelte';
	import EventoDialog from '#lib/components/evento-dialog.svelte';
	import ProcessoDialog from '#lib/components/processo-dialog.svelte';
	import type { Evento } from '#lib/types/evento.ts';
	import type { Processo } from '#lib/types/index.ts';
	import type { Paginated } from '#lib/types/paginated.ts';
	import type { TipoEvento } from '#lib/constants/tipo_evento.ts';
	import { TIPO_EVENTO, TIPO_EVENTO_OPTIONS } from '#lib/constants/tipo_evento.ts';
	import * as Select from '#lib/components/ui/select/index.ts';
	import RefreshCw from '@lucide/svelte/icons/refresh-cw';
	import type { BadgeVariant } from '#lib/components/ui/badge/index.ts';
	import { toast } from 'svelte-sonner';
	import { api, apiFetch } from '#lib/api-client.ts';
	import { ApiException, CASO_PAPEIS_ANEXAM, CASO_PAPEIS_GEREM_ANEXOS } from '#lib/types/index.ts';
	import LembreteDialog from '#lib/components/lembrete-dialog.svelte';
	import type { Lembrete } from '#lib/types/index.ts';
	import { refreshAll } from '$app/navigation';
	import { onMount } from 'svelte';
	import { existeRascunho } from '#lib/forms/rascunho.svelte.ts';
	import { Bell, History, Newspaper } from '@lucide/svelte';
	import { formatDateOnly } from '#lib/utils/date.ts';

	let { data }: PageProps = $props();
	const { caso, eventoFormData, eventos: initialEventos } = $derived(data);
	const unidadeCaso = $derived(
		data.me?.unidades?.find((unidade) => unidade.id === caso.unidade_id)
	);
	const lembretes = $derived(data.lembretes ?? []);
	const historico = $derived(data.historico?.items ?? []);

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
		indeferimento: 'Indeferimento'
	};

	let arquivos = $derived(caso.arquivos || []);
	let fileInput: HTMLInputElement;
	let replaceInput: HTMLInputElement;
	let isUploading = $state(false);
	// Anexo cuja substituição está em andamento (equivale ao "editar arquivo" da v2).
	let replacingId = $state<number | null>(null);

	function getSituacaoLabel(situacao: string) {
		const option = SITUACAO_DEFERIMENTO_OPTIONS.find((opt) => opt.value === situacao);
		return option?.label || situacao;
	}

	function formatDateTime(dateString: string) {
		const date = new Date(dateString);
		return date.toLocaleString('pt-BR');
	}

	const caseInfoData = $derived([
		{
			label: 'Área do Direito',
			value: caso.area_direito,
			formatter: (v: string) => v.charAt(0).toUpperCase() + v.slice(1)
		},
		...(caso.sub_area ? [{ label: 'Sub-área', value: caso.sub_area }] : []),
		{ label: 'Situação do Deferimento', value: getSituacaoLabel(caso.situacao_deferimento) },
		{ label: 'Status', value: caso.status ? 'Ativo' : 'Inativo' },
		...(caso.justif_indeferimento
			? [{ label: 'Justificativa de Indeferimento', value: caso.justif_indeferimento }]
			: [])
	]);

	const responsiblesData = $derived([
		{ label: 'Orientador', value: caso.orientador?.nome || '--' },
		{ label: 'Estagiário', value: caso.estagiario?.nome || '--' },
		{ label: 'Colaborador', value: caso.colaborador?.nome || '--' }
	]);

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
		{ header: 'Responsável', key: 'usuario_responsavel.nome', class: 'w-[200px]' }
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
			await refreshEventos();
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

	let eventos = $derived(initialEventos);
	let eventoTipoFiltro = $state('todos');
	let eventoOrigemFiltro = $state('todos');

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

	async function refreshEventos() {
		// api.get already unwraps the response body — it returns the paginated
		// data directly, so there is no Response.json() to call here.
		const params = new URLSearchParams();
		if (eventoTipoFiltro !== 'todos') params.set('tipo', eventoTipoFiltro);
		if (eventoOrigemFiltro !== 'todos') params.set('origem', eventoOrigemFiltro);
		const query = params.toString();
		eventos = await api.get<Paginated<Evento>>(
			`caso/${caso.id}/eventos${query ? `?${query}` : ''}`
		);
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

	// #326: depois do novo login a tela volta, mas o diálogo não; reabre o que tem rascunho.
	onMount(() => {
		const editado = processos.find((p) => existeRascunho(`processo:${p.id}`));
		if (existeRascunho(`processo:novo:${caso.id}`)) openNewProcesso();
		else if (editado) openEditProcesso(editado);
		else if (existeRascunho('evento:novo')) eventoDialogOpen = true;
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

	async function handleFileUpload() {
		const file = fileInput.files?.[0];
		if (!file) return;

		isUploading = true;
		const formData = new FormData();
		formData.append('arquivo', file);

		try {
			const newArquivo = await api.post<any>(`caso/${caso.id}/arquivos`, formData, {
				headers: {}
			});

			arquivos = [...arquivos, newArquivo];
			toast.success('Arquivo enviado com sucesso');
			fileInput.value = '';
		} catch (err) {
			if (err instanceof ApiException) {
				toast.error(err.message);
			} else {
				toast.error('Erro ao enviar arquivo');
				console.error(err);
			}
		} finally {
			isUploading = false;
		}
	}

	function startReplace(arquivoId: number) {
		replacingId = arquivoId;
		replaceInput?.click();
	}

	async function handleFileReplace() {
		const file = replaceInput.files?.[0];
		const arquivoId = replacingId;
		if (!file || arquivoId === null) return;

		isUploading = true;
		const formData = new FormData();
		formData.append('arquivo', file);

		try {
			const atualizado = await api.put<any>(`caso/${caso.id}/arquivos/${arquivoId}`, formData, {
				headers: {}
			});
			arquivos = arquivos.map((a) => (a.id === arquivoId ? atualizado : a));
			toast.success('Arquivo substituído com sucesso');
		} catch (err) {
			if (err instanceof ApiException) toast.error(err.message);
			else toast.error('Erro ao substituir arquivo');
		} finally {
			isUploading = false;
			replacingId = null;
			replaceInput.value = '';
		}
	}

	async function handleDownload(arquivo: any) {
		try {
			const response = await apiFetch(`caso/${caso.id}/arquivos/${arquivo.id}/download`);

			if (!response.ok) {
				throw new Error('Erro ao baixar arquivo');
			}

			const blob = await response.blob();
			const url = window.URL.createObjectURL(blob);
			const a = document.createElement('a');
			a.href = url;
			a.download = nomeOriginalArquivo(arquivo.link_arquivo);
			document.body.appendChild(a);
			a.click();
			window.URL.revokeObjectURL(url);
			document.body.removeChild(a);
		} catch (error) {
			toast.error(mensagemDeErro(error, 'Erro ao baixar arquivo'));
			console.error(error);
		}
	}

	async function handleDelete(arquivoId: number) {
		if (!confirm('Tem certeza que deseja deletar este arquivo?')) return;

		try {
			await api.delete(`caso/${caso.id}/arquivos/${arquivoId}`);
			arquivos = arquivos.filter((a) => a.id !== arquivoId);
			toast.success('Arquivo deletado com sucesso');
		} catch (err) {
			if (err instanceof ApiException) {
				toast.error(err.message);
			} else {
				toast.error('Erro ao deletar arquivo');
				console.error(err);
			}
		}
	}
</script>

<div class="space-y-6">
	<div class="flex items-center justify-between">
		<div>
			<h1 class="text-3xl font-bold tracking-tight">Caso #{caso.id}</h1>
			<p class="font-medium">Unidade: {unidadeCaso?.nome ?? 'Não informada'}</p>
			<p class="text-muted-foreground capitalize">{caso.area_direito}</p>
		</div>
		<div class="flex gap-2">
			<Button variant="outline" href="/casos">Voltar</Button>
			<Button href="/casos/{caso.id}/editar" {...$soConsulta}>
				<Edit class="mr-2 h-4 w-4" />
				Editar
			</Button>
		</div>
	</div>

	<div class="grid gap-6 md:grid-cols-2">
		<InfoCard title="Informações do Caso" items={caseInfoData} />
		<InfoCard title="Responsáveis" items={responsiblesData} />

		{#if caso.descricao}
			<Card.Root class="md:col-span-2">
				<Card.Header>
					<Card.Title>Descrição</Card.Title>
				</Card.Header>
				<Card.Content>
					<p class="text-sm">{caso.descricao}</p>
				</Card.Content>
			</Card.Root>
		{/if}

		{#if caso.clientes && caso.clientes.length > 0}
			<Card.Root>
				<Card.Header>
					<Card.Title>Clientes</Card.Title>
				</Card.Header>
				<Card.Content>
					<div class="space-y-2">
						{#each caso.clientes as cliente}
							<div class="flex items-center justify-between rounded-lg bg-muted/50 p-2">
								<div class="flex items-center gap-2">
									<User class="h-4 w-4" />
									<span>{cliente.nome}</span>
								</div>
								<Button variant="ghost" size="sm" href="/plantao/atendidos-assistidos/{cliente.id}">
									<Eye class="h-4 w-5" />
								</Button>
							</div>
						{/each}
					</div>
				</Card.Content>
			</Card.Root>
		{/if}
		<InfoCard title="Informações de Auditoria" items={auditInfoData} />
	</div>
	<div class="grid gap-6 md:grid-cols-2">
		<Card.Root>
			<Card.Header>
				<Card.Title class="flex items-center justify-between">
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

		<Card.Root>
			<Card.Header>
				<Card.Title class="flex items-center justify-between">
					<span>Arquivos</span>
					{#if podeAnexar}
						<Button
							variant="default"
							size="sm"
							onclick={() => fileInput?.click()}
							disabled={isUploading}
							{...$soConsulta}
						>
							<Upload class="mr-2 h-4 w-4" />
							{isUploading ? 'Enviando...' : 'Upload'}
						</Button>
					{/if}
				</Card.Title>
			</Card.Header>
			<Card.Content>
				<input type="file" bind:this={fileInput} onchange={handleFileUpload} class="hidden" />
				<input
					type="file"
					accept="application/pdf"
					bind:this={replaceInput}
					onchange={handleFileReplace}
					class="hidden"
				/>
				<div class="space-y-2">
					{#if !arquivos || arquivos.length === 0}
						<div class="py-8 text-center text-muted-foreground">
							<p>Nenhum arquivo anexado a este caso.</p>
						</div>
					{:else}
						{#each arquivos as arquivo}
							<div class="flex items-center justify-between rounded-lg bg-muted/50 p-3">
								<div class="flex items-center gap-2">
									<FileText class="h-5 w-5" />
									<div class="text-sm">
										<span>{nomeOriginalArquivo(arquivo.link_arquivo)}</span>
										{#if arquivo.indisponivel_origem}
											<p class="text-muted-foreground">Arquivo indisponível no acervo original</p>
										{/if}
									</div>
								</div>
								<div class="flex gap-1">
									<Button
										variant="ghost"
										size="sm"
										disabled={arquivo.indisponivel_origem}
										onclick={() => handleDownload(arquivo)}
										title="Baixar"
									>
										<Download class="h-4 w-4" />
									</Button>
									{#if podeGerirAnexos}
										<Button
											variant="ghost"
											size="sm"
											onclick={() => startReplace(arquivo.id)}
											disabled={isUploading}
											title="Substituir arquivo"
											{...$soConsulta}
										>
											<RefreshCw class="h-4 w-4" />
										</Button>
										<Button
											variant="ghost"
											size="sm"
											onclick={() => handleDelete(arquivo.id)}
											title="Excluir arquivo"
											{...$soConsulta}
										>
											<Trash2 class="h-4 w-4 text-destructive" />
										</Button>
									{/if}
								</div>
							</div>
						{/each}
					{/if}
				</div>
			</Card.Content>
		</Card.Root>
	</div>

	<Card.Root>
		<Card.Header>
			<Card.Title class="flex flex-wrap items-center justify-between gap-2">
				<span>Eventos</span>
				<div class="flex items-center gap-2">
					<Select.Root
						type="single"
						bind:value={eventoTipoFiltro}
						onValueChange={() => refreshEventos()}
					>
						<Select.Trigger class="w-[200px]" aria-label="Filtrar eventos por tipo">
							{eventoTipoOptions.find((o) => o.value === eventoTipoFiltro)?.label}
						</Select.Trigger>
						<Select.Content>
							{#each eventoTipoOptions as option (option.value)}
								<Select.Item value={option.value}>{option.label}</Select.Item>
							{/each}
						</Select.Content>
					</Select.Root>
					<Select.Root
						type="single"
						bind:value={eventoOrigemFiltro}
						onValueChange={() => refreshEventos()}
					>
						<Select.Trigger class="w-[180px]" aria-label="Filtrar eventos por origem">
							{eventoOrigemOptions.find((o) => o.value === eventoOrigemFiltro)?.label}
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
		<Card.Content>
			<DataTable
				data={eventosListados}
				columns={eventoColumns}
				actions={{ buttons: eventoButtons }}
				emptyText="Nenhum evento associado a este caso."
			/>
		</Card.Content>
	</Card.Root>

	<Card.Root>
		<Card.Header>
			<Card.Title class="flex items-center justify-between">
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
						<div class="flex items-start justify-between rounded-md border p-3">
							<div class="space-y-1">
								<p class="font-medium">#{lembrete.num_lembrete} — {lembrete.descricao}</p>
								<p class="text-sm text-muted-foreground">
									Notificar em {formatDateOnly(lembrete.data_lembrete)}
									{#if lembrete.usuario}· Responsável: {lembrete.usuario.nome}{/if}
								</p>
							</div>
							<div class="flex gap-1">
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

	<Card.Root>
		<Card.Header>
			<Card.Title class="flex items-center gap-2"><History class="h-5 w-5" /> Histórico</Card.Title>
		</Card.Header>
		<Card.Content>
			{#if historico.length === 0}
				<p class="text-sm text-muted-foreground">Nenhum registro no histórico.</p>
			{:else}
				<div class="space-y-3">
					{#each historico as item (item.id)}
						<div class="flex items-start gap-3 border-l-2 border-muted pl-3">
							<div class="space-y-0.5">
								<p class="text-sm font-medium">
									{acaoLabels[item.acao ?? ''] ?? item.acao ?? 'Alteração'}
									{#if item.usuario}<span class="font-normal text-muted-foreground">
											· {item.usuario.nome}
										</span>{/if}
								</p>
								{#if item.descricao}
									<p class="text-sm text-muted-foreground">{item.descricao}</p>
								{/if}
								<p class="text-xs text-muted-foreground">{formatDateTime(item.data)}</p>
							</div>
						</div>
					{/each}
				</div>
			{/if}
		</Card.Content>
	</Card.Root>
</div>

<EventoDialog {eventoFormData} bind:open={eventoDialogOpen} onSuccess={refreshEventos} />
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
