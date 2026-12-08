<script lang="ts">
	import { page } from '$app/state';
	import { untrack } from 'svelte';
	import { SvelteSet } from 'svelte/reactivity';
	import { ContextMenu } from 'bits-ui';
	import { toast } from 'svelte-sonner';
	import { soConsulta } from '#lib/stores/unidade.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { nomeOriginalArquivo } from '#lib/utils/arquivos.ts';
	import { api, apiFetch, enviarComProgresso, unwrapApiResponse } from '#lib/api-client.ts';
	import type { AnexoEventoDoCaso, ArquivoCaso } from '#lib/types/caso.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import { Input } from '#lib/components/ui/input/index.ts';
	import { Checkbox } from '#lib/components/ui/checkbox/index.ts';
	import * as Card from '#lib/components/ui/card/index.ts';
	import * as Table from '#lib/components/ui/table/index.ts';
	import * as DropdownMenu from '#lib/components/ui/dropdown-menu/index.ts';
	import * as Dialog from '#lib/components/ui/dialog/index.ts';
	import * as AlertDialog from '#lib/components/ui/alert-dialog/index.ts';
	import ArrowDownUp from '@lucide/svelte/icons/arrow-down-up';
	import ChevronLeft from '@lucide/svelte/icons/chevron-left';
	import Download from '@lucide/svelte/icons/download';
	import Eye from '@lucide/svelte/icons/eye';
	import Folder from '@lucide/svelte/icons/folder';
	import LayoutGrid from '@lucide/svelte/icons/layout-grid';
	import List from '@lucide/svelte/icons/list';
	import EllipsisVertical from '@lucide/svelte/icons/ellipsis-vertical';
	import Pencil from '@lucide/svelte/icons/pencil';
	import RefreshCw from '@lucide/svelte/icons/refresh-cw';
	import Search from '@lucide/svelte/icons/search';
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import Upload from '@lucide/svelte/icons/upload';
	import X from '@lucide/svelte/icons/x';
	import PreviewArquivo from './preview-arquivo.svelte';
	import {
		EXTENSOES_ACEITAS,
		chave,
		formatarTamanho,
		motivoRecusa,
		ordenar,
		tipoDoArquivo,
		type Ordem
	} from './arquivos.ts';

	/**
	 * Navegador de arquivos do caso: lista ou grade, busca, ordenação, seleção
	 * com download (zip) e exclusão em lote, envio por arrastar e soltar com
	 * progresso, pré-visualização, renomear e a pasta virtual "Eventos".
	 *
	 * Mesma interface do painel anterior (`arquivos-caso.svelte`): fica montado o
	 * tempo todo para os envios não pararem ao trocar de aba; `visivel` só mostra.
	 */
	let {
		arquivos,
		casoId,
		podeAnexar,
		podeGerirAnexos,
		visivel = true,
		onArquivosChange
	}: {
		arquivos: ArquivoCaso[];
		casoId: number;
		podeAnexar: boolean;
		podeGerirAnexos: boolean;
		visivel?: boolean;
		onArquivosChange?: (lista: ArquivoCaso[]) => void;
	} = $props();

	type Item = {
		id: number;
		nome: string;
		tamanho: number | null;
		indisponivel: boolean;
		detalhe: string;
		rota: string;
		arquivo?: ArquivoCaso;
	};
	type Envio = {
		id: number;
		file: File;
		progresso: number;
		estado: 'fila' | 'enviando' | 'feito' | 'erro' | 'cancelado';
		erro?: string;
		cancelar?: () => void;
	};

	const CHAVE_VISAO = 'gl:arquivos-caso:visao';
	const ROTULOS_ORDEM: Record<Ordem, string> = {
		nome: 'Nome',
		tipo: 'Tipo',
		data: 'Envio',
		tamanho: 'Tamanho'
	};

	let lista = $derived(arquivos);
	let busca = $state('');
	let ordem = $state<Ordem>('nome');
	let crescente = $state(true);
	let visao = $state<'lista' | 'grade'>(lerVisao());
	let pasta = $state<'caso' | 'eventos'>('caso');
	let anexosEventos = $state<AnexoEventoDoCaso[] | null>(null);
	const selecionados = new SvelteSet<number>();
	let fila = $state<Envio[]>([]);
	let arrastando = $state(0);
	let previa = $state<{ nome: string; rota: string } | null>(null);
	let renomeando = $state<{ arquivo: ArquivoCaso; nome: string } | null>(null);
	let salvandoNome = $state(false);
	let excluir = $state<number[] | null>(null);
	let excluindo = $state(false);
	let substituindo = $state<number | null>(null);
	let fileInput: HTMLInputElement;
	let replaceInput: HTMLInputElement;
	let container = $state<HTMLElement | null>(null);

	const meId = $derived((page.data as { me?: { id?: number } }).me?.id ?? null);
	const bloqueado = $derived(Boolean($soConsulta.disabled));
	const podeEnviar = $derived(podeAnexar && !bloqueado);

	function lerVisao(): 'lista' | 'grade' {
		try {
			return localStorage.getItem(CHAVE_VISAO) === 'grade' ? 'grade' : 'lista';
		} catch {
			return 'lista';
		}
	}

	function trocarVisao(nova: 'lista' | 'grade') {
		visao = nova;
		try {
			localStorage.setItem(CHAVE_VISAO, nova);
		} catch {
			// Sem armazenamento (aba privada): a escolha vale só nesta tela.
		}
	}

	function atualizar(nova: ArquivoCaso[]) {
		lista = nova;
		onArquivosChange?.(nova);
		for (const id of selecionados) if (!nova.some((a) => a.id === id)) selecionados.delete(id);
	}

	function dataCurta(valor: string | null): string {
		if (!valor) return '';
		const d = new Date(valor);
		return Number.isNaN(d.getTime()) ? '' : d.toLocaleDateString('pt-BR');
	}

	const itensCaso = $derived<Item[]>(
		lista.map((a) => ({
			id: a.id,
			// A API manda sempre; o fallback cobre resposta de antes dos metadados.
			nome: a.nome ?? nomeOriginalArquivo(a.link_arquivo),
			tamanho: a.tamanho,
			indisponivel: a.indisponivel_origem,
			detalhe: [dataCurta(a.criado_em), a.criado_por?.nome].filter(Boolean).join(' · '),
			rota: `caso/${casoId}/arquivos/${a.id}/download`,
			arquivo: a
		}))
	);
	const itensEventos = $derived<Item[]>(
		(anexosEventos ?? []).map((a) => ({
			id: a.id,
			nome: a.nome,
			tamanho: null,
			indisponivel: a.indisponivel_origem,
			detalhe: [a.evento_tipo, dataCurtaUtc(a.data_evento)].filter(Boolean).join(' · '),
			rota: `caso/${casoId}/eventos/${a.id_evento}/arquivos/${a.id}/download`
		}))
	);
	const visiveis = $derived.by(() => {
		const termo = chave(busca.trim());
		const base = pasta === 'caso' ? itensCaso : itensEventos;
		const filtrados = termo ? base.filter((i) => chave(i.nome).includes(termo)) : base;
		return ordenar(filtrados, ordem, crescente);
	});
	const selecionaveis = $derived(
		pasta === 'caso' ? visiveis.filter((i) => !i.indisponivel || podeGerirAnexos) : []
	);
	const todosMarcados = $derived(
		selecionaveis.length > 0 && selecionaveis.every((i) => selecionados.has(i.id))
	);

	function dataCurtaUtc(valor: string | null): string {
		if (!valor) return '';
		const d = new Date(valor);
		return Number.isNaN(d.getTime()) ? '' : d.toLocaleDateString('pt-BR', { timeZone: 'UTC' });
	}

	$effect(() => {
		// Recarrega ao voltar para a aba: um evento novo pode ter trazido anexo.
		if (visivel) untrack(carregarEventos);
	});

	async function carregarEventos() {
		try {
			const dados = await api.get<{ anexos: AnexoEventoDoCaso[] }>(`caso/${casoId}/anexos-eventos`);
			anexosEventos = dados.anexos ?? [];
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Erro ao carregar os anexos dos eventos'));
		}
	}

	function ordenarPor(nova: Ordem) {
		if (ordem === nova) crescente = !crescente;
		else {
			ordem = nova;
			crescente = nova === 'nome' || nova === 'tipo';
		}
	}

	function marcarTodos(marcar: boolean) {
		for (const i of selecionaveis) {
			if (marcar) selecionados.add(i.id);
			else selecionados.delete(i.id);
		}
	}

	function alternar(id: number) {
		if (selecionados.has(id)) selecionados.delete(id);
		else selecionados.add(id);
	}

	// --- download e pré-visualização -----------------------------------------

	async function salvarBlob(rota: string, nome: string) {
		try {
			const resposta = await apiFetch(rota);
			if (!resposta.ok) await unwrapApiResponse(resposta);
			const url = URL.createObjectURL(await resposta.blob());
			const a = document.createElement('a');
			a.href = url;
			a.download = nome;
			document.body.appendChild(a);
			a.click();
			a.remove();
			setTimeout(() => URL.revokeObjectURL(url), 1000);
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Erro ao baixar arquivo'));
		}
	}

	function baixar(item: Item) {
		return salvarBlob(item.rota, item.nome);
	}

	function abrir(item: Item) {
		if (item.indisponivel) return;
		if (tipoDoArquivo(item.nome).preview) previa = { nome: item.nome, rota: item.rota };
		else baixar(item);
	}

	function baixarSelecionados() {
		const ids = visiveis.filter((i) => selecionados.has(i.id) && !i.indisponivel);
		if (ids.length === 1) return baixar(ids[0]);
		return salvarBlob(
			`caso/${casoId}/arquivos/zip?ids=${[...selecionados].join(',')}`,
			`caso-${casoId}-arquivos.zip`
		);
	}

	// --- envio ---------------------------------------------------------------

	let proximoEnvio = 0;
	let processando = false;

	function enfileirar(files: File[]) {
		if (!podeEnviar || files.length === 0) return;
		for (const file of files) {
			const erro = motivoRecusa(file);
			fila.push({
				id: ++proximoEnvio,
				file,
				progresso: 0,
				estado: erro ? 'erro' : 'fila',
				erro: erro ?? undefined
			});
		}
		processar();
	}

	async function processar() {
		if (processando) return;
		processando = true;
		let enviados = 0;
		try {
			for (let envio = proximo(); envio; envio = proximo()) {
				const atual = envio;
				const controle = new AbortController();
				atual.estado = 'enviando';
				atual.cancelar = () => controle.abort();
				const dados = new FormData();
				dados.append('arquivo', atual.file);
				try {
					const novo = await enviarComProgresso<ArquivoCaso>(
						`caso/${casoId}/arquivos`,
						dados,
						(p) => (atual.progresso = p),
						controle.signal
					);
					atual.estado = 'feito';
					enviados++;
					atualizar([...lista, novo]);
				} catch (err) {
					const cancelado = err instanceof DOMException && err.name === 'AbortError';
					atual.estado = cancelado ? 'cancelado' : 'erro';
					if (!cancelado) atual.erro = mensagemDeErro(err, 'Erro ao enviar arquivo');
				}
			}
		} finally {
			processando = false;
		}
		if (enviados)
			toast.success(enviados === 1 ? 'Arquivo enviado' : `${enviados} arquivos enviados`);
		// Some o que deu certo ou foi cancelado; erros ficam até o usuário fechar.
		fila = fila.filter((e) => e.estado === 'erro');
	}

	function proximo() {
		return fila.find((e) => e.estado === 'fila');
	}

	function cancelarEnvio(envio: Envio) {
		if (envio.estado === 'enviando') envio.cancelar?.();
		else envio.estado = 'cancelado';
	}

	function aoSoltar(e: DragEvent) {
		e.preventDefault();
		arrastando = 0;
		if (pasta !== 'caso') return;
		enfileirar(Array.from(e.dataTransfer?.files ?? []));
	}

	function aceitaArraste(e: DragEvent) {
		return podeEnviar && pasta === 'caso' && Boolean(e.dataTransfer?.types.includes('Files'));
	}

	// --- substituir, renomear, excluir ---------------------------------------

	function substituir(id: number) {
		substituindo = id;
		replaceInput?.click();
	}

	async function aoEscolherSubstituto() {
		const file = replaceInput.files?.[0];
		const id = substituindo;
		replaceInput.value = '';
		if (!file || id === null) return;
		const erro = motivoRecusa(file);
		if (erro) {
			substituindo = null;
			return toast.error(erro);
		}
		const dados = new FormData();
		dados.append('arquivo', file);
		try {
			const atualizado = await api.put<ArquivoCaso>(`caso/${casoId}/arquivos/${id}`, dados);
			atualizar(lista.map((a) => (a.id === id ? atualizado : a)));
			toast.success('Arquivo substituído');
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Erro ao substituir arquivo'));
		} finally {
			substituindo = null;
		}
	}

	function podeRenomear(a: ArquivoCaso) {
		if (bloqueado) return false;
		return podeGerirAnexos || (podeAnexar && a.id_criado_por !== null && a.id_criado_por === meId);
	}

	function iniciarRenomear(a: ArquivoCaso) {
		renomeando = { arquivo: a, nome: a.nome ?? nomeOriginalArquivo(a.link_arquivo) };
	}

	function selecionarBase(el: HTMLInputElement) {
		// Seleciona o nome sem a extensão, como os gerenciadores de arquivos.
		const ponto = el.value.lastIndexOf('.');
		requestAnimationFrame(() => el.setSelectionRange(0, ponto > 0 ? ponto : el.value.length));
	}

	async function salvarNome(e: SubmitEvent) {
		e.preventDefault();
		if (!renomeando) return;
		salvandoNome = true;
		try {
			const atualizado = await api.patch<ArquivoCaso>(
				`caso/${casoId}/arquivos/${renomeando.arquivo.id}`,
				{ nome: renomeando.nome }
			);
			atualizar(lista.map((a) => (a.id === atualizado.id ? atualizado : a)));
			toast.success('Arquivo renomeado');
			renomeando = null;
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Erro ao renomear arquivo'));
		} finally {
			salvandoNome = false;
		}
	}

	async function confirmarExclusao() {
		if (!excluir) return;
		excluindo = true;
		const removidos = new Set<number>();
		for (const id of excluir) {
			try {
				await api.delete(`caso/${casoId}/arquivos/${id}`);
				removidos.add(id);
			} catch {
				// Contado abaixo; segue com os demais.
			}
		}
		const falhas = excluir.length - removidos.size;
		atualizar(lista.filter((a) => !removidos.has(a.id)));
		excluindo = false;
		excluir = null;
		if (removidos.size)
			toast.success(
				removidos.size === 1 ? 'Arquivo excluído' : `${removidos.size} arquivos excluídos`
			);
		if (falhas)
			toast.error(
				`${falhas} ${falhas === 1 ? 'arquivo não foi excluído' : 'arquivos não foram excluídos'}`
			);
	}

	// --- menu e teclado ------------------------------------------------------

	type Acao = { rotulo: string; icone: typeof Eye; fazer: () => void; destrutiva?: boolean };

	function acoes(item: Item): Acao[] {
		const lista: Acao[] = [];
		if (!item.indisponivel) {
			if (tipoDoArquivo(item.nome).preview)
				lista.push({ rotulo: 'Visualizar', icone: Eye, fazer: () => abrir(item) });
			lista.push({ rotulo: 'Baixar', icone: Download, fazer: () => baixar(item) });
		}
		const a = item.arquivo;
		if (a && podeRenomear(a))
			lista.push({ rotulo: 'Renomear', icone: Pencil, fazer: () => iniciarRenomear(a) });
		if (a && podeGerirAnexos && !bloqueado) {
			lista.push({ rotulo: 'Substituir', icone: RefreshCw, fazer: () => substituir(a.id) });
			lista.push({
				rotulo: 'Excluir',
				icone: Trash2,
				fazer: () => (excluir = [a.id]),
				destrutiva: true
			});
		}
		return lista;
	}

	function teclado(e: KeyboardEvent, item: Item) {
		if (e.target !== e.currentTarget) return;
		const itens = Array.from(container?.querySelectorAll<HTMLElement>('[data-item]') ?? []);
		const i = itens.indexOf(e.currentTarget as HTMLElement);
		const passo = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
		if (passo) {
			e.preventDefault();
			itens[Math.min(Math.max(i + passo, 0), itens.length - 1)]?.focus();
		} else if (e.key === 'Enter') {
			e.preventDefault();
			abrir(item);
		} else if (e.key === ' ' && pasta === 'caso') {
			e.preventDefault();
			alternar(item.id);
		} else if (e.key === 'Delete' && item.arquivo && podeGerirAnexos && !bloqueado) {
			e.preventDefault();
			excluir = selecionados.has(item.id) ? [...selecionados] : [item.id];
		}
	}

	const classeItemMenu =
		'relative flex cursor-pointer items-center gap-2 rounded-sm px-2 py-1.5 text-sm outline-hidden select-none data-highlighted:bg-accent data-highlighted:text-accent-foreground data-[variant=destructive]:text-destructive [&_svg]:size-4 [&_svg]:shrink-0';
</script>

{#snippet menuPontos(item: Item)}
	<DropdownMenu.Root>
		<DropdownMenu.Trigger>
			{#snippet child({ props })}
				<Button
					{...props}
					variant="ghost"
					size="icon"
					class="h-8 w-8 shrink-0"
					aria-label={`Ações de ${item.nome}`}
				>
					<EllipsisVertical class="h-4 w-4" />
				</Button>
			{/snippet}
		</DropdownMenu.Trigger>
		<DropdownMenu.Content align="end">
			{#each acoes(item) as acao (acao.rotulo)}
				{@const Icone = acao.icone}
				<DropdownMenu.Item
					onSelect={acao.fazer}
					variant={acao.destrutiva ? 'destructive' : 'default'}
				>
					<Icone />
					{acao.rotulo}
				</DropdownMenu.Item>
			{:else}
				<DropdownMenu.Item disabled>Arquivo indisponível</DropdownMenu.Item>
			{/each}
		</DropdownMenu.Content>
	</DropdownMenu.Root>
{/snippet}

{#snippet menuContexto(item: Item)}
	<ContextMenu.Portal>
		<ContextMenu.Content
			class="z-50 min-w-[10rem] rounded-md border bg-popover p-1 text-popover-foreground shadow-md outline-none"
		>
			{#each acoes(item) as acao (acao.rotulo)}
				{@const Icone = acao.icone}
				<ContextMenu.Item
					class={classeItemMenu}
					data-variant={acao.destrutiva ? 'destructive' : 'default'}
					onSelect={acao.fazer}
				>
					<Icone />
					{acao.rotulo}
				</ContextMenu.Item>
			{:else}
				<ContextMenu.Item class={classeItemMenu} disabled>Arquivo indisponível</ContextMenu.Item>
			{/each}
		</ContextMenu.Content>
	</ContextMenu.Portal>
{/snippet}

{#snippet nomeDoItem(item: Item, grade: boolean)}
	{@const tipo = tipoDoArquivo(item.nome)}
	{@const Icone = item.indisponivel ? TriangleAlert : tipo.icone}
	<button
		type="button"
		class={grade
			? 'flex w-full flex-col items-center gap-2 text-center'
			: 'flex min-w-0 items-center gap-2 text-left'}
		disabled={item.indisponivel}
		onclick={() => abrir(item)}
		tabindex="-1"
	>
		<Icone
			class={grade
				? 'h-10 w-10 shrink-0 text-muted-foreground'
				: 'h-5 w-5 shrink-0 text-muted-foreground'}
			aria-hidden="true"
		/>
		<span class="min-w-0">
			<span
				class={grade
					? 'line-clamp-2 text-sm wrap-anywhere'
					: 'text-sm wrap-anywhere hover:underline'}
			>
				{item.nome}
			</span>
			{#if item.indisponivel}
				<span class="block text-xs text-muted-foreground">Indisponível no acervo original</span>
			{:else if grade}
				<span class="block text-xs text-muted-foreground">
					{[tipo.rotulo, formatarTamanho(item.tamanho)].filter(Boolean).join(' · ')}
				</span>
			{/if}
		</span>
	</button>
{/snippet}

{#if visivel}
	<Card.Root
		class="relative"
		data-testid="navegador-arquivos"
		ondragenter={(e) => {
			if (aceitaArraste(e)) arrastando++;
		}}
		ondragleave={() => (arrastando = Math.max(0, arrastando - 1))}
		ondragover={(e) => {
			if (aceitaArraste(e)) e.preventDefault();
		}}
		ondrop={aoSoltar}
	>
		{#if arrastando > 0}
			<div
				class="pointer-events-none absolute inset-0 z-10 flex items-center justify-center rounded-xl border-2 border-dashed border-primary bg-primary/5 text-sm font-medium"
			>
				Solte os arquivos para enviar
			</div>
		{/if}
		<Card.Header class="gap-3">
			<Card.Title class="flex flex-wrap items-center gap-2">
				{#if pasta === 'eventos'}
					<Button variant="ghost" size="sm" class="-ml-2" onclick={() => (pasta = 'caso')}>
						<ChevronLeft class="h-4 w-4" /> Arquivos
					</Button>
					<span aria-hidden="true">/</span>
					<span>Eventos ({itensEventos.length})</span>
				{:else}
					<span>Arquivos ({lista.length})</span>
				{/if}
			</Card.Title>
			<div class="flex flex-wrap items-center gap-2">
				<div class="relative min-w-0 flex-1 basis-48">
					<Search
						class="pointer-events-none absolute top-1/2 left-2.5 h-4 w-4 -translate-y-1/2 text-muted-foreground"
					/>
					<Input
						type="search"
						placeholder="Buscar arquivo…"
						aria-label="Buscar arquivo"
						class="pl-8"
						bind:value={busca}
					/>
				</div>
				<DropdownMenu.Root>
					<DropdownMenu.Trigger>
						{#snippet child({ props })}
							<Button {...props} variant="outline" size="sm">
								<ArrowDownUp class="mr-1 h-4 w-4" />
								{ROTULOS_ORDEM[ordem]}
								<span class="sr-only">{crescente ? 'crescente' : 'decrescente'}</span>
							</Button>
						{/snippet}
					</DropdownMenu.Trigger>
					<DropdownMenu.Content align="end">
						<DropdownMenu.Label>Ordenar por</DropdownMenu.Label>
						{#each Object.entries(ROTULOS_ORDEM) as [valor, rotulo] (valor)}
							<DropdownMenu.Item onSelect={() => ordenarPor(valor as Ordem)}>
								{rotulo}
								{#if ordem === valor}<span class="ml-auto text-xs">
										{crescente ? '▲' : '▼'}
									</span>{/if}
							</DropdownMenu.Item>
						{/each}
					</DropdownMenu.Content>
				</DropdownMenu.Root>
				<div class="flex rounded-md border" role="group" aria-label="Visualização">
					<Button
						variant={visao === 'lista' ? 'secondary' : 'ghost'}
						size="icon"
						class="h-8 w-8"
						aria-label="Lista"
						aria-pressed={visao === 'lista'}
						onclick={() => trocarVisao('lista')}
					>
						<List class="h-4 w-4" />
					</Button>
					<Button
						variant={visao === 'grade' ? 'secondary' : 'ghost'}
						size="icon"
						class="h-8 w-8"
						aria-label="Grade"
						aria-pressed={visao === 'grade'}
						onclick={() => trocarVisao('grade')}
					>
						<LayoutGrid class="h-4 w-4" />
					</Button>
				</div>
				{#if podeAnexar && pasta === 'caso'}
					<Button size="sm" onclick={() => fileInput?.click()} {...$soConsulta}>
						<Upload class="mr-2 h-4 w-4" /> Enviar
					</Button>
				{/if}
			</div>
		</Card.Header>

		<Card.Content class="space-y-3">
			{#if fila.length}
				<ul class="space-y-2 rounded-md border p-3" aria-label="Envios">
					{#each fila as envio (envio.id)}
						<li class="flex items-center gap-3 text-sm">
							<span class="min-w-0 flex-1 truncate" title={envio.file.name}>{envio.file.name}</span>
							{#if envio.estado === 'erro'}
								<span class="text-destructive">{envio.erro}</span>
							{:else if envio.estado === 'enviando'}
								<progress
									class="h-2 w-24 sm:w-40"
									max="1"
									value={envio.progresso}
									aria-label={`Enviando ${envio.file.name}`}
								></progress>
								<span class="w-10 text-right tabular-nums">
									{Math.round(envio.progresso * 100)}%
								</span>
							{:else}
								<span class="text-muted-foreground">Na fila</span>
							{/if}
							<Button
								variant="ghost"
								size="icon"
								class="h-7 w-7"
								aria-label={envio.estado === 'erro'
									? 'Dispensar'
									: `Cancelar envio de ${envio.file.name}`}
								onclick={() =>
									envio.estado === 'erro'
										? (fila = fila.filter((e) => e !== envio))
										: cancelarEnvio(envio)}
							>
								<X class="h-4 w-4" />
							</Button>
						</li>
					{/each}
				</ul>
			{/if}

			{#if pasta === 'caso' && itensEventos.length > 0 && !busca}
				<button
					type="button"
					class="flex w-full items-center gap-3 rounded-lg border border-dashed p-3 text-left text-sm hover:bg-muted/50"
					onclick={() => {
						pasta = 'eventos';
						selecionados.clear();
					}}
				>
					<Folder class="h-5 w-5 text-muted-foreground" />
					<span class="flex-1">Eventos</span>
					<span class="text-muted-foreground">
						{itensEventos.length} anexo(s) · somente leitura
					</span>
				</button>
			{/if}

			{#if visiveis.length === 0}
				<div class="py-8 text-center text-sm text-muted-foreground">
					{#if busca}
						Nenhum arquivo encontrado para “{busca}”.
					{:else if pasta === 'eventos'}
						Nenhum anexo nos eventos deste caso.
					{:else}
						<p>Nenhum arquivo anexado a este caso.</p>
						{#if podeEnviar}<p>Arraste arquivos para cá ou use “Enviar”.</p>{/if}
					{/if}
				</div>
			{:else if visao === 'lista'}
				<div bind:this={container}>
					<Table.Root>
						<Table.Header>
							<Table.Row>
								{#if pasta === 'caso'}
									<Table.Head class="w-8">
										<Checkbox
											aria-label="Selecionar todos"
											checked={todosMarcados}
											indeterminate={!todosMarcados && selecionados.size > 0}
											onCheckedChange={(v) => marcarTodos(v === true)}
										/>
									</Table.Head>
								{/if}
								{#each [['nome', 'Nome', ''], ['tipo', 'Tipo', 'hidden sm:table-cell'], ['data', pasta === 'caso' ? 'Enviado' : 'Evento', 'hidden md:table-cell'], ['tamanho', 'Tamanho', 'hidden sm:table-cell']] as [valor, rotulo, classe] (valor)}
									<Table.Head
										class={classe}
										aria-sort={ordem === valor
											? crescente
												? 'ascending'
												: 'descending'
											: undefined}
									>
										<button
											type="button"
											class="inline-flex items-center gap-1"
											onclick={() => ordenarPor(valor as Ordem)}
										>
											{rotulo}
											{#if ordem === valor}<span aria-hidden="true">
													{crescente ? '▲' : '▼'}
												</span>{/if}
										</button>
									</Table.Head>
								{/each}
								<Table.Head class="w-10"><span class="sr-only">Ações</span></Table.Head>
							</Table.Row>
						</Table.Header>
						<Table.Body>
							{#each visiveis as item (item.id)}
								<ContextMenu.Root>
									<ContextMenu.Trigger>
										{#snippet child({ props })}
											<Table.Row
												{...props}
												data-item
												tabindex={0}
												aria-selected={pasta === 'caso' ? selecionados.has(item.id) : undefined}
												class="focus-visible:bg-muted/60 focus-visible:outline-none"
												onkeydown={(e: KeyboardEvent) => teclado(e, item)}
											>
												{#if pasta === 'caso'}
													<Table.Cell>
														<Checkbox
															aria-label={`Selecionar ${item.nome}`}
															checked={selecionados.has(item.id)}
															onCheckedChange={() => alternar(item.id)}
														/>
													</Table.Cell>
												{/if}
												<Table.Cell class="w-full max-w-0 whitespace-normal">
													{@render nomeDoItem(item, false)}
												</Table.Cell>
												<Table.Cell class="hidden text-muted-foreground sm:table-cell">
													{tipoDoArquivo(item.nome).rotulo}
												</Table.Cell>
												<Table.Cell class="hidden text-muted-foreground md:table-cell">
													{item.detalhe}
												</Table.Cell>
												<Table.Cell
													class="hidden text-right text-muted-foreground tabular-nums sm:table-cell"
												>
													{formatarTamanho(item.tamanho)}
												</Table.Cell>
												<Table.Cell>{@render menuPontos(item)}</Table.Cell>
											</Table.Row>
										{/snippet}
									</ContextMenu.Trigger>
									{@render menuContexto(item)}
								</ContextMenu.Root>
							{/each}
						</Table.Body>
					</Table.Root>
				</div>
			{:else}
				{#if pasta === 'caso' && selecionaveis.length}
					<label class="flex w-fit items-center gap-2 text-sm">
						<Checkbox
							checked={todosMarcados}
							indeterminate={!todosMarcados && selecionados.size > 0}
							onCheckedChange={(v) => marcarTodos(v === true)}
						/>
						Selecionar todos
					</label>
				{/if}
				<ul
					bind:this={container}
					class="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5"
				>
					{#each visiveis as item (item.id)}
						<li>
							<ContextMenu.Root>
								<ContextMenu.Trigger>
									{#snippet child({ props })}
										<!-- Cartão focável de propósito: setas, Enter, Espaço e Delete (função teclado). -->
										<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
										<div
											{...props}
											data-item
											tabindex="0"
											role="group"
											aria-label={item.nome}
											class={[
												'relative h-full rounded-lg border p-3 pt-9 transition-colors outline-none hover:bg-muted/40 focus-visible:ring-2 focus-visible:ring-ring',
												selecionados.has(item.id) && 'border-primary bg-primary/5'
											]}
											onkeydown={(e) => teclado(e, item)}
										>
											{#if pasta === 'caso'}
												<Checkbox
													class="absolute top-3 left-3"
													aria-label={`Selecionar ${item.nome}`}
													checked={selecionados.has(item.id)}
													onCheckedChange={() => alternar(item.id)}
												/>
											{/if}
											<div class="absolute top-1 right-1">{@render menuPontos(item)}</div>
											{@render nomeDoItem(item, true)}
										</div>
									{/snippet}
								</ContextMenu.Trigger>
								{@render menuContexto(item)}
							</ContextMenu.Root>
						</li>
					{/each}
				</ul>
			{/if}

			<p class="sr-only" aria-live="polite">
				{selecionados.size ? `${selecionados.size} selecionado(s)` : ''}
			</p>

			{#if selecionados.size > 0 && pasta === 'caso'}
				<div
					class="sticky bottom-2 z-30 flex flex-wrap items-center gap-2 rounded-lg border bg-background p-2 shadow-md"
					data-testid="barra-selecao"
				>
					<span class="px-1 text-sm font-medium">{selecionados.size} selecionado(s)</span>
					<Button size="sm" variant="outline" onclick={baixarSelecionados}>
						<Download class="mr-1 h-4 w-4" />
						{selecionados.size > 1 ? 'Baixar (.zip)' : 'Baixar'}
					</Button>
					{#if podeGerirAnexos}
						<Button
							size="sm"
							variant="outline"
							class="text-destructive"
							onclick={() => (excluir = [...selecionados])}
							{...$soConsulta}
						>
							<Trash2 class="mr-1 h-4 w-4" /> Excluir
						</Button>
					{/if}
					<Button size="sm" variant="ghost" class="ml-auto" onclick={() => selecionados.clear()}>
						<X class="mr-1 h-4 w-4" /> Limpar
					</Button>
				</div>
			{/if}
		</Card.Content>
	</Card.Root>
{/if}

<PreviewArquivo
	bind:alvo={previa}
	onBaixar={() => previa && salvarBlob(previa.rota, previa.nome)}
/>

<Dialog.Root
	open={renomeando !== null}
	onOpenChange={(aberto) => {
		if (!aberto) renomeando = null;
	}}
>
	<Dialog.Content class="max-w-md">
		<form onsubmit={salvarNome} class="space-y-4">
			<Dialog.Header>
				<Dialog.Title>Renomear arquivo</Dialog.Title>
				<Dialog.Description>A extensão do arquivo é mantida.</Dialog.Description>
			</Dialog.Header>
			{#if renomeando}
				<Input
					aria-label="Novo nome"
					maxlength={255}
					required
					bind:value={renomeando.nome}
					{@attach selecionarBase}
				/>
			{/if}
			<Dialog.Footer>
				<Button type="button" variant="outline" onclick={() => (renomeando = null)}>
					Cancelar
				</Button>
				<Button type="submit" disabled={salvandoNome || !renomeando?.nome.trim()}>
					{salvandoNome ? 'Salvando…' : 'Salvar'}
				</Button>
			</Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>

<AlertDialog.Root
	open={excluir !== null}
	onOpenChange={(aberto) => {
		if (!aberto && !excluindo) excluir = null;
	}}
>
	<AlertDialog.Content>
		<AlertDialog.Header>
			<AlertDialog.Title>
				{excluir?.length === 1 ? 'Excluir arquivo?' : `Excluir ${excluir?.length} arquivos?`}
			</AlertDialog.Title>
			<AlertDialog.Description>
				{#if excluir?.length === 1}
					“{itensCaso.find((i) => i.id === excluir?.[0])?.nome}” será apagado do caso. Não há como
					desfazer.
				{:else}
					Os arquivos selecionados serão apagados do caso. Não há como desfazer.
				{/if}
			</AlertDialog.Description>
		</AlertDialog.Header>
		<AlertDialog.Footer>
			<AlertDialog.Cancel disabled={excluindo}>Cancelar</AlertDialog.Cancel>
			<Button variant="destructive" disabled={excluindo} onclick={confirmarExclusao}>
				{excluindo ? 'Excluindo…' : 'Excluir'}
			</Button>
		</AlertDialog.Footer>
	</AlertDialog.Content>
</AlertDialog.Root>

<input
	type="file"
	multiple
	accept={EXTENSOES_ACEITAS.join(',')}
	bind:this={fileInput}
	onchange={() => {
		enfileirar(Array.from(fileInput.files ?? []));
		fileInput.value = '';
	}}
	class="hidden"
	data-testid="input-envio"
/>
<input
	type="file"
	accept={EXTENSOES_ACEITAS.join(',')}
	bind:this={replaceInput}
	onchange={aoEscolherSubstituto}
	class="hidden"
	data-testid="input-substituir"
/>
