<script lang="ts">
	import { Button } from '#lib/components/ui/button/index.ts';
	import Abas from '#lib/components/abas.svelte';
	import DataTable from '#lib/components/data-table.svelte';
	import type { PageProps } from './$types';
	import Eye from '@lucide/svelte/icons/eye';
	import Edit from '@lucide/svelte/icons/edit';
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import {
		SITUACAO_DEFERIMENTO_BADGE_MAP,
		SITUACAO_DEFERIMENTO_OPTIONS
	} from '#lib/constants/situacao-deferimento.ts';
	import { AREA_BADGE_MAP } from '#lib/constants/index.ts';
	import { colunaUnidade, unidadeAtiva, soConsulta } from '#lib/stores/unidade.ts';
	import { api } from '#lib/api-client.ts';
	import Input from '#lib/components/ui/input/input.svelte';
	import { page } from '$app/state';
	import { afterNavigate } from '$app/navigation';
	import * as Select from '#lib/components/ui/select/index.ts';
	import Checkbox from '#lib/components/ui/checkbox/checkbox.svelte';
	import { usePaginatedFilters } from '#lib';
	import { Combobox } from 'bits-ui';
	import X from '@lucide/svelte/icons/x';
	import { toast } from 'svelte-sonner';
	import IndeferirCasoDialog from '#lib/components/indeferir-caso-dialog.svelte';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { PAPEIS_DEFERIMENTO } from '#lib/constants/user-roles.ts';
	import type { Caso } from '#lib/types/index.ts';

	let { data }: PageProps = $props();
	const { data: casos, me, estagiarios } = $derived(data);
	// A coluna "Assistido" usa os nomes das partes; o DataTable formata a lista.
	const casosListados = $derived({
		...casos,
		items: casos.items.map((c) => ({ ...c, nomes_assistidos: c.clientes.map((a) => a.nome) }))
	});

	// Abas por grupo de situação (parâmetro "grupo"); Todos é a padrão, sem parâmetro.
	const ABAS_CASOS = [
		{ id: 'em_aberto', nome: 'Em aberto' },
		{ id: 'encerrados', nome: 'Encerrados' },
		{ id: 'todos', nome: 'Todos' }
	] as const;
	const SITUACOES_DO_GRUPO: Record<string, string[]> = {
		em_aberto: ['ativo', 'aguardando_deferimento'],
		encerrados: ['indeferido', 'solucionado', 'arquivado']
	};
	const cabeNoGrupo = (situacao: string, grupo: string) =>
		!grupo || SITUACOES_DO_GRUPO[grupo].includes(situacao);
	const situacaoFilterOptions = $derived([
		{ value: 'todos', label: 'Todas as situações' },
		...SITUACAO_DEFERIMENTO_OPTIONS.filter((o) => cabeNoGrupo(o.value, filters.grupo))
	]);

	// Trocar de aba volta à primeira página e limpa a situação que não cabe na nova aba.
	function hrefAba(id: string) {
		const url = new URL(page.url.href);
		const q = url.searchParams;
		const grupo = id === 'todos' ? '' : id;
		q.delete('page');
		if (grupo) q.set('grupo', grupo);
		else q.delete('grupo');
		const situacao = q.get('situacao_deferimento') ?? '';
		if (situacao === 'em_andamento' || !cabeNoGrupo(situacao, grupo))
			q.delete('situacao_deferimento');
		return url.pathname + url.search;
	}

	type CasoFilters = {
		per_page: string;
		search: string;
		numero_caso: string;
		show_inactive: boolean;
		situacao_deferimento: string;
		grupo: string;
		participante: string;
		criado_por: string;
		estagiario: string;
	};

	function filtrosDaUrl(url: URL): CasoFilters {
		const q = url.searchParams;
		// Links antigos (e o painel, antes das abas) usavam situacao_deferimento=em_andamento.
		const legado = q.get('situacao_deferimento') === 'em_andamento';
		const grupo = legado ? 'em_aberto' : (q.get('grupo') ?? '');
		return {
			per_page: q.get('per_page') ?? '20',
			search: q.get('search') ?? '',
			numero_caso: q.get('numero_caso') ?? '',
			show_inactive: q.get('show_inactive') === 'true',
			situacao_deferimento: legado ? 'todos' : (q.get('situacao_deferimento') ?? 'todos'),
			grupo: grupo in SITUACOES_DO_GRUPO ? grupo : '',
			// Links antigos usavam ?user=me (só o responsável).
			participante: q.get('participante') ?? (q.get('user') === 'me' ? 'me' : ''),
			criado_por: q.get('criado_por') ?? '',
			estagiario: q.get('estagiario') ?? ''
		};
	}

	const { filters, applyFilters, setFilters } = usePaginatedFilters<CasoFilters>({
		initialFilters: filtrosDaUrl(new URL(page.url.href)),
		buildParams: (f) => ({
			per_page: f.per_page,
			search: f.search,
			numero_caso: f.numero_caso,
			show_inactive: f.show_inactive ? 'true' : 'false',
			situacao_deferimento: f.situacao_deferimento,
			grupo: f.grupo,
			participante: f.participante,
			criado_por: f.criado_por,
			estagiario: f.estagiario
		})
	});

	let buscaEstagiario = $state('');
	let estagiarioAberto = $state(false);
	const normalizar = (texto: string) =>
		texto
			.normalize('NFD')
			.replace(/[\u0300-\u036f]/g, '')
			.toLocaleLowerCase();
	const nomeEstagiario = $derived(
		estagiarios.find((u) => String(u.id) === filters.estagiario)?.nome ??
			(filters.estagiario ? (casos.items[0]?.estagiario?.nome ?? '') : '')
	);
	const estagiariosFiltrados = $derived(
		estagiarios.filter((u) => normalizar(u.nome).includes(normalizar(buscaEstagiario)))
	);
	function filtrarEstagiario(id: string) {
		buscaEstagiario = '';
		setFilters({ estagiario: id });
		applyFilters();
	}

	// Clicar em "Gestão de casos" estando em "Meus casos" (ou voltar no navegador)
	// mantém o mesmo componente; os filtros precisam seguir a nova URL. As
	// navegações do próprio applyFilters (goto) já partem dos filtros atuais.
	afterNavigate((nav) => {
		if (nav.shallow && nav.type === 'goto') return;
		if (nav.type !== 'goto') setFilters(filtrosDaUrl(new URL(page.url.href)));
	});

	const isAdmin = $derived(me.urole === 'admin');

	async function handleDelete(id: number) {
		if (!isAdmin) return;

		await api.delete(`caso/${id}`);

		applyFilters();
	}

	// Indeferimento em massa (admin e prof): os ids marcados valem para a página atual.
	const podeIndeferir = $derived(PAPEIS_DEFERIMENTO.includes(me.urole));
	let marcadosBrutos = $state<number[]>([]);
	let indeferirAberto = $state(false);
	let contextoSelecao = '';
	$effect(() => {
		// A seleção pertence à consulta, mesmo se o mesmo caso continuar nos resultados.
		const contexto = `${page.url.pathname}${page.url.search}:${$unidadeAtiva}`;
		if (contexto === contextoSelecao) return;
		contextoSelecao = contexto;
		marcadosBrutos = [];
		indeferirAberto = false;
	});
	// Em "Todas as unidades" não há o que marcar: gravar exige uma unidade.
	const indeferiveis = $derived(
		$soConsulta.disabled
			? []
			: casos.items
					.filter((c) => c.status && c.situacao_deferimento !== 'indeferido')
					.map((c) => c.id)
	);
	// Também descarta casos que deixaram de ser elegíveis após recarregar a lista.
	const marcados = $derived(marcadosBrutos.filter((id) => indeferiveis.includes(id)));

	function alternar(id: number, marcado: boolean) {
		marcadosBrutos = marcado ? [...marcados, id] : marcados.filter((m) => m !== id);
	}

	async function indeferirMarcados(justificativa: string) {
		try {
			const { total } = await api.post<{ total: number }>('caso/indeferir-lote', {
				ids: marcados,
				justif_indeferimento: justificativa
			});
			toast.success(total === 1 ? '1 caso indeferido.' : `${total} casos indeferidos.`);
			marcadosBrutos = [];
			applyFilters();
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível indeferir os casos selecionados.'));
			throw err; // mantém o modal aberto com a justificativa
		}
	}
</script>

{#snippet selecaoCell(caso: Caso)}
	{#if indeferiveis.includes(caso.id)}
		<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
		<span onclick={(e) => e.stopPropagation()}>
			<Checkbox
				checked={marcados.includes(caso.id)}
				onCheckedChange={(v) => alternar(caso.id, v === true)}
				aria-label={`Selecionar caso ${caso.id}`}
			/>
		</span>
	{/if}
{/snippet}

<div class="space-y-6">
	<div class="flex items-center justify-between">
		<h1 class="text-3xl font-bold tracking-tight">
			{filters.participante === 'me' ? 'Meus Casos' : 'Casos'}
		</h1>
		<Button variant="default" href="/casos/cadastrar-novo-caso" {...$soConsulta}>Novo Caso</Button>
	</div>

	<div class="grid">
		<Abas
			itens={ABAS_CASOS}
			atual={filters.grupo || 'todos'}
			rotulo="Situação dos casos"
			testid="abas-casos"
			href={hrefAba}
		/>
		<div class="rounded-lg border bg-card p-6">
			<div class="mb-4 flex items-center justify-between">
				<div class="flex w-full flex-wrap items-center justify-between gap-4">
					<div class="flex flex-wrap items-end gap-2">
						<div class="w-40">
							<label for="numero-caso" class="mb-1 block text-sm font-medium">Número do caso</label>
							<Input
								id="numero-caso"
								inputmode="numeric"
								maxlength={10}
								bind:value={filters.numero_caso}
								ondebounceinput={() => {
									setFilters({ numero_caso: filters.numero_caso.replace(/\D/g, '') });
									applyFilters();
								}}
								debounceMs={500}
								placeholder="Número exato"
							/>
						</div>
						<div class="w-full min-w-0 flex-1 sm:min-w-80">
							<label for="busca-casos" class="mb-1 block text-sm font-medium">
								Descrição, parte envolvida ou estagiário
							</label>
							<Input
								id="busca-casos"
								bind:value={filters.search}
								ondebounceinput={() => {
									setFilters({ search: filters.search });
									applyFilters();
								}}
								debounceMs={500}
								placeholder="Buscar descrição ou nome..."
							/>
						</div>
						<div class="w-full sm:w-64">
							<label for="filtro-estagiario" class="mb-1 block text-sm font-medium">
								Estagiário
							</label>
							<Combobox.Root
								type="single"
								value={filters.estagiario}
								bind:open={estagiarioAberto}
								items={estagiarios.map((u) => ({ value: String(u.id), label: u.nome }))}
								inputValue={estagiarioAberto ? buscaEstagiario : nomeEstagiario}
								allowDeselect={false}
								onValueChange={filtrarEstagiario}
								onOpenChange={(aberto) => {
									if (!aberto) buscaEstagiario = '';
								}}
							>
								<div class="flex items-center gap-1">
									<Combobox.Input
										id="filtro-estagiario"
										placeholder="Todos"
										class="h-9 w-full min-w-0 rounded-md border border-input bg-background px-3 text-sm focus-visible:ring-2 focus-visible:ring-ring"
										oninput={(event) => {
											buscaEstagiario = event.currentTarget.value;
											estagiarioAberto = true;
										}}
									/>
									{#if filters.estagiario}
										<button
											type="button"
											class="shrink-0 rounded-md p-2 hover:bg-muted"
											aria-label="Limpar filtro de estagiário"
											onclick={() => filtrarEstagiario('')}
										>
											<X class="size-4" />
										</button>
									{/if}
								</div>
								<Combobox.Portal>
									<Combobox.Content
										sideOffset={4}
										class="z-50 max-h-72 w-(--bits-combobox-anchor-width) min-w-60 overflow-y-auto rounded-md border bg-popover p-1 text-popover-foreground shadow-md"
									>
										{#each estagiariosFiltrados as u (u.id)}
											<Combobox.Item
												value={String(u.id)}
												label={u.nome}
												class="cursor-pointer rounded-sm px-3 py-2 text-sm data-[highlighted]:bg-accent data-[selected]:font-semibold"
											>
												{u.nome}
											</Combobox.Item>
										{:else}
											<p class="px-3 py-2 text-sm text-muted-foreground">
												Nenhum estagiário encontrado.
											</p>
										{/each}
									</Combobox.Content>
								</Combobox.Portal>
							</Combobox.Root>
						</div>
						<div>
							<span class="mb-1 block text-sm font-medium">Deferimento</span>
							<Select.Root
								bind:value={filters.situacao_deferimento}
								name="situacao_deferimento"
								type="single"
								onValueChange={() => applyFilters()}
							>
								<Select.Trigger
									class="w-[200px] data-[placeholder]:text-foreground"
									aria-label="Deferimento"
								>
									{situacaoFilterOptions.find(
										(option) => option.value === filters.situacao_deferimento
									)?.label}
								</Select.Trigger>
								<Select.Content>
									{#each situacaoFilterOptions as option}
										<Select.Item value={option.value}>{option.label}</Select.Item>
									{/each}
								</Select.Content>
							</Select.Root>
						</div>
					</div>
					<div class="flex flex-wrap items-center gap-4">
						<label class="flex cursor-pointer items-center gap-2">
							<Checkbox
								checked={filters.participante === 'me'}
								onCheckedChange={(checked) => {
									setFilters({ participante: checked ? 'me' : '' });
									applyFilters();
								}}
							/>
							<span class="text-sm">Apenas meus casos</span>
						</label>
						<label class="flex cursor-pointer items-center gap-2">
							<Checkbox
								checked={filters.criado_por === 'me'}
								onCheckedChange={(checked) => {
									setFilters({ criado_por: checked ? 'me' : '' });
									applyFilters();
								}}
							/>
							<span class="text-sm">Cadastrados por mim</span>
						</label>
						<label class="flex cursor-pointer items-center gap-2">
							<Checkbox
								bind:checked={filters.show_inactive}
								onCheckedChange={() => applyFilters()}
							/>
							<span class="text-sm">Incluir inativos</span>
						</label>
					</div>
				</div>
			</div>

			<Button
				variant="ghost"
				class="mb-4"
				onclick={() => {
					setFilters({
						...filtrosDaUrl(new URL('/casos', page.url.href)),
						per_page: filters.per_page,
						grupo: filters.grupo
					});
					applyFilters();
				}}
			>
				Limpar filtros
			</Button>

			{#if podeIndeferir && marcados.length > 0}
				<div
					class="flex flex-wrap items-center gap-2 rounded-md border bg-muted/50 p-2 text-sm"
					role="status"
				>
					<span class="font-medium">
						{marcados.length === 1 ? '1 caso selecionado' : `${marcados.length} casos selecionados`}
					</span>
					<Button variant="outline" size="sm" onclick={() => (marcadosBrutos = [...indeferiveis])}>
						Marcar todos desta página
					</Button>
					<Button variant="ghost" size="sm" onclick={() => (marcadosBrutos = [])}>Limpar</Button>
					<Button
						variant="destructive"
						size="sm"
						class="ml-auto"
						onclick={() => (indeferirAberto = true)}
					>
						Indeferir selecionados
					</Button>
				</div>
			{/if}

			<DataTable
				tamanhosPagina
				onPageSizeChange={(n) => {
					setFilters({ per_page: String(n) });
					applyFilters();
				}}
				data={casosListados}
				onPageChange={(page) => applyFilters({ page })}
				columns={[
					...(podeIndeferir
						? [{ header: '', key: 'selecao', cell: selecaoCell, class: 'w-[40px]' }]
						: []),
					{ header: 'ID', key: 'id', class: 'w-[100px]' },
					...colunaUnidade($unidadeAtiva, data.me.unidades),
					{
						header: 'Área do Direito',
						key: 'area_direito',
						type: 'badge',
						class: 'w-[200px]',
						badgeMap: AREA_BADGE_MAP
					},

					{
						header: 'Estagiário',
						key: 'estagiario.nome',
						class: 'w-[200px]'
					},

					{
						header: 'Assistido',
						key: 'nomes_assistidos',
						type: 'array',
						class: 'w-[220px]'
					},

					{
						header: 'Deferimento',
						key: 'situacao_deferimento',
						class: 'w-[150px]',
						badgeMap: SITUACAO_DEFERIMENTO_BADGE_MAP,
						type: 'badge'
					},
					{ header: 'Data', key: 'data_criacao', type: 'datetime', class: 'w-[150px]' },
					{ header: 'Ativo', key: 'status', type: 'status', class: 'w-[100px]' }
				]}
				actions={{
					class: 'w-[180px] text-right',
					buttons: [
						{
							title: 'Visualizar',
							href: (c) => `/casos/${c.id}`,
							icon: Eye
						},

						{
							title: 'Editar',
							exigeUnidade: true,
							href: (c) => `/casos/${c.id}/editar`,
							icon: Edit
						},

						{
							title: 'Desativar',
							exigeUnidade: true,
							icon: Trash2,
							show: (c) => c.status && isAdmin,
							onClick: async (c) => {
								await handleDelete(c.id);
							},
							confirm: {
								title: 'Desativar caso?',
								description:
									'O caso será inativado. Você poderá reativá-lo depois exibindo os registros inativos.',
								confirmText: 'Desativar'
							},
							class: 'h-8 w-8 p-0 text-destructive hover:text-destructive'
						}
					]
				}}
			/>
		</div>
	</div>
</div>

<IndeferirCasoDialog
	bind:open={indeferirAberto}
	title={marcados.length === 1 ? 'Indeferir 1 caso?' : `Indeferir ${marcados.length} casos?`}
	description="A justificativa abaixo será gravada em todos os casos selecionados e no histórico de cada um."
	onConfirm={indeferirMarcados}
/>
