<script lang="ts" module>
	import type { LadoParte, ParteNovaInput } from '#lib/types/index.ts';
	import type { AcervoItem } from '#lib/types/djen.ts';

	/** Parte para importar uma publicação; `null` é "importar sem parte". */
	export type EscolhaParte = {
		id_parte: number | null;
		id_atendido: number | null;
		nome: string;
		/** Parte cadastrada no modal: só é gravada pela importação. */
		nova?: ParteNovaInput;
		/** Identidade da parte nova até ser gravada: um cadastro, uma parte (homônimos não se fundem). */
		temp?: number;
		/** Nomes do destinatário no DJEN, gravados como variações da parte nova. */
		variacoes?: string[];
		/** Sugerida por uma origem deduzida, não registrada na captura. */
		estimada?: boolean;
		/** Parte sem atendido sugerida pela origem: o usuário escolhe o lado. */
		escolherLado?: boolean;
		lado?: LadoParte;
	};

	/** Parte escolhida, mas ainda sem o lado que precisa ser escolhido. */
	export const faltaLado = (e: EscolhaParte | null | undefined) => !!e?.escolherLado && !e.lado;

	/**
	 * Sugestões para as publicações de um mesmo processo. Primeiro as partes cuja
	 * variação é o nome monitorado que trouxe a publicação (inclusive sem atendido);
	 * os atendidos pelos destinatários completam. Escolhe sozinho só com uma parte
	 * pela origem ou, sem nenhuma, com um único atendido: homônimos ficam para o usuário.
	 */
	export function sugestoesParte(itens: AcervoItem[]) {
		const origem = new Map<number, EscolhaParte>();
		const atendidosDasPartes = new Set<number>();
		for (const p of itens.flatMap((i) => i.partes_sugeridas ?? [])) {
			const estimada = (origem.get(p.id_parte)?.estimada ?? true) && p.estimada;
			// Adversária ou órgão público também chegam por aqui: o lado não é presumido.
			const escolherLado = p.id_atendido === null;
			origem.set(p.id_parte, {
				id_parte: p.id_parte,
				id_atendido: null,
				nome: p.nome,
				estimada,
				escolherLado
			});
			if (p.id_atendido !== null) atendidosDasPartes.add(p.id_atendido);
		}
		const atendidos = new Map<number, EscolhaParte>();
		for (const a of itens.flatMap((i) => i.atendidos_sugeridos ?? []))
			if (!atendidosDasPartes.has(a.id))
				atendidos.set(a.id, { id_parte: null, id_atendido: a.id, nome: a.nome });
		const pelaOrigem = [...origem.values()];
		const opcoes = [...pelaOrigem, ...atendidos.values()];
		const escolha =
			pelaOrigem.length === 1
				? pelaOrigem[0]
				: !pelaOrigem.length && opcoes.length === 1
					? opcoes[0]
					: undefined;
		return { opcoes, escolha, pelaOrigem };
	}

	let ultimaTemp = 0;

	export function chaveEscolha(e: EscolhaParte | null | undefined): string {
		if (e === undefined) return '';
		if (e === null) return 'sem_parte';
		if (e.nova) return `n${e.temp}`;
		return e.id_parte !== null ? `p${e.id_parte}` : `a${e.id_atendido}`;
	}

	/** Campos da parte no corpo de `POST djen/busca-parte/importar`. */
	export function corpoParte(e: EscolhaParte | null) {
		if (e === null) return { sem_parte: true };
		const parte = e.nova
			? { parte_nova: e.nova, variacoes: e.variacoes ?? [] }
			: e.id_parte !== null
				? { id_parte: e.id_parte }
				: { id_atendido: e.id_atendido };
		// shortcut: lado fixo, salvo na parte sem atendido sugerida pela origem.
		return { ...parte, lado: e.lado ?? 'representado', sem_parte: false };
	}
</script>

<script lang="ts">
	import { api } from '#lib/api-client.ts';
	import { Badge } from '#lib/components/ui/badge/index.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import { Input } from '#lib/components/ui/input/index.ts';
	import * as Select from '#lib/components/ui/select/index.ts';
	import {
		LADO_PARTE_LABEL,
		TIPO_PARTE_LABEL,
		type ParteCandidata,
		type TipoParte
	} from '#lib/types/index.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';

	let {
		valor,
		escolher,
		rotulo,
		sugeridos = [],
		destinatarios = [],
		outras = [],
		disabled = false
	}: {
		/** `undefined`: ainda não escolhida. */
		valor: EscolhaParte | null | undefined;
		escolher: (e: EscolhaParte | null) => void;
		rotulo: string;
		sugeridos?: EscolhaParte[];
		destinatarios?: string[];
		/** Partes escolhidas em outras publicações do mesmo lote. */
		outras?: EscolhaParte[];
		disabled?: boolean;
	} = $props();

	const TIPOS = Object.entries(TIPO_PARTE_LABEL) as [TipoParte, string][];
	const opcoes = $derived.by(() => {
		const todas: EscolhaParte[] = [...sugeridos, ...outras, ...(valor ? [valor] : [])];
		return [...new Map(todas.map((o) => [chaveEscolha(o), o])).values()];
	});

	let modo = $state<'buscar' | 'cadastrar' | null>(null);
	let termo = $state('');
	let candidatas = $state<ParteCandidata[]>([]);
	let erro = $state('');
	let espera: ReturnType<typeof setTimeout> | undefined;
	let nova = $state({ nome: '', tipo: 'fisica' as TipoParte, variacao: '' });

	function aoDigitar(q: string) {
		clearTimeout(espera);
		espera = setTimeout(async () => {
			erro = '';
			try {
				candidatas =
					q.trim().length < 2
						? []
						: await api.get<ParteCandidata[]>(`partes?q=${encodeURIComponent(q.trim())}`);
			} catch (e) {
				erro = mensagemDeErro(e, 'Não foi possível buscar as partes.');
			}
		}, 300);
	}

	function usar(c: ParteCandidata) {
		// O back recusa id_parte e id_atendido juntos: a parte já existente vai pelo id dela.
		escolher({
			id_parte: c.id_parte,
			id_atendido: c.id_parte === null ? c.id_atendido : null,
			nome: c.nome
		});
		modo = null;
		termo = '';
		candidatas = [];
	}

	function abrirCadastro() {
		const nome = destinatarios[0] ?? '';
		nova = { nome, tipo: 'fisica', variacao: nome };
		candidatas = [];
		modo = 'cadastrar';
		aoDigitar(nome);
	}

	function cadastrar(event: SubmitEvent) {
		event.preventDefault();
		const nome = nova.nome.trim();
		if (!nome) {
			erro = 'Informe o nome da parte.';
			return;
		}
		escolher({
			id_parte: null,
			id_atendido: null,
			nome,
			nova: { tipo: nova.tipo, nome },
			temp: ++ultimaTemp,
			variacoes: nova.variacao ? [nova.variacao] : []
		});
		modo = null;
	}

	// Reaproveitamento explícito de uma parte nova de outra linha: soma a variação desta.
	function reaproveitar(o: EscolhaParte) {
		const variacoes = new Set([...(o.variacoes ?? []), ...(nova.variacao ? [nova.variacao] : [])]);
		escolher({ ...o, variacoes: [...variacoes] });
		modo = null;
	}

	const preparadas = $derived(outras.filter((o) => o.nova));
</script>

<div class="space-y-2">
	<div class="flex flex-wrap items-center gap-2">
		<Select.Root
			type="single"
			value={chaveEscolha(valor)}
			onValueChange={(k) =>
				escolher(k === 'sem_parte' ? null : (opcoes.find((o) => chaveEscolha(o) === k) ?? null))}
			{disabled}
		>
			<Select.Trigger
				class="w-full sm:w-72 {valor === undefined ? 'border-destructive' : ''}"
				aria-label={rotulo}
			>
				<span class="truncate">
					{valor === undefined ? 'Escolha a parte' : valor === null ? 'Sem parte' : valor.nome}
				</span>
			</Select.Trigger>
			<Select.Content>
				<Select.Item value="sem_parte">Sem parte</Select.Item>
				{#each opcoes as o (chaveEscolha(o))}
					<Select.Item value={chaveEscolha(o)}>
						{o.nome}{o.nova ? ' (nova)' : ''}{o.estimada ? ' (origem estimada)' : ''}
					</Select.Item>
				{/each}
			</Select.Content>
		</Select.Root>
		{#if !disabled}
			<Button
				type="button"
				variant="outline"
				size="sm"
				onclick={() => {
					modo = modo === 'buscar' ? null : 'buscar';
					candidatas = [];
				}}
			>
				Buscar parte
			</Button>
			<Button type="button" variant="outline" size="sm" onclick={abrirCadastro}>
				Cadastrar nova parte
			</Button>
		{/if}
	</div>

	{#if modo === 'buscar' && !disabled}
		<div class="space-y-1 rounded-md border p-2">
			<Input
				placeholder="Buscar parte ou atendido pelo nome"
				aria-label="Buscar parte ou atendido pelo nome"
				bind:value={termo}
				oninput={() => aoDigitar(termo)}
			/>
			{#if termo.trim().length >= 2}
				<ul class="max-h-48 overflow-y-auto">
					{#each candidatas as c (c.id_parte ?? `a${c.id_atendido}`)}
						<li>
							<button
								type="button"
								class="flex w-full flex-wrap items-center gap-2 px-2 py-1.5 text-left text-sm hover:bg-accent"
								onclick={() => usar(c)}
							>
								<span class="font-medium">{c.nome}</span>
								{#if c.id_atendido}<Badge variant="outline">Atendido</Badge>
								{:else}<Badge variant="secondary">{TIPO_PARTE_LABEL[c.tipo]}</Badge>{/if}
								{#if c.unidade}<span class="text-xs text-muted-foreground">{c.unidade}</span>{/if}
							</button>
						</li>
					{:else}
						<li class="px-2 py-1.5 text-sm text-muted-foreground">Nenhuma parte encontrada.</li>
					{/each}
				</ul>
			{/if}
		</div>
	{/if}

	{#if modo === 'cadastrar' && !disabled}
		<form class="space-y-2 rounded-md border p-2" onsubmit={cadastrar}>
			<div class="grid gap-2 sm:grid-cols-[1fr_auto]">
				<Input
					aria-label="Nome da nova parte"
					placeholder="Nome da parte"
					maxlength={150}
					bind:value={nova.nome}
					oninput={() => aoDigitar(nova.nome)}
				/>
				<Select.Root type="single" bind:value={nova.tipo}>
					<Select.Trigger class="w-full sm:w-44" aria-label="Tipo da nova parte">
						{TIPO_PARTE_LABEL[nova.tipo]}
					</Select.Trigger>
					<Select.Content>
						{#each TIPOS as [v, r] (v)}<Select.Item value={v}>{r}</Select.Item>{/each}
					</Select.Content>
				</Select.Root>
			</div>
			{#if destinatarios.length}
				<label class="block text-xs text-muted-foreground">
					Nome na publicação, guardado como variação para as próximas
					<select
						class="mt-1 block w-full rounded-md border bg-background px-2 py-1.5 text-sm text-foreground"
						bind:value={nova.variacao}
					>
						<option value="">Não guardar variação</option>
						{#each destinatarios as d (d)}<option value={d}>{d}</option>{/each}
					</select>
				</label>
			{/if}
			{#if candidatas.length}
				<div class="text-sm">
					<p class="text-xs text-muted-foreground">Já cadastradas com nome parecido:</p>
					<ul>
						{#each candidatas.slice(0, 5) as c (c.id_parte ?? `a${c.id_atendido}`)}
							<li class="flex items-center justify-between gap-2">
								<span class="truncate">{c.nome}</span>
								<Button type="button" size="sm" variant="ghost" onclick={() => usar(c)}>
									Usar esta
								</Button>
							</li>
						{/each}
					</ul>
				</div>
			{/if}
			{#if preparadas.length}
				<div class="text-sm">
					<p class="text-xs text-muted-foreground">
						Partes novas deste lote (a variação escolhida acima é somada):
					</p>
					<ul>
						{#each preparadas as o (chaveEscolha(o))}
							<li class="flex items-center justify-between gap-2">
								<span class="truncate">{o.nome} ({TIPO_PARTE_LABEL[o.nova!.tipo]})</span>
								<Button
									type="button"
									size="sm"
									variant="ghost"
									aria-label={`Reaproveitar ${o.nome}`}
									onclick={() => reaproveitar(o)}
								>
									Reaproveitar
								</Button>
							</li>
						{/each}
					</ul>
				</div>
			{/if}
			<p class="text-xs text-muted-foreground">A parte é gravada ao importar a publicação.</p>
			<div class="flex gap-2">
				<Button type="submit" size="sm">Usar nova parte</Button>
				<Button type="button" size="sm" variant="ghost" onclick={() => (modo = null)}>
					Cancelar
				</Button>
			</div>
		</form>
	{/if}
	{#if valor?.escolherLado}
		<Select.Root
			type="single"
			value={valor.lado ?? ''}
			onValueChange={(v) => escolher({ ...valor, lado: v as LadoParte })}
			{disabled}
		>
			<Select.Trigger
				class="w-full sm:w-72 {valor.lado ? '' : 'border-destructive'}"
				aria-label={rotulo.replace(/^Parte da/, 'Lado na')}
			>
				{valor.lado ? LADO_PARTE_LABEL[valor.lado] : 'Escolha o lado'}
			</Select.Trigger>
			<Select.Content>
				{#each Object.entries(LADO_PARTE_LABEL) as [v, r] (v)}
					<Select.Item value={v}>{r}</Select.Item>
				{/each}
			</Select.Content>
		</Select.Root>
	{/if}
	{#if erro}<p role="alert" class="text-sm text-destructive">{erro}</p>{/if}
</div>
