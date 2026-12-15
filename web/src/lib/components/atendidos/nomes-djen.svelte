<script lang="ts">
	import {
		definirUnidadeAtiva,
		soConsulta,
		unidadeAtiva,
		type SelecaoUnidade
	} from '#lib/stores/unidade.ts';
	import * as Card from '#lib/components/ui/card/index.ts';
	import * as Dialog from '#lib/components/ui/dialog/index.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import { Input } from '#lib/components/ui/input/index.ts';
	import { Switch } from '#lib/components/ui/switch/index.ts';
	import FiltrosBusca from '#lib/components/djen/filtros-busca.svelte';
	import { api } from '#lib/api-client.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { formatDateOnly } from '#lib/utils/date.ts';
	import { page } from '$app/state';
	import { toast } from 'svelte-sonner';
	import { untrack } from 'svelte';
	import type { AtendidoNome } from '#lib/types/index.ts';
	import X from '@lucide/svelte/icons/x';
	import Pencil from '@lucide/svelte/icons/pencil';
	import History from '@lucide/svelte/icons/history';
	import {
		buscarPorJanelas,
		erroPeriodoBusca,
		janelasBusca,
		linkAcervoBusca,
		periodoPadraoBusca,
		resumoBuscaDjen,
		type ResumoBusca
	} from '#lib/utils/djen-busca.ts';

	/**
	 * Variações do nome da parte (siglas, grafias antigas). Três coisas
	 * separadas: a variação (reconhece e sugere a parte), a chave "Monitorar no
	 * DJEN" (captura daqui em diante, na unidade ativa) e a busca de publicações
	 * anteriores (roda uma vez, não fica cadastrada). O cadastro de nomes é
	 * único: `base` é `atendido/<id>` na ficha ou `partes/<id>` na parte.
	 */
	let { base, podeEditar }: { base: string; podeEditar: boolean } = $props();

	let nomes = $state<AtendidoNome[]>([]);
	const me = $derived(page.data.me);
	// A API só manda `monitor` para quem gere o DJEN, com o DJEN ligado e uma unidade ativa.
	const comDjen = $derived(nomes.some((n) => n.monitor !== undefined));
	let carregado = $state(false);
	let novo = $state('');
	let enviando = $state(false);

	const espacos = (v: string) => v.trim().replace(/\s+/g, ' ');

	// `monitor` de cada nome é o da unidade em que a lista foi pedida: lista e
	// unidade andam juntas, e resposta pedida em outra unidade é descartada.
	let carregadoPara: SelecaoUnidade | null = null;
	function publicar(lista: AtendidoNome[], unidade: SelecaoUnidade | null) {
		if (unidade !== $unidadeAtiva) return false;
		nomes = lista;
		carregadoPara = unidade;
		return true;
	}
	async function carregar() {
		const unidade = $unidadeAtiva;
		try {
			publicar(await api.get<AtendidoNome[]>(`${base}/nomes`), unidade);
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível carregar as variações do nome.'));
		} finally {
			carregado = true;
		}
	}
	// Trocar a unidade (inclusive no diálogo) recarrega: os monitores são da unidade.
	$effect(() => {
		void $unidadeAtiva;
		untrack(carregar);
	});

	async function adicionar(event: SubmitEvent) {
		event.preventDefault();
		// Sem espaço nas pontas nem repetido: o servidor faz o mesmo.
		const nome = espacos(novo);
		if (!nome) return;
		enviando = true;
		const unidade = $unidadeAtiva;
		try {
			const lista = await api.post<AtendidoNome[]>(`${base}/nomes`, { nome });
			// Gravou; se a unidade mudou no meio, a lista vem da unidade atual.
			if (!publicar(lista, unidade)) await carregar();
			novo = '';
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível adicionar o nome.'));
		} finally {
			enviando = false;
		}
	}

	let editando = $state<number | null>(null);
	let texto = $state('');

	async function salvar(event: SubmitEvent, nome: AtendidoNome) {
		event.preventDefault();
		const valor = espacos(texto);
		if (!valor) return;
		enviando = true;
		const unidade = $unidadeAtiva;
		try {
			const lista = await api.put<AtendidoNome[]>(`${base}/nomes/${nome.id}`, { nome: valor });
			if (!publicar(lista, unidade)) await carregar();
			editando = null;
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível alterar o nome.'));
		} finally {
			enviando = false;
		}
	}

	async function remover(nome: AtendidoNome) {
		try {
			await api.delete(`${base}/nomes/${nome.id}`);
			nomes = nomes.filter((n) => n.id !== nome.id);
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível remover o nome.'));
		}
	}

	// --- monitorar no DJEN ---------------------------------------------------

	let monitorando = $state<AtendidoNome | null>(null);
	let tribunais = $state<string[]>([]);
	let tentou = $state(false);
	const erroTribunais = $derived(tentou && !tribunais.length);
	let ocupado = $state(false);

	function abrirMonitor(nome: AtendidoNome) {
		tribunais = [...(nome.monitor?.tribunais ?? [])];
		tentou = false;
		monitorando = nome;
	}

	async function ligarMonitor() {
		if (!monitorando) return;
		if (!tribunais.length) {
			tentou = true;
			return;
		}
		ocupado = true;
		try {
			// O monitor certo é o da unidade ativa agora, não o da lista aberta antes da troca.
			const alvo = monitorando;
			if (carregadoPara !== $unidadeAtiva) await carregar();
			if (carregadoPara !== $unidadeAtiva) return; // a recarga falhou e já avisou
			const monitor = nomes.find((n) => n.id === alvo.id)?.monitor;
			if (monitor?.ativo) {
				toast.info(`${alvo.nome} já é monitorado nesta unidade`);
				monitorando = null;
				return;
			}
			// Pausado: retoma o mesmo monitor; incluir de novo seria recusado pela API.
			if (monitor) await api.patch(`djen/monitoramentos/${monitor.id}`, { ativo: true, tribunais });
			else
				await api.post('djen/monitoramentos', {
					tipo: 'parte',
					valor: alvo.nome,
					tribunais
				});
			toast.success(`${alvo.nome} passa a ser monitorado no DJEN`);
			monitorando = null;
			await carregar();
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível ligar o monitoramento.'));
		} finally {
			ocupado = false;
		}
	}

	async function desligarMonitor(nome: AtendidoNome) {
		if (!nome.monitor) return;
		ocupado = true;
		try {
			// Como em ligar: o monitor é o da unidade ativa agora.
			if (carregadoPara !== $unidadeAtiva) await carregar();
			if (carregadoPara !== $unidadeAtiva) return;
			const monitor = nomes.find((n) => n.id === nome.id)?.monitor;
			if (!monitor?.ativo) return;
			await api.patch(`djen/monitoramentos/${monitor.id}`, { ativo: false });
			toast.success(`Monitoramento de ${nome.nome} desligado; publicações preservadas`);
			await carregar();
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível desligar o monitoramento.'));
		} finally {
			ocupado = false;
		}
	}

	// --- buscar publicações anteriores ----------------------------------------

	type Resumo = ResumoBusca & {
		tribunais: string[];
		unidade?: number;
		repeticao: boolean;
		de: string;
		ate: string;
	};

	let buscando = $state<AtendidoNome | null>(null);
	let de = $state('');
	let ate = $state('');
	let tribunaisBusca = $state<string[]>([]);
	let progresso = $state('');
	let resumo = $state<Resumo | null>(null);

	const erroPeriodo = $derived(erroPeriodoBusca(de, ate));

	function abrirBusca(nome: AtendidoNome) {
		({ de, ate } = periodoPadraoBusca());
		tribunaisBusca = [...(nome.monitor?.tribunais ?? [])];
		resumo = null;
		progresso = '';
		buscando = nome;
	}

	// `fila` vazia: o período inteiro; senão, só as janelas que falharam antes.
	async function buscarAnteriores(event?: SubmitEvent, repetir?: [string, string][]) {
		event?.preventDefault();
		// A repetição usa as janelas que falharam, não as datas atuais do formulário.
		if (!buscando || (!repetir && erroPeriodo)) return;
		// O período da busca original vale para o link do acervo também na repetição.
		const periodo = repetir && resumo ? { de: resumo.de, ate: resumo.ate } : { de, ate };
		const fila = repetir ?? janelasBusca(de, ate);
		// Repetição usa os tribunais e a unidade da busca que falhou, não os da tela agora.
		const ativa = $unidadeAtiva;
		const tribunais = repetir && resumo ? resumo.tribunais : [...tribunaisBusca];
		const unidade =
			repetir && resumo ? resumo.unidade : typeof ativa === 'number' ? ativa : undefined;
		ocupado = true;
		resumo = null;
		try {
			const total = await buscarPorJanelas(
				{
					tipo: 'parte',
					valor: buscando.nome,
					tribunais,
					...(unidade === undefined ? {} : { unidade_id: unidade })
				},
				fila,
				(indice, [inicio, fim]) =>
					(progresso = `Período ${indice + 1} de ${fila.length}: ${formatDateOnly(inicio)} a ${formatDateOnly(fim)}`),
				([inicio], err) =>
					toast.error(mensagemDeErro(err, `Falha no período de ${formatDateOnly(inicio)}.`))
			);
			resumo = {
				...total,
				tribunais,
				unidade,
				repeticao: !!repetir,
				de: periodo.de,
				ate: periodo.ate
			};
		} finally {
			ocupado = false;
			progresso = '';
		}
	}
</script>

<Card.Root>
	<Card.Header>
		<Card.Title>Variações do nome</Card.Title>
		<Card.Description>
			Outras formas como a parte aparece nas publicações (sigla, grafia antiga). Servem para
			reconhecer e sugerir a parte.
			{#if comDjen}
				"Monitorar no DJEN" traz as publicações novas daqui em diante; "Buscar publicações
				anteriores" consulta um período uma vez, sem deixar nada cadastrado.
			{/if}
		</Card.Description>
	</Card.Header>
	<Card.Content class="space-y-4">
		{#if !carregado}
			<p class="text-sm text-muted-foreground">Carregando…</p>
		{:else if nomes.length === 0}
			<p class="text-sm text-muted-foreground">Nenhuma variação cadastrada.</p>
		{:else}
			<ul class="divide-y rounded-md border text-sm" aria-label="Variações do nome">
				{#each nomes as nome (nome.id)}
					<li class="flex flex-wrap items-center gap-3 px-3 py-2">
						{#if editando === nome.id}
							<form class="flex flex-1 flex-wrap gap-2" onsubmit={(e) => salvar(e, nome)}>
								<Input
									class="min-w-0 flex-1"
									bind:value={texto}
									maxlength={150}
									aria-label="Novo texto de {nome.nome}"
									{...$soConsulta}
								/>
								<Button type="submit" size="sm" disabled={enviando || !texto.trim()}>Salvar</Button>
								<Button type="button" size="sm" variant="outline" onclick={() => (editando = null)}>
									Cancelar
								</Button>
								{#if nome.monitor}
									<p class="w-full text-xs text-muted-foreground">
										O monitoramento no DJEN seguirá o nome novo.
									</p>
								{/if}
							</form>
						{:else}
							<span class="min-w-0 flex-1 break-words">{nome.nome}</span>
							{#if nome.monitor !== undefined}
								<label class="flex items-center gap-2">
									<Switch
										bind:checked={
											() => !!nome.monitor?.ativo,
											(v) => (v ? abrirMonitor(nome) : desligarMonitor(nome))
										}
										disabled={ocupado || $soConsulta.disabled}
										aria-label="Monitorar {nome.nome} no DJEN"
									/>
									<span class="text-xs text-muted-foreground">
										Monitorar no DJEN{nome.monitor?.ativo
											? ` (${nome.monitor.tribunais.join(', ')})`
											: ''}
									</span>
								</label>
								<Button
									variant="ghost"
									size="sm"
									class="h-8 w-8 p-0"
									title="Buscar publicações anteriores"
									aria-label="Buscar publicações anteriores de {nome.nome}"
									onclick={() => abrirBusca(nome)}
									{...$soConsulta}
								>
									<History class="h-4 w-4" />
								</Button>
							{/if}
							{#if podeEditar}
								<Button
									variant="ghost"
									size="sm"
									class="h-8 w-8 p-0"
									title="Editar"
									aria-label="Editar {nome.nome}"
									onclick={() => {
										texto = nome.nome;
										editando = nome.id;
									}}
									{...$soConsulta}
								>
									<Pencil class="h-4 w-4" />
								</Button>
								<Button
									variant="ghost"
									size="sm"
									class="h-8 w-8 p-0 hover:text-destructive"
									title="Remover"
									aria-label="Remover {nome.nome}"
									onclick={() => remover(nome)}
									{...$soConsulta}
								>
									<X class="h-4 w-4" />
								</Button>
							{/if}
						{/if}
					</li>
				{/each}
			</ul>
		{/if}
		{#if podeEditar}
			<form class="flex max-w-xl gap-2" onsubmit={adicionar}>
				<Input
					bind:value={novo}
					maxlength={150}
					placeholder="Nova variação do nome"
					aria-label="Nova variação do nome"
					{...$soConsulta}
				/>
				<Button
					type="submit"
					variant="outline"
					disabled={enviando || !novo.trim()}
					{...$soConsulta}
				>
					Adicionar
				</Button>
			</form>
		{/if}
	</Card.Content>
</Card.Root>

<Dialog.Root open={monitorando !== null} onOpenChange={(v) => !v && (monitorando = null)}>
	<Dialog.Content class="sm:max-w-lg">
		<Dialog.Header>
			<Dialog.Title>Monitorar {monitorando?.nome} no DJEN</Dialog.Title>
			<Dialog.Description>
				A rotina diária passa a buscar publicações com este nome a partir de hoje, na unidade ativa.
				Para trazer as anteriores, use "Buscar publicações anteriores".
			</Dialog.Description>
		</Dialog.Header>
		<div class="flex flex-wrap items-end gap-3">
			<FiltrosBusca
				id="monitorar-variacao"
				bind:de
				bind:ate
				bind:tribunais
				unidades={me?.unidades ?? []}
				comPeriodo={false}
				exigirTribunalMonitoramento
				{erroTribunais}
			/>
		</div>
		<Dialog.Footer>
			<Button variant="outline" onclick={() => (monitorando = null)} disabled={ocupado}>
				Cancelar
			</Button>
			<Button onclick={ligarMonitor} disabled={ocupado}>Monitorar</Button>
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>

<Dialog.Root
	open={buscando !== null}
	onOpenChange={(v) => {
		if (!v && !ocupado) buscando = null;
	}}
>
	<Dialog.Content class="sm:max-w-lg">
		<Dialog.Header>
			<Dialog.Title>Buscar publicações anteriores</Dialog.Title>
			<Dialog.Description>
				Consulta o DJEN uma vez por "{buscando?.nome}" no período escolhido. O resultado vai para o
				acervo da unidade ativa; nada fica cadastrado para depois.
			</Dialog.Description>
		</Dialog.Header>
		<form id="busca-anteriores" class="space-y-3" onsubmit={buscarAnteriores}>
			<div class="flex flex-wrap items-end gap-3">
				<div>
					<label for="busca-anteriores-de" class="mb-1 block text-sm font-medium">De</label>
					<Input id="busca-anteriores-de" type="date" bind:value={de} disabled={ocupado} />
				</div>
				<div>
					<label for="busca-anteriores-ate" class="mb-1 block text-sm font-medium">Até</label>
					<Input id="busca-anteriores-ate" type="date" bind:value={ate} disabled={ocupado} />
				</div>
			</div>
			<div class="flex flex-wrap items-end gap-3">
				<FiltrosBusca
					id="busca-anteriores"
					bind:de
					bind:ate
					bind:tribunais={tribunaisBusca}
					unidades={me?.unidades ?? []}
					comPeriodo={false}
				/>
			</div>
			{#if erroPeriodo}<p class="text-sm text-destructive" role="alert">{erroPeriodo}</p>{/if}
			{#if progresso}<p class="text-sm text-muted-foreground" role="status">{progresso}</p>{/if}
			{#if resumo}
				<div class="rounded-md border p-3 text-sm" role="status">
					<p>
						{resumo.repeticao ? 'Repetição dos períodos com falha: ' : ''}{resumoBuscaDjen(
							resumo,
							resumo.tribunais
						)}
					</p>
					{#if resumo.teto}
						<p class="text-destructive">
							O DJEN devolveu o máximo de resultados num dos períodos: parte das publicações pode
							ter ficado de fora. Repita com um período menor.
						</p>
					{/if}
					{#if resumo.falhas.length}
						{@const falhas = resumo.falhas}
						<p class="text-destructive">
							{falhas.length === 1 ? 'Este período falhou' : 'Estes períodos falharam'} ou vieram incompletos:
						</p>
						<ul class="list-disc pl-5 text-destructive" aria-label="Períodos com falha">
							{#each falhas as [inicio, fim] (inicio)}
								<li>{formatDateOnly(inicio)} a {formatDateOnly(fim)}</li>
							{/each}
						</ul>
						<Button
							type="button"
							size="sm"
							variant="outline"
							class="mt-1"
							disabled={ocupado}
							onclick={() => buscarAnteriores(undefined, falhas)}
						>
							Repetir só {falhas.length === 1 ? 'este período' : 'estes períodos'}
						</Button>
					{/if}
					{#if buscando && resumo.encontradas}
						<a
							class="mt-1 inline-block underline"
							href={linkAcervoBusca({ tipo: 'parte', valor: buscando.nome, ...resumo })}
							data-sveltekit-preload-data="off"
							onclick={() => resumo?.unidade !== undefined && definirUnidadeAtiva(resumo.unidade)}
						>
							Ver no acervo
						</a>
					{/if}
				</div>
			{/if}
		</form>
		<Dialog.Footer>
			<Button variant="outline" onclick={() => (buscando = null)} disabled={ocupado}>Fechar</Button>
			<Button type="submit" form="busca-anteriores" disabled={ocupado || !!erroPeriodo}>
				{ocupado ? 'Buscando…' : 'Buscar'}
			</Button>
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>
