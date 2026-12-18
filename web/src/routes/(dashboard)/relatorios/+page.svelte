<script lang="ts">
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import * as Card from '#lib/components/ui/card/index.ts';
	import * as Select from '#lib/components/ui/select/index.ts';
	import { ApiException } from '#lib/types/index.ts';
	import * as Table from '#lib/components/ui/table/index.ts';
	import { Input } from '#lib/components/ui/input/index.ts';
	import { Label } from '#lib/components/ui/label/index.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import { Badge } from '#lib/components/ui/badge/index.ts';
	import Checkbox from '#lib/components/ui/checkbox/checkbox.svelte';
	import { AREA_DIREITO_OPTIONS } from '#lib/constants/index.ts';
	import { SITUACAO_DEFERIMENTO_OPTIONS } from '#lib/constants/situacao-deferimento.ts';
	import { api } from '#lib/api-client.ts';
	import { baixarArquivoDaApi } from '#lib/utils/download.ts';
	import Paginacao from '#lib/components/paginacao.svelte';
	import { unidadeAtiva } from '#lib/stores/unidade.ts';
	import { toast } from 'svelte-sonner';
	import Download from '@lucide/svelte/icons/download';

	import { getUserRoleLabel } from '#lib/constants/user-roles.ts';

	type ReportRow = {
		area_direito?: string;
		situacao_deferimento?: string;
		quantidade: number;
	};

	// Relatório "Horário de chegada e saída dos usuários", herdado da v2.
	type PresencaRow = {
		id: number;
		id_usuario: number;
		nome: string;
		urole: string;
		data: string;
		entrada: string;
		saida: string;
		confirmacao: string;
	};
	type PlantaoRow = {
		id: number;
		id_usuario: number;
		nome: string;
		urole: string;
		data: string;
		confirmacao: string;
	};
	type HorariosResult = {
		presencas: PresencaRow[];
		plantoes: PlantaoRow[];
		total_presencas: number;
		total_plantoes: number;
	};
	type UsuarioOption = { id: number; nome: string; urole: string };

	// Relação de casos: uma linha por caso; vários valores numa célula, separados por "; ".
	type RelacaoRow = {
		caso: number;
		caso_original: string;
		unidade: string;
		deferimento: string;
		assistidos: string;
		orientadores: string;
		estagiarios: string;
		processos: string;
	};
	const COLUNAS_RELACAO: [keyof RelacaoRow, string][] = [
		['caso', 'Nº do caso atual'],
		['caso_original', 'Nº do caso original'],
		['unidade', 'Unidade'],
		['deferimento', 'Deferimento'],
		['assistidos', 'Assistido(s)'],
		['orientadores', 'Orientador(es)'],
		['estagiarios', 'Estagiário(s)'],
		['processos', 'Processos vinculados']
	];

	const HORARIOS = 'horarios';
	const RELACAO = 'casos-relacao';

	const confirmacaoLabels: Record<string, string> = {
		aberto: 'Não conferido',
		confirmar: 'Confirmado',
		divergencia: 'Divergência',
		ausencia: 'Ausência'
	};

	const reportTypes = [
		{
			value: 'casos-por-orientacao',
			label: 'Casos por Orientação Jurídica',
			dimensionLabel: 'Área do Direito',
			dimensionKey: 'area_direito'
		},
		{
			value: 'casos-por-status',
			label: 'Casos por Situação',
			dimensionLabel: 'Situação',
			dimensionKey: 'situacao_deferimento'
		},
		{
			value: 'casos-cadastrados',
			label: 'Casos Cadastrados por Área',
			dimensionLabel: 'Área do Direito',
			dimensionKey: 'area_direito'
		},
		{
			value: RELACAO,
			label: 'Relação de Casos',
			dimensionLabel: 'Caso',
			dimensionKey: 'caso'
		},
		{
			value: HORARIOS,
			label: 'Horário de chegada e saída dos usuários',
			dimensionLabel: 'Usuário',
			dimensionKey: 'usuario'
		}
	] as const;

	const areaLabels = Object.fromEntries(AREA_DIREITO_OPTIONS.map((o) => [o.value, o.label]));
	const situacaoLabels = Object.fromEntries(
		SITUACAO_DEFERIMENTO_OPTIONS.map((o) => [o.value, o.label])
	);

	let reportType = $state<string>('casos-por-orientacao');
	let dataInicio = $state('');
	let dataFinal = $state('');
	let selectedAreas = $state<string[]>([]);
	let loading = $state(false);
	let rows = $state<ReportRow[] | null>(null);
	let total = $state(0);
	let generatedType = $state<(typeof reportTypes)[number] | null>(null);

	const currentType = $derived(reportTypes.find((r) => r.value === reportType)!);
	const isHorarios = $derived(reportType === HORARIOS);

	let usuarios = $state<UsuarioOption[] | null>(null);
	let selectedUsuarios = $state<number[]>([]);
	let horarios = $state<HorariosResult | null>(null);
	let relacao = $state<RelacaoRow[] | null>(null);
	let relacaoParams = $state('');
	// Só a tela é paginada; XLSX e PDF trazem todos os casos.
	const POR_PAGINA_RELACAO = 50;
	let paginaRelacao = $state(1);
	const relacaoVisivel = $derived(
		relacao?.slice((paginaRelacao - 1) * POR_PAGINA_RELACAO, paginaRelacao * POR_PAGINA_RELACAO) ??
			[]
	);
	let baixando = $state<string | null>(null);

	function toggleArea(area: string, checked: boolean) {
		selectedAreas = checked ? [...selectedAreas, area] : selectedAreas.filter((a) => a !== area);
	}

	function toggleUsuario(id: number, checked: boolean) {
		selectedUsuarios = checked
			? [...selectedUsuarios, id]
			: selectedUsuarios.filter((u) => u !== id);
	}

	// A lista de usuários só é buscada quando o relatório de horários é escolhido.
	$effect(() => {
		if (isHorarios && usuarios === null) {
			api
				.get<{ items: UsuarioOption[] }>('user/opcoes')
				.then((data) => (usuarios = data.items))
				.catch(() => {
					usuarios = [];
					toast.error('Erro ao carregar a lista de usuários');
				});
		}
	});

	function formatData(iso: string): string {
		const [ano, mes, dia] = iso.split('-');
		return `${dia}/${mes}/${ano}`;
	}

	function confirmacaoLabel(valor: string): string {
		return confirmacaoLabels[valor] ?? valor;
	}

	function dimensionLabelFor(row: ReportRow, type: (typeof reportTypes)[number]): string {
		if (type.dimensionKey === 'situacao_deferimento') {
			return situacaoLabels[row.situacao_deferimento ?? ''] ?? row.situacao_deferimento ?? '—';
		}
		return areaLabels[row.area_direito ?? ''] ?? row.area_direito ?? '—';
	}

	function limparResultados() {
		rows = null;
		horarios = null;
		relacao = null;
	}

	// O resultado é da unidade em que foi gerado: na troca de unidade, sai da tela
	// (e os downloads com ele), e resposta que chegar depois é descartada.
	let geracao = 0;
	$effect(() => {
		void $unidadeAtiva;
		geracao++;
		limparResultados();
	});

	async function generate() {
		if (!dataInicio || !dataFinal) {
			toast.error('Informe a data inicial e final');
			return;
		}
		const minha = ++geracao;
		loading = true;
		limparResultados();
		try {
			const params = new URLSearchParams({
				data_inicio: dataInicio,
				data_final: dataFinal
			});

			if (reportType === HORARIOS) {
				if (selectedUsuarios.length > 0) params.set('usuarios', selectedUsuarios.join(','));
				const data = await api.get<HorariosResult>(`relatorio/horarios?${params.toString()}`);
				if (minha !== geracao) return;
				horarios = data;
				generatedType = currentType;
				return;
			}

			if (selectedAreas.length > 0) params.set('areas', selectedAreas.join(','));

			if (reportType === RELACAO) {
				const data = await api.get<{ items: RelacaoRow[] }>(`relatorio/${RELACAO}?${params}`);
				if (minha !== geracao) return;
				relacao = data.items;
				paginaRelacao = 1;
				relacaoParams = params.toString();
				generatedType = currentType;
				return;
			}

			const data = await api.get<{ items: ReportRow[]; total: number }>(
				`relatorio/${reportType}?${params.toString()}`
			);
			if (minha !== geracao) return;
			rows = data.items;
			total = data.total;
			generatedType = currentType;
		} catch (err) {
			if (err instanceof ApiException && err.statusCode === 403) {
				toast.error(
					mensagemDeErro(
						err,
						'Você não tem permissão para gerar este relatório. Contate o administrador.'
					)
				);
			} else {
				toast.error('Erro ao gerar relatório');
			}
		} finally {
			loading = false;
		}
	}

	async function baixarRelacao(formato: 'xlsx' | 'pdf') {
		const params = new URLSearchParams(relacaoParams);
		baixando = formato;
		try {
			await baixarArquivoDaApi(
				`relatorio/${RELACAO}?${relacaoParams}&formato=${formato}`,
				`relacao-casos_${params.get('data_inicio')}_${params.get('data_final')}.${formato}`
			);
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Erro ao baixar o relatório'));
		} finally {
			baixando = null;
		}
	}

	function baixarCsv(nome: string, linhas: string[]) {
		// BOM para o Excel reconhecer UTF-8.
		const csv = '\ufeff' + linhas.join('\n');
		const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
		const url = URL.createObjectURL(blob);
		const a = document.createElement('a');
		a.href = url;
		a.download = nome;
		a.click();
		URL.revokeObjectURL(url);
	}

	function downloadCsv() {
		if (!generatedType) return;

		if (horarios) {
			const linhas = ['Presenças', 'Data;Nome;Cargo;Entrada;Saída;Conferência'];
			for (const p of horarios.presencas) {
				linhas.push(
					`${formatData(p.data)};${p.nome};${getUserRoleLabel(p.urole)};${p.entrada};${p.saida};${confirmacaoLabel(p.confirmacao)}`
				);
			}
			linhas.push('', 'Plantões', 'Data;Nome;Cargo;Conferência');
			for (const m of horarios.plantoes) {
				linhas.push(
					`${formatData(m.data)};${m.nome};${getUserRoleLabel(m.urole)};${confirmacaoLabel(m.confirmacao)}`
				);
			}
			baixarCsv(`horarios_${dataInicio}_${dataFinal}.csv`, linhas);
			return;
		}

		if (!rows) return;
		const header = `${generatedType.dimensionLabel};Quantidade`;
		const lines = rows.map((r) => `${dimensionLabelFor(r, generatedType!)};${r.quantidade}`);
		lines.push(`Total;${total}`);
		baixarCsv(`${generatedType.value}_${dataInicio}_${dataFinal}.csv`, [header, ...lines]);
	}
</script>

<div class="w-full min-w-0 space-y-6">
	<div>
		<h1 class="text-3xl font-bold tracking-tight">Relatórios</h1>
		<p class="mt-2 text-muted-foreground">
			Gere relatórios por intervalo de datas e área do direito.
		</p>
	</div>

	<Card.Root>
		<Card.Header>
			<Card.Title>Parâmetros</Card.Title>
		</Card.Header>
		<Card.Content class="space-y-4">
			<div class="grid gap-4 md:grid-cols-[2fr_1fr_1fr]">
				<div class="min-w-0 space-y-1">
					<Label>Tipo de Relatório</Label>
					<Select.Root type="single" bind:value={reportType}>
						<Select.Trigger class="w-full" title={currentType.label}>
							<span class="truncate">{currentType.label}</span>
						</Select.Trigger>
						<Select.Content>
							{#each reportTypes as rt}
								<Select.Item value={rt.value}>{rt.label}</Select.Item>
							{/each}
						</Select.Content>
					</Select.Root>
				</div>
				<div class="space-y-1">
					<Label for="data-inicio">Data Inicial</Label>
					<Input id="data-inicio" type="date" bind:value={dataInicio} />
				</div>
				<div class="space-y-1">
					<Label for="data-final">Data Final</Label>
					<Input id="data-final" type="date" bind:value={dataFinal} />
				</div>
			</div>

			{#if isHorarios}
				<div class="space-y-2">
					<Label>Usuários (opcional — vazio = todos)</Label>
					{#if usuarios === null}
						<p class="text-sm text-muted-foreground">Carregando usuários...</p>
					{:else if usuarios.length === 0}
						<p class="text-sm text-muted-foreground">Nenhum usuário ativo encontrado.</p>
					{:else}
						<div
							class="grid max-h-64 gap-2 overflow-y-auto rounded-md border p-3 sm:grid-cols-2 lg:grid-cols-3"
						>
							{#each usuarios as usuario (usuario.id)}
								<label class="flex cursor-pointer items-center gap-2">
									<Checkbox
										checked={selectedUsuarios.includes(usuario.id)}
										onCheckedChange={(c) => toggleUsuario(usuario.id, !!c)}
									/>
									<span class="truncate text-sm" title={usuario.nome}>
										{usuario.nome}
										<span class="text-muted-foreground"> · {getUserRoleLabel(usuario.urole)}</span>
									</span>
								</label>
							{/each}
						</div>
					{/if}
				</div>
			{:else}
				<div class="space-y-2">
					<Label>Áreas do Direito (opcional — vazio = todas)</Label>
					<div class="flex flex-wrap gap-4">
						{#each AREA_DIREITO_OPTIONS as area}
							<label class="flex cursor-pointer items-center gap-2">
								<Checkbox
									checked={selectedAreas.includes(area.value)}
									onCheckedChange={(c) => toggleArea(area.value, !!c)}
								/>
								<span class="text-sm">{area.label}</span>
							</label>
						{/each}
					</div>
				</div>
			{/if}

			<div class="flex justify-end">
				<Button onclick={generate} disabled={loading}>
					{loading ? 'Gerando...' : 'Gerar Relatório'}
				</Button>
			</div>
		</Card.Content>
	</Card.Root>

	{#if relacao}
		<Card.Root>
			<Card.Header>
				<Card.Title class="flex flex-wrap items-center justify-between gap-2">
					<span>{generatedType?.label} ({relacao.length})</span>
					<span class="flex gap-2">
						{#each ['xlsx', 'pdf'] as const as formato}
							<Button
								variant="outline"
								size="sm"
								onclick={() => baixarRelacao(formato)}
								disabled={relacao.length === 0 || baixando !== null}
							>
								<Download class="mr-2 h-4 w-4" />
								{baixando === formato ? 'Baixando...' : `Baixar ${formato.toUpperCase()}`}
							</Button>
						{/each}
					</span>
				</Card.Title>
			</Card.Header>
			<Card.Content>
				{#if relacao.length === 0}
					<p class="text-sm text-muted-foreground">
						Nenhum caso para o período e filtros selecionados.
					</p>
				{:else}
					<div class="relative overflow-x-auto [contain:inline-size]">
						<Table.Root>
							<Table.Header>
								<Table.Row>
									{#each COLUNAS_RELACAO as [, titulo]}
										<Table.Head>{titulo}</Table.Head>
									{/each}
								</Table.Row>
							</Table.Header>
							<Table.Body>
								{#each relacaoVisivel as linha (linha.caso)}
									<Table.Row>
										{#each COLUNAS_RELACAO as [chave]}
											<Table.Cell class="whitespace-normal">{linha[chave]}</Table.Cell>
										{/each}
									</Table.Row>
								{/each}
							</Table.Body>
						</Table.Root>
					</div>
					{#if relacao.length > POR_PAGINA_RELACAO}
						<Paginacao
							total={relacao.length}
							page={paginaRelacao}
							per_page={POR_PAGINA_RELACAO}
							onPageChange={(n) => {
								paginaRelacao = n;
							}}
						/>
					{/if}
				{/if}
			</Card.Content>
		</Card.Root>
	{:else if horarios}
		<Card.Root>
			<Card.Header>
				<Card.Title class="flex items-center justify-between">
					<span>{generatedType?.label}</span>
					<Button
						variant="outline"
						size="sm"
						onclick={downloadCsv}
						disabled={horarios.total_presencas + horarios.total_plantoes === 0}
					>
						<Download class="mr-2 h-4 w-4" /> Baixar CSV
					</Button>
				</Card.Title>
			</Card.Header>
			<Card.Content class="space-y-6">
				<section class="space-y-2">
					<h3 class="text-lg font-semibold">Presenças ({horarios.total_presencas})</h3>
					{#if horarios.presencas.length === 0}
						<p class="text-sm text-muted-foreground">Nenhum registro de presença no período.</p>
					{:else}
						<Table.Root>
							<Table.Header>
								<Table.Row>
									<Table.Head>Data</Table.Head>
									<Table.Head>Nome</Table.Head>
									<Table.Head>Cargo</Table.Head>
									<Table.Head>Entrada</Table.Head>
									<Table.Head>Saída</Table.Head>
									<Table.Head>Conferência</Table.Head>
								</Table.Row>
							</Table.Header>
							<Table.Body>
								{#each horarios.presencas as p (p.id)}
									<Table.Row>
										<Table.Cell>{formatData(p.data)}</Table.Cell>
										<Table.Cell>{p.nome}</Table.Cell>
										<Table.Cell>{getUserRoleLabel(p.urole)}</Table.Cell>
										<Table.Cell>{p.entrada}</Table.Cell>
										<Table.Cell>{p.saida}</Table.Cell>
										<Table.Cell>
											<Badge variant="secondary">{confirmacaoLabel(p.confirmacao)}</Badge>
										</Table.Cell>
									</Table.Row>
								{/each}
							</Table.Body>
						</Table.Root>
					{/if}
				</section>

				<section class="space-y-2">
					<h3 class="text-lg font-semibold">Plantões ({horarios.total_plantoes})</h3>
					{#if horarios.plantoes.length === 0}
						<p class="text-sm text-muted-foreground">Nenhum dia de plantão marcado no período.</p>
					{:else}
						<Table.Root>
							<Table.Header>
								<Table.Row>
									<Table.Head>Data</Table.Head>
									<Table.Head>Nome</Table.Head>
									<Table.Head>Cargo</Table.Head>
									<Table.Head>Conferência</Table.Head>
								</Table.Row>
							</Table.Header>
							<Table.Body>
								{#each horarios.plantoes as m (m.id)}
									<Table.Row>
										<Table.Cell>{formatData(m.data)}</Table.Cell>
										<Table.Cell>{m.nome}</Table.Cell>
										<Table.Cell>{getUserRoleLabel(m.urole)}</Table.Cell>
										<Table.Cell>
											<Badge variant="secondary">{confirmacaoLabel(m.confirmacao)}</Badge>
										</Table.Cell>
									</Table.Row>
								{/each}
							</Table.Body>
						</Table.Root>
					{/if}
				</section>
			</Card.Content>
		</Card.Root>
	{:else if rows}
		<Card.Root>
			<Card.Header>
				<Card.Title class="flex items-center justify-between">
					<span>{generatedType?.label}</span>
					<Button variant="outline" size="sm" onclick={downloadCsv} disabled={rows.length === 0}>
						<Download class="mr-2 h-4 w-4" /> Baixar CSV
					</Button>
				</Card.Title>
			</Card.Header>
			<Card.Content>
				{#if rows.length === 0}
					<p class="text-sm text-muted-foreground">
						Nenhum resultado para o período e filtros selecionados.
					</p>
				{:else}
					<Table.Root>
						<Table.Header>
							<Table.Row>
								<Table.Head>{generatedType?.dimensionLabel}</Table.Head>
								<Table.Head class="text-right">Quantidade</Table.Head>
							</Table.Row>
						</Table.Header>
						<Table.Body>
							{#each rows as row}
								<Table.Row>
									<Table.Cell>
										<Badge variant="secondary">{dimensionLabelFor(row, generatedType!)}</Badge>
									</Table.Cell>
									<Table.Cell class="text-right font-medium">{row.quantidade}</Table.Cell>
								</Table.Row>
							{/each}
							<Table.Row class="border-t-2">
								<Table.Cell class="font-bold">Total</Table.Cell>
								<Table.Cell class="text-right font-bold">{total}</Table.Cell>
							</Table.Row>
						</Table.Body>
					</Table.Root>
				{/if}
			</Card.Content>
		</Card.Root>
	{/if}
</div>
