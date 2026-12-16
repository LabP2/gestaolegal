<script lang="ts">
	import DicaAcao, { DICA_IMPORTAR } from '#lib/components/djen/dica-acao.svelte';
	import { beforeNavigate, refreshAll } from '$app/navigation';
	import { page } from '$app/state';
	import { api } from '#lib/api-client.ts';
	import HistoricoCriados from '#lib/components/djen/historico-criados.svelte';
	import { tick } from 'svelte';
	import { Button } from '#lib/components/ui/button/index.ts';
	import * as Dialog from '#lib/components/ui/dialog/index.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { formatarCnj } from '#lib/utils/cnj.ts';
	import type { AcervoItem, AcervoPagina, ImportacaoBuscaParte } from '#lib/types/djen.ts';
	import { toast } from 'svelte-sonner';
	import { SvelteSet } from 'svelte/reactivity';
	import SeletorParte, {
		chaveEscolha,
		corpoParte,
		faltaLado,
		sugestoesParte,
		type EscolhaParte
	} from './seletor-parte.svelte';

	let {
		itens,
		selecionados,
		obterSelecionadas,
		quantidadeSelecionada,
		total,
		contextoIds,
		ocupado = $bindable(false)
	}: {
		itens: AcervoItem[];
		selecionados: number[];
		obterSelecionadas: () => Promise<AcervoItem[]>;
		quantidadeSelecionada: number;
		total: number;
		contextoIds: number[];
		ocupado?: boolean;
	} = $props();
	/** `escolha` undefined: falta decidir; publicação de processo existente dispensa parte. */
	type Linha = { item: AcervoItem; escolha: EscolhaParte | null | undefined };
	let aberto = $state(false);
	let todas = $state(false);
	let amostra = $state<AcervoItem[]>([]);
	let carregarSelecao = false;
	let tamanhoSelecao = $state(0);
	let linhas = $state<Linha[]>([]);
	/** Partes escolhidas à mão numa linha, oferecidas às demais. */
	let outras = $state<EscolhaParte[]>([]);
	const feitas = new SvelteSet<number>();
	let ignoradas = $state(0);
	let processadas = $state(0);
	let quantidade = $state(0);
	let progresso = $state('');
	let erro = $state('');
	let contextos: number[] = [];
	let origem = '';
	let preparando = $state(false);
	let importando = $state(false);
	let historico = $state<HistoricoCriados>();
	let passo = $state('');
	let anuncio = $state('');
	let fechar = $state<HTMLElement | null>(null);
	const prontas = $derived(
		linhas.filter(
			(l) =>
				!feitas.has(l.item.id_djen) &&
				(existente(l.item) || (l.escolha !== undefined && !faltaLado(l.escolha)))
		)
	);
	const pendentes = $derived(prontas.length);
	const aguardando = $derived(
		linhas.filter(
			(l) =>
				!feitas.has(l.item.id_djen) &&
				!existente(l.item) &&
				(l.escolha === undefined || faltaLado(l.escolha))
		).length
	);

	// Pelo número, não pela captura: o processo pode ter sido cadastrado depois.
	const existente = (item: AcervoItem) => !!(item.id_processo || item.processo_cadastrado);

	function destinatarios(item: AcervoItem): string[] {
		return (item.partes_com_polo?.map((p) => p.nome) ?? item.partes ?? []).filter(
			(n): n is string => !!n
		);
	}

	// Um processo novo recebe uma parte só: a escolha vale para todas as publicações dele.
	function escolher(numero: string, e: EscolhaParte | null) {
		if (e?.nova) {
			// Mesma parte nova em várias linhas: acumula as variações e atualiza todas.
			const chave = chaveEscolha(e);
			const anterior = outras.find((o) => chaveEscolha(o) === chave);
			const variacoes = new Set([...(anterior?.variacoes ?? []), ...(e.variacoes ?? [])]);
			e = { ...e, variacoes: [...variacoes] };
			for (const l of linhas) if (chaveEscolha(l.escolha) === chave) l.escolha = e;
			outras = outras.map((o) => (chaveEscolha(o) === chave ? (e as EscolhaParte) : o));
		}
		for (const l of linhas)
			if (l.item.numero_processo === numero && !existente(l.item)) l.escolha = e;
		if (e && !outras.some((o) => chaveEscolha(o) === chaveEscolha(e))) outras = [...outras, e];
	}
	beforeNavigate(({ cancel }) => {
		if (preparando || importando) {
			cancel();
			toast.info('Aguarde a conclusão do lote antes de sair.');
		}
	});

	function abrir() {
		todas = quantidadeSelecionada === 0;
		carregarSelecao = !todas;
		tamanhoSelecao = quantidadeSelecionada;
		outras = [];
		amostra = itens.filter((item) => selecionados.includes(item.id_djen));
		preparar();
	}

	async function preparar() {
		aberto = true;
		ocupado = preparando = true;
		linhas = [];
		feitas.clear();
		erro = '';
		processadas = quantidade = ignoradas = 0;
		progresso = 'Preparando lote…';
		contextos = [...contextoIds];
		origem = page.url.href;
		try {
			if (!todas && carregarSelecao) {
				amostra = await obterSelecionadas();
				carregarSelecao = false;
				tamanhoSelecao = amostra.length;
			}
			let lista = amostra;
			if (todas) {
				lista = [];
				const params = new URLSearchParams(page.url.search);
				params.set('per_page', '100');
				for (let pagina = 1; ; pagina++) {
					params.set('page', String(pagina));
					const dados = await api.get<AcervoPagina>(`djen/acervo?${params}`);
					lista.push(...dados.items);
					progresso = `Conferindo ${lista.length} de ${dados.total} publicações…`;
					if (pagina * dados.per_page >= dados.total || !dados.items.length) break;
				}
			}
			lista = [...new Map(lista.map((item) => [item.id_djen, item])).values()];
			// Sugestão só quando todas as publicações do processo apontam a mesma parte.
			const porProcesso = new Map<string, AcervoItem[]>();
			for (const item of lista)
				porProcesso.set(item.numero_processo, [
					...(porProcesso.get(item.numero_processo) ?? []),
					item
				]);
			const abertas = lista.filter((item) => item.situacao !== 'vinculada');
			ignoradas = lista.length - abertas.length;
			linhas = abertas.map((item) => ({
				item,
				escolha: sugestoesParte(porProcesso.get(item.numero_processo) ?? [item]).escolha
			}));
			quantidade = linhas.length;
		} catch (e) {
			erro = mensagemDeErro(
				e,
				'Não foi possível preparar a importação. Nenhuma publicação foi importada.'
			);
		} finally {
			ocupado = preparando = false;
		}
	}

	async function confirmar() {
		if (page.url.href !== origem) {
			erro = 'Os filtros mudaram. Feche e prepare o lote novamente.';
			return;
		}
		ocupado = importando = true;
		erro = '';
		const criados: number[] = [];
		try {
			// Agrupa por parte; publicação de processo existente vai sem parte.
			const grupos = new Map<
				string,
				{ escolha: EscolhaParte | null; existente: boolean; ids: number[] }
			>();
			for (const l of prontas) {
				const chave = existente(l.item)
					? 'existente'
					: `${chaveEscolha(l.escolha)}:${l.escolha?.lado ?? ''}`;
				const grupo = grupos.get(chave) ?? {
					escolha: l.escolha ?? null,
					existente: existente(l.item),
					ids: []
				};
				grupo.ids.push(l.item.id_djen);
				grupos.set(chave, grupo);
			}
			const total = prontas.length;
			let concluidas = 0;
			for (const grupo of grupos.values()) {
				const nome = grupo.existente
					? 'processos existentes'
					: (grupo.escolha?.nome ?? 'sem parte');
				for (let inicio = 0; inicio < grupo.ids.length; inicio += 100) {
					const ids = grupo.ids.slice(inicio, inicio + 100);
					progresso = `Importando (${nome}): ${concluidas} de ${total} concluídas…`;
					const resposta = await api.post<ImportacaoBuscaParte>('djen/busca-parte/importar', {
						ids,
						...(grupo.existente ? {} : corpoParte(grupo.escolha)),
						contexto_ids: contextos
					});
					// A parte nova nasce no primeiro envio; os seguintes usam o id dela.
					if (grupo.escolha?.nova && resposta.id_parte) {
						const gravada = {
							id_parte: resposta.id_parte,
							id_atendido: null,
							nome: grupo.escolha.nome
						};
						const antiga = chaveEscolha(grupo.escolha);
						for (const l of linhas) if (chaveEscolha(l.escolha) === antiga) l.escolha = gravada;
						outras = outras.map((o) => (chaveEscolha(o) === antiga ? gravada : o));
						grupo.escolha = gravada;
					}
					criados.push(...resposta.processos_criados);
					for (const id of ids) feitas.add(id);
					concluidas += ids.length;
					processadas += ids.length;
				}
			}
			toast.success(`${processadas} publicações importadas.`);
		} catch (e) {
			erro = mensagemDeErro(e, 'A importação foi interrompida.');
		} finally {
			try {
				await refreshAll();
			} catch {
				toast.error('Não foi possível atualizar a lista. Os lotes concluídos estão salvos.');
			} finally {
				ocupado = importando = false;
			}
		}
		// O confirmar fica desabilitado e perderia o foco; "Fechar" volta a valer.
		await tick();
		if (aberto) fechar?.focus();
		// Gravação concluída: a tela e o diálogo ficam livres durante o histórico.
		await historico?.buscar(criados);
	}
</script>

<HistoricoCriados bind:this={historico} bind:passo bind:anuncio painel={!aberto} />

<svelte:window
	onbeforeunload={(evento) => {
		if (preparando || importando) {
			evento.preventDefault();
			evento.returnValue = '';
		}
	}}
/>

<DicaAcao texto={DICA_IMPORTAR}>
	{#snippet children(props)}<Button {...props} disabled={ocupado || !total} onclick={abrir}>
			Importar
		</Button>{/snippet}
</DicaAcao>
<Dialog.Root
	open={aberto}
	onOpenChange={(valor) => {
		if (!preparando && !importando) aberto = valor;
	}}
>
	<Dialog.Content
		class="max-h-[calc(100dvh-2rem)] overflow-y-auto break-words sm:max-w-3xl"
		showCloseButton={!preparando && !importando}
		onInteractOutside={(e) => {
			if (preparando || importando) e.preventDefault();
		}}
		onEscapeKeydown={(e) => {
			if (preparando || importando) e.preventDefault();
		}}
	>
		<Dialog.Header>
			<Dialog.Title>Importar publicações</Dialog.Title>
			<Dialog.Description>
				Confira a parte de cada publicação antes de confirmar. Publicação sem parte escolhida fica
				fora até você decidir.
			</Dialog.Description>
		</Dialog.Header>
		<fieldset
			disabled={preparando || importando || processadas > 0}
			class="space-y-2 rounded-md border p-3 text-sm"
		>
			<legend class="px-1 font-medium">Publicações para importar</legend>
			<label class="flex items-center gap-2">
				<input
					type="radio"
					name="alcance-importacao"
					checked={!todas}
					disabled={!tamanhoSelecao}
					onchange={() => {
						todas = false;
						preparar();
					}}
				/>Selecionadas ({tamanhoSelecao})
			</label>
			<label class="flex items-center gap-2">
				<input
					type="radio"
					name="alcance-importacao"
					checked={todas}
					onchange={() => {
						todas = true;
						preparar();
					}}
				/>Todas do filtro ({total})
			</label>
		</fieldset>
		<!-- Sempre no DOM, para o leitor de tela anunciar cada etapa. -->
		<p role="status" aria-live="polite">
			{preparando || importando ? progresso || 'Preparando lote…' : anuncio}
		</p>
		{#if !preparando}
			<p class="text-sm">
				{quantidade} publicações para importar{aguardando
					? `; ${aguardando} aguardam a escolha da parte`
					: ''}. {ignoradas} já importadas ficam fora.
			</p>
			<ul class="max-h-[50vh] divide-y overflow-y-auto rounded-md border text-sm">
				{#each linhas as linha (linha.item.id_djen)}
					<li class="space-y-2 p-2">
						<div class="flex flex-wrap items-baseline gap-x-3">
							<span class="font-mono">{formatarCnj(linha.item.numero_processo)}</span>
							<span
								class="line-clamp-2 min-w-0 flex-1 basis-48 text-xs text-muted-foreground"
								title={destinatarios(linha.item).join(' · ')}
							>
								{destinatarios(linha.item).join(' · ') || 'Destinatários não informados'}
							</span>
						</div>
						{#if feitas.has(linha.item.id_djen)}
							<p class="text-xs text-muted-foreground">Importada.</p>
						{:else if existente(linha.item)}
							<p class="text-xs text-muted-foreground">
								Processo já cadastrado: entra sem escolher parte.
							</p>
						{:else}
							<SeletorParte
								valor={linha.escolha}
								escolher={(e) => escolher(linha.item.numero_processo, e)}
								rotulo={`Parte da publicação ${linha.item.id_djen}`}
								sugeridos={sugestoesParte([linha.item]).opcoes}
								destinatarios={destinatarios(linha.item)}
								{outras}
								disabled={importando}
							/>
						{/if}
					</li>
				{/each}
			</ul>
			{#if processadas}<p role="status">
					{processadas} de {processadas + pendentes} importadas. Os lotes concluídos estão salvos.
				</p>{/if}
		{/if}
		{#if erro}<p role="alert" class="text-destructive">{erro}</p>{/if}
		<Dialog.Footer>
			<Button
				variant="outline"
				bind:ref={fechar}
				disabled={preparando || importando}
				onclick={() => (aberto = false)}
			>
				Fechar
			</Button>
			<DicaAcao texto={DICA_IMPORTAR}>
				{#snippet children(props)}
					<Button {...props} disabled={preparando || importando || !pendentes} onclick={confirmar}>
						{processadas ? 'Continuar importação' : `Confirmar importação (${pendentes})`}
					</Button>{/snippet}
			</DicaAcao>
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>
