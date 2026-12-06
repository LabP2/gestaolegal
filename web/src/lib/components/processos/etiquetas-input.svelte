<script lang="ts">
	import { onMount } from 'svelte';
	import { toast } from 'svelte-sonner';
	import { api } from '#lib/api-client.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import EtiquetaChip from './etiqueta-chip.svelte';
	import { chaveEtiqueta, type Etiqueta, type EtiquetaComUso } from '#lib/types/index.ts';
	import X from '@lucide/svelte/icons/x';

	/**
	 * Chips + campo com autocompletar. Sugere desde a primeira letra (o catálogo
	 * é pequeno e filtrado aqui). Tab aceita a primeira sugestão (ou a escolhida
	 * com ↑/↓); Enter aceita a escolhida, o nome igual já existente ou, se não
	 * houver, cria a etiqueta (quando `podeCriar`). Backspace no campo vazio
	 * tira a última. Também serve de filtro (`podeCriar = false`).
	 */
	let {
		selecionadas = $bindable([]),
		podeCriar = false,
		id = 'etiquetas',
		placeholder = 'Digite para buscar etiquetas',
		catalogo: catalogoInicial,
		onchange
	}: {
		selecionadas?: Etiqueta[];
		podeCriar?: boolean;
		id?: string;
		placeholder?: string;
		/** Catálogo já carregado pela página; sem ele, o campo busca. */
		catalogo?: EtiquetaComUso[];
		onchange?: (etiquetas: Etiqueta[]) => void;
	} = $props();

	const MAX_SUGESTOES = 8;

	// svelte-ignore state_referenced_locally
	let catalogo = $state<EtiquetaComUso[]>(catalogoInicial ?? []);
	let texto = $state('');
	let aberto = $state(false);
	// -1: nenhuma sugestão escolhida com as setas.
	let ativa = $state(-1);
	let criando = $state(false);

	onMount(async () => {
		if (catalogoInicial) return;
		try {
			catalogo = await api.get<EtiquetaComUso[]>('etiquetas');
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível carregar as etiquetas'));
		}
	});

	const chave = $derived(chaveEtiqueta(texto));
	const usadas = $derived(new Set(selecionadas.map((e) => e.id)));
	const sugestoes = $derived.by(() => {
		const livres = catalogo.filter((e) => !usadas.has(e.id));
		if (!chave) {
			// Campo vazio: as mais usadas.
			return [...livres]
				.sort((a, b) => b.total_processos - a.total_processos)
				.slice(0, MAX_SUGESTOES);
		}
		const comecam = livres.filter((e) => chaveEtiqueta(e.nome).startsWith(chave));
		const contem = livres.filter(
			(e) => !chaveEtiqueta(e.nome).startsWith(chave) && chaveEtiqueta(e.nome).includes(chave)
		);
		return [...comecam, ...contem].slice(0, MAX_SUGESTOES);
	});
	const existente = $derived(catalogo.find((e) => chaveEtiqueta(e.nome) === chave));
	const oferecerCriacao = $derived(podeCriar && !!chave && !existente);

	$effect(() => {
		// Nova lista de sugestões: volta ao primeiro item.
		void sugestoes;
		ativa = -1;
	});

	function mudar(novas: Etiqueta[]) {
		selecionadas = novas;
		onchange?.(novas);
	}

	function adicionar(etiqueta: Etiqueta) {
		if (!usadas.has(etiqueta.id)) {
			mudar([...selecionadas, { id: etiqueta.id, nome: etiqueta.nome, cor: etiqueta.cor }]);
		}
		texto = '';
	}

	function remover(id: number) {
		mudar(selecionadas.filter((e) => e.id !== id));
	}

	async function criar() {
		if (criando) return;
		criando = true;
		try {
			const nova = await api.post<EtiquetaComUso>('etiquetas', { nome: texto });
			catalogo = [...catalogo, { ...nova, total_processos: 0 }];
			adicionar(nova);
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível criar a etiqueta'));
		} finally {
			criando = false;
		}
	}

	function aoTeclar(event: KeyboardEvent) {
		const total = sugestoes.length;
		if (event.key === 'ArrowDown' && total) {
			event.preventDefault();
			aberto = true;
			ativa = (ativa + 1) % total;
		} else if (event.key === 'ArrowUp' && total) {
			event.preventDefault();
			ativa = ativa <= 0 ? total - 1 : ativa - 1;
		} else if (event.key === 'Tab' && aberto && chave && total) {
			event.preventDefault();
			adicionar(sugestoes[Math.max(ativa, 0)]);
		} else if (event.key === 'Enter') {
			// Nunca submete o formulário do processo pelo Enter deste campo.
			event.preventDefault();
			if (aberto && ativa >= 0 && total) adicionar(sugestoes[ativa]);
			else if (!chave) return;
			else if (existente) adicionar(existente);
			else if (podeCriar) void criar();
			else toast.info('Só administradores, professores e orientadores criam etiquetas.');
		} else if (event.key === 'Backspace' && !texto && selecionadas.length) {
			remover(selecionadas[selecionadas.length - 1].id);
		} else if (event.key === 'Escape') {
			aberto = false;
		}
	}
</script>

<div class="relative">
	<div
		class="flex min-h-9 w-full flex-wrap items-center gap-1 rounded-md border border-input bg-background px-2 py-1 text-sm focus-within:ring-2 focus-within:ring-ring"
	>
		{#each selecionadas as etiqueta (etiqueta.id)}
			<EtiquetaChip {etiqueta}>
				<button
					type="button"
					class="rounded hover:bg-black/10"
					aria-label={`Remover ${etiqueta.nome}`}
					onclick={() => remover(etiqueta.id)}
				>
					<X class="size-3" />
				</button>
			</EtiquetaChip>
		{/each}
		<input
			{id}
			bind:value={texto}
			role="combobox"
			aria-expanded={aberto}
			aria-controls={`${id}-lista`}
			aria-autocomplete="list"
			autocomplete="off"
			class="h-7 min-w-32 flex-1 bg-transparent outline-none"
			placeholder={selecionadas.length ? '' : placeholder}
			oninput={() => (aberto = true)}
			onfocus={() => (aberto = true)}
			onblur={() => setTimeout(() => (aberto = false), 150)}
			onkeydown={aoTeclar}
		/>
	</div>
	{#if aberto && (sugestoes.length || oferecerCriacao)}
		<ul
			id={`${id}-lista`}
			role="listbox"
			class="absolute z-50 mt-1 max-h-64 w-full overflow-auto rounded-md border bg-popover p-1 text-sm shadow-md"
		>
			{#each sugestoes as etiqueta, i (etiqueta.id)}
				<li
					role="option"
					aria-selected={i === ativa}
					class="flex cursor-pointer items-center justify-between rounded px-2 py-1.5 {i === ativa
						? 'bg-accent'
						: ''}"
					onmousedown={(e) => {
						e.preventDefault();
						adicionar(etiqueta);
					}}
					onmouseenter={() => (ativa = i)}
				>
					<EtiquetaChip {etiqueta} />
					<span class="text-xs text-muted-foreground">{etiqueta.total_processos}</span>
				</li>
			{/each}
			{#if oferecerCriacao}
				<li
					role="option"
					aria-selected={false}
					class="cursor-pointer rounded px-2 py-1.5 text-muted-foreground hover:bg-accent"
					onmousedown={(e) => {
						e.preventDefault();
						void criar();
					}}
				>
					Criar “{texto.trim()}” <span class="text-xs">(Enter)</span>
				</li>
			{/if}
		</ul>
	{/if}
</div>
