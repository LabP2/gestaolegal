<script lang="ts">
	import { page } from '$app/state';
	import { goto } from '$app/navigation';
	import { untrack } from 'svelte';
	import { SvelteSet } from 'svelte/reactivity';
	import { ContextMenu } from 'bits-ui';
	import { toast } from 'svelte-sonner';
	import { soConsulta } from '#lib/stores/unidade.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { nomeOriginalArquivo } from '#lib/utils/arquivos.ts';
	import { api, apiFetch, enviarComProgresso, unwrapApiResponse } from '#lib/api-client.ts';
	import type {
		Anexo as ArquivoCaso,
		Pasta as PastaCaso,
		NoArvore,
		Arvore
	} from '#lib/types/anexo.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import { Input } from '#lib/components/ui/input/index.ts';
	import { Checkbox } from '#lib/components/ui/checkbox/index.ts';
	import * as Card from '#lib/components/ui/card/index.ts';
	import * as Table from '#lib/components/ui/table/index.ts';
	import * as DropdownMenu from '#lib/components/ui/dropdown-menu/index.ts';
	import * as Dialog from '#lib/components/ui/dialog/index.ts';
	import * as AlertDialog from '#lib/components/ui/alert-dialog/index.ts';
	import ArrowDownUp from '@lucide/svelte/icons/arrow-down-up';

	import Download from '@lucide/svelte/icons/download';
	import Eye from '@lucide/svelte/icons/eye';
	import Folder from '@lucide/svelte/icons/folder';
	import FolderInput from '@lucide/svelte/icons/folder-input';
	import FolderPlus from '@lucide/svelte/icons/folder-plus';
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
	 * progresso, pré-visualização, renomear, pastas aninhadas (criar, renomear,
	 * excluir vazia, mover arquivos) e a pasta virtual "Eventos".
	 *
	 * Mesma interface do painel anterior (`arquivos-caso.svelte`): fica montado o
	 * tempo todo para os envios não pararem ao trocar de aba; `visivel` só mostra.
	 */
	let {
		arquivos,
		casoId = 0,
		baseInicial,
		rotuloInicial = 'Arquivos',
		arvoreInicial = false,
		podeAnexar,
		podeGerirAnexos: podeGerirInicial,
		visivel = true,
		onArquivosChange
	}: {
		arquivos: ArquivoCaso[];
		casoId?: number;
		baseInicial?: string;
		rotuloInicial?: string;
		arvoreInicial?: boolean;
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
		estado: 'fila' | 'enviando' | 'verificando' | 'feito' | 'erro' | 'cancelado';
		/** Pasta aberta quando o arquivo entrou na fila; nulo = raiz. */
		pasta: number | null;
		base: string;
		destino: string;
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

	const baseRaiz = $derived(baseInicial ?? `caso/${casoId}`);
	let cache = $state<Record<string, ArquivoCaso[]>>({});
	let busca = $state('');
	let ordem = $state<Ordem>('nome');
	let crescente = $state(true);
	let visao = $state<'lista' | 'grade'>(lerVisao());
	type Segmento = {
		tipo: 'dono' | 'no' | 'pasta';
		id: number | string;
		rotulo: string;
		base?: string;
		pode_enviar?: boolean;
		pode_gerir?: boolean;
		chave?: string;
	};
	const raiz = $derived<Segmento>({
		tipo: arvoreInicial ? 'no' : 'dono',
		chave: '',
		id: casoId,
		rotulo: rotuloInicial,
		base: baseRaiz
	});
	let caminho = $state<Segmento[]>([]);
	const donoAtual = $derived(caminho.findLast((s) => s.tipo === 'dono') ?? raiz);
	const podeGerirAnexos = $derived(podeGerirInicial || (donoAtual.pode_gerir ?? false));
	const baseAtual = $derived(donoAtual.base ?? baseRaiz);
	let lista = $derived(cache[baseAtual] ?? (baseAtual === baseRaiz ? arquivos : []));
	const noAtual = $derived(caminho.at(-1)?.tipo === 'no' ? (caminho.at(-1)?.chave ?? '') : null);
	const pasta = $derived<number | 'caso'>(
		caminho.at(-1)?.tipo === 'pasta' ? Number(caminho.at(-1)?.id) : 'caso'
	);
	const prefixoDono = $derived(
		caminho.slice(0, caminho.findLastIndex((s) => s.tipo === 'dono') + 1)
	);
	// Pastas de evento são navegáveis; sua gestão continua indisponível aqui.
	const permiteGerirPastas = $derived(!baseAtual.startsWith('evento/'));
	let arvore = $state<Arvore | null>(null);
	let paginaArvore = $state(1);

	let movendoPasta = $state<PastaCaso | null>(null);
	let pastasCarregadas = $state(false);
	let basePastas = $state('');
	let pastas = $state<PastaCaso[]>([]);
	let editandoPasta = $state<{ id: number | null; nome: string } | null>(null);
	let salvandoPasta = $state(false);
	let movendo = $state<number[] | null>(null);

	const selecionados = new SvelteSet<number>();
	let fila = $state<Envio[]>([]);
	let arrastando = $state(0);
	let previa = $state<{ nome: string; rota: string } | null>(null);
	let renomeando = $state<{ arquivo: ArquivoCaso; nome: string } | null>(null);
	let salvandoNome = $state(false);
	let excluir = $state<number[] | null>(null);
	let excluindo = $state(false);
	let verificandoSubstituto = $state(false);
	let substituindo = $state<number | null>(null);
	let fileInput: HTMLInputElement;
	let replaceInput: HTMLInputElement;
	let container = $state<HTMLElement | null>(null);

	const meId = $derived((page.data as { me?: { id?: number } }).me?.id ?? null);
	const bloqueado = $derived(Boolean($soConsulta.disabled));
	// Em "Todas as unidades" os botões aparecem desativados, com o motivo; o envio fica barrado.
	const mostraEnviar = $derived(podeAnexar && noAtual === null && (donoAtual.pode_enviar ?? true));
	const podeEnviar = $derived(mostraEnviar && !bloqueado);
	const editavel = $derived(noAtual === null);
	const pastasOrdenadas = $derived(
		[...pastas].sort((a, b) => a.nome.localeCompare(b.nome, 'pt-BR', { numeric: true }))
	);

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

	// Cada gravação confirmada invalida listagens anteriores só desse dono.
	const revisoes = new Map<string, number>();

	function atualizar(nova: ArquivoCaso[], base = baseAtual) {
		revisoes.set(base, (revisoes.get(base) ?? 0) + 1);
		cache[base] = nova;
		if (base === baseRaiz) onArquivosChange?.(nova);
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
			rota: `${baseAtual}/arquivos/${a.id}/download`,
			arquivo: a
		}))
	);
	const visiveis = $derived.by(() => {
		const termo = chave(busca.trim());
		const idPasta = typeof pasta === 'number' ? pasta : null;
		const base =
			noAtual !== null ? [] : itensCaso.filter((i) => (i.arquivo?.id_pasta ?? null) === idPasta);
		const filtrados = termo ? base.filter((i) => chave(i.nome).includes(termo)) : base;
		return ordenar(filtrados, ordem, crescente);
	});
	const selecionaveis = $derived(
		editavel ? visiveis.filter((i) => !i.indisponivel || podeGerirAnexos) : []
	);
	const todosMarcados = $derived(
		selecionaveis.length > 0 && selecionaveis.every((i) => selecionados.has(i.id))
	);

	let carregamento = 0;
	$effect(() => {
		if (visivel) {
			const base = baseAtual;
			const no = noAtual;
			const pagina = paginaArvore;
			untrack(() => carregar(base, no, pagina));
		}
	});

	async function carregar(base: string, no: string | null, pagina: number) {
		const rodada = ++carregamento;
		const revisao = revisoes.get(base) ?? 0;
		arvore = null;
		try {
			if (no !== null || (base.startsWith('caso/') && pasta === 'caso')) {
				const dados = await api.get<Arvore>(
					`${base.startsWith('caso/') ? base : baseRaiz}/arvore?no=${encodeURIComponent(no ?? '')}&page=${pagina}`
				);
				if (rodada !== carregamento) return;
				arvore = dados;
			}
			if (no !== null) {
				pastas = [];
				return;
			}
			const ps = (await api.get<{ pastas: PastaCaso[] }>(`${base}/pastas`)).pastas ?? [];
			const as =
				base === baseRaiz && !arvoreInicial
					? (cache[base] ?? arquivos)
					: (await api.get<{ arquivos: ArquivoCaso[] }>(`${base}/arquivos`)).arquivos;
			if (rodada !== carregamento) return;
			if (revisao !== (revisoes.get(base) ?? 0)) {
				// Não apague o upload confirmado com uma fotografia antiga.
				// Busque novamente para incluir também arquivos preexistentes.
				void carregar(base, no, pagina);
				return;
			}
			pastas = ps;
			cache[base] = as;
			pastasCarregadas = true;
			basePastas = base;
		} catch (err) {
			if (rodada === carregamento) toast.error(mensagemDeErro(err, 'Erro ao carregar arquivos'));
		}
	}

	async function carregarPastas() {
		pastas = (await api.get<{ pastas: PastaCaso[] }>(`${baseAtual}/pastas`)).pastas ?? [];
	}

	function caminhoDaPasta(id: number, prefixo = prefixoDono): Segmento[] {
		const segmentos: Segmento[] = [];
		const vistos = new Set<number>();
		let atual: number | null = id;
		while (atual !== null) {
			if (vistos.has(atual) || segmentos.length >= 5) return prefixo.length ? prefixo : [raiz];
			vistos.add(atual);
			const item = pastas.find((p) => p.id === atual);
			if (!item) return prefixo.length ? prefixo : [raiz];
			segmentos.unshift({ tipo: 'pasta', id: item.id, rotulo: item.nome });
			atual = item.id_pasta_pai ?? null;
		}
		return [...(prefixo.length ? prefixo : [raiz]), ...segmentos];
	}

	$effect(() => {
		const valor = new URL((page.shallow?.url ?? page.url).href).searchParams.get('caminho');
		let destino: unknown = null;
		try {
			destino = valor ? JSON.parse(valor) : null;
		} catch {
			/* Link inválido: raiz. */
		}
		if (
			Array.isArray(destino) &&
			destino.length <= 10 &&
			destino.every(
				(s) =>
					s &&
					['dono', 'no', 'pasta'].includes(s.tipo) &&
					typeof s.rotulo === 'string' &&
					(!s.base || /^(caso|evento|processos|orientacao_juridica|atendido)\/\d+$/.test(s.base))
			)
		) {
			const lido: Segmento[] = [raiz, ...destino];
			const dono = lido.findLastIndex((s) => s.tipo === 'dono');
			const ultima = lido.at(-1);
			caminho =
				ultima?.tipo === 'pasta' && basePastas === lido[dono]?.base
					? caminhoDaPasta(Number(ultima.id), lido.slice(0, dono + 1))
					: lido;
		} else if (typeof destino === 'number' && pastasCarregadas)
			caminho = caminhoDaPasta(destino, [raiz]);
		else caminho = [raiz];
		busca = '';
		selecionados.clear();
	});

	function navegar(segmentos: Segmento[]) {
		const url = new URL((page.shallow?.url ?? page.url).href);
		if (segmentos.length <= 1) url.searchParams.delete('caminho');
		else url.searchParams.set('caminho', JSON.stringify(segmentos.slice(1)));
		paginaArvore = 1;
		void goto(url, { state: page.state, shallow: true, reset: false });
	}
	function abrirPasta(destino: 'caso' | number) {
		navegar(
			destino === 'caso' ? (prefixoDono.length ? prefixoDono : [raiz]) : caminhoDaPasta(destino)
		);
	}
	function abrirNo(no: NoArvore) {
		const atual = caminho.length ? caminho : [raiz];
		if (no.dono) {
			const prefixo =
				({ processo: 'processos', orientacao: 'orientacao_juridica' } as Record<string, string>)[
					no.dono.tipo
				] ?? no.dono.tipo;
			navegar([
				...atual,
				{
					tipo: 'dono',
					id: no.dono.id,
					rotulo: no.rotulo,
					base: `${prefixo}/${no.dono.id}`,
					pode_enviar: no.pode_enviar,
					pode_gerir: no.pode_gerir
				}
			]);
		} else navegar([...atual, { tipo: 'no', id: no.chave, chave: no.chave, rotulo: no.rotulo }]);
	}

	const pastasVisiveis = $derived(
		pastasOrdenadas.filter(
			(p) => (p.id_pasta_pai ?? null) === (typeof pasta === 'number' ? pasta : null)
		)
	);
	function rotuloPasta(p: PastaCaso) {
		return caminhoDaPasta(p.id)
			.map((s) => s.rotulo)
			.join(' / ');
	}
	function descendente(id: number, ancestral: number): boolean {
		return caminhoDaPasta(id).some((s) => s.tipo === 'pasta' && s.id === ancestral);
	}
	async function moverPasta(destino: number | null) {
		if (!movendoPasta) return;
		try {
			await api.patch(`${baseAtual}/pastas/${movendoPasta.id}`, { id_pasta_pai: destino });
			movendoPasta = null;
			await carregarPastas();
			toast.success('Pasta movida');
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Erro ao mover a pasta'));
		}
	}

	function arquivosNaPasta(id: number) {
		const descendentes = new Set([id]);
		const pendentes = [id];
		for (const pai of pendentes) {
			for (const pasta of pastas) {
				if (pasta.id_pasta_pai === pai && !descendentes.has(pasta.id)) {
					descendentes.add(pasta.id);
					pendentes.push(pasta.id);
				}
			}
		}
		return lista.filter((a) => a.id_pasta != null && descendentes.has(a.id_pasta)).length;
	}

	async function salvarPasta(e: SubmitEvent) {
		e.preventDefault();
		if (!editandoPasta) return;
		salvandoPasta = true;
		const { id, nome } = editandoPasta;
		try {
			if (id === null) {
				const nova = await api.post<PastaCaso>(`${baseAtual}/pastas`, {
					nome,
					id_pasta_pai: typeof pasta === 'number' ? pasta : null
				});
				pastas = [...pastas, nova];
				toast.success('Pasta criada');
			} else {
				const salva = await api.patch<PastaCaso>(`${baseAtual}/pastas/${id}`, { nome });
				pastas = pastas.map((p) => (p.id === id ? salva : p));
				toast.success('Pasta renomeada');
			}
			editandoPasta = null;
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Erro ao salvar a pasta'));
		} finally {
			salvandoPasta = false;
		}
	}

	async function excluirPasta(p: PastaCaso) {
		// Pasta com arquivo não se exclui: o servidor recusa e a mensagem explica.
		try {
			await api.delete(`${baseAtual}/pastas/${p.id}`);
			await carregarPastas();
			if (pasta === p.id) abrirPasta('caso');
			toast.success('Pasta excluída');
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Erro ao excluir a pasta'));
		}
	}

	const destinosMover = $derived(
		[
			{ id: null as number | null, nome: 'Raiz dos arquivos' },
			...pastasOrdenadas.map((p) => ({ id: p.id as number | null, nome: rotuloPasta(p) }))
		].filter((d) => d.id !== (typeof pasta === 'number' ? pasta : null))
	);

	async function mover(destino: number | null, ids = movendo) {
		movendo = null;
		if (!ids?.length) return;
		let novos = lista;
		let falhas = 0;
		for (const id of ids) {
			try {
				const atualizado = await api.patch<ArquivoCaso>(`${baseAtual}/arquivos/${id}`, {
					id_pasta: destino
				});
				novos = novos.map((a) => (a.id === id ? atualizado : a));
			} catch {
				falhas++;
			}
		}
		atualizar(novos);
		selecionados.clear();
		const movidos = ids.length - falhas;
		if (movidos) toast.success(movidos === 1 ? 'Arquivo movido' : `${movidos} arquivos movidos`);
		if (falhas)
			toast.error(
				`${falhas} ${falhas === 1 ? 'arquivo não foi movido' : 'arquivos não foram movidos'} (sem permissão ou erro)`
			);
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
			`${baseAtual}/arquivos/zip?ids=${[...selecionados].join(',')}`,
			`${baseAtual.replace('/', '-')}-arquivos.zip`
		);
	}

	// --- envio ---------------------------------------------------------------

	let proximoEnvio = 0;
	let processando = false;

	function enfileirar(files: File[], destino = typeof pasta === 'number' ? pasta : null) {
		if (!podeEnviar || files.length === 0) return;
		for (const file of files) {
			const erro = motivoRecusa(file);
			fila.push({
				id: ++proximoEnvio,
				file,
				progresso: 0,
				pasta: destino,
				base: baseAtual,
				destino: caminho.map((s) => s.rotulo).join(' / '),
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
				if (atual.pasta !== null) dados.append('id_pasta', String(atual.pasta));
				try {
					const novo = await enviarComProgresso<ArquivoCaso>(
						`${atual.base}/arquivos`,
						dados,
						(p) => {
							atual.progresso = p;
							if (p >= 1) atual.estado = 'verificando';
						},
						controle.signal
					);
					atual.estado = 'feito';
					enviados++;
					atualizar(
						[...(cache[atual.base] ?? (atual.base === baseRaiz ? arquivos : [])), novo],
						atual.base
					);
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
		if (envio.estado === 'enviando' || envio.estado === 'verificando') envio.cancelar?.();
		else envio.estado = 'cancelado';
	}

	function aoSoltar(e: DragEvent) {
		e.preventDefault();
		arrastando = 0;
		if (!editavel) return;
		enfileirar(Array.from(e.dataTransfer?.files ?? []));
	}

	function aceitaArraste(e: DragEvent) {
		return podeEnviar && editavel && Boolean(e.dataTransfer?.types.includes('Files'));
	}

	// Arrastar para uma pasta: arquivos do computador são enviados para ela;
	// arquivos do caso (tipo próprio no dataTransfer) são movidos.
	const TIPO_ARRASTE = 'application/x-gl-arquivos-caso';
	let pastaAlvo = $state<number | null>(null);

	function iniciarArraste(e: DragEvent, item: Item) {
		if (!item.arquivo || !podeRenomear(item.arquivo) || !e.dataTransfer) return;
		const ids = selecionados.has(item.id) ? [...selecionados] : [item.id];
		e.dataTransfer.setData(TIPO_ARRASTE, JSON.stringify(ids));
		e.dataTransfer.effectAllowed = 'move';
	}

	function aceitaNaPasta(e: DragEvent) {
		const tipos = e.dataTransfer?.types ?? [];
		return (podeEnviar && tipos.includes('Files')) || (!bloqueado && tipos.includes(TIPO_ARRASTE));
	}

	function sobrePasta(e: DragEvent, id: number) {
		if (!aceitaNaPasta(e)) return;
		e.preventDefault();
		pastaAlvo = id;
	}

	function saiuDaPasta(e: DragEvent, id: number) {
		const dentro = (e.currentTarget as HTMLElement).contains(e.relatedTarget as Node | null);
		if (!dentro && pastaAlvo === id) pastaAlvo = null;
	}

	function soltarNaPasta(e: DragEvent, id: number) {
		e.preventDefault();
		e.stopPropagation();
		pastaAlvo = null;
		arrastando = 0;
		const internos = e.dataTransfer?.getData(TIPO_ARRASTE);
		if (internos) mover(id, JSON.parse(internos) as number[]);
		else enfileirar(Array.from(e.dataTransfer?.files ?? []), id);
	}

	// --- substituir, renomear, excluir ---------------------------------------

	function substituir(id: number) {
		if (verificandoSubstituto) return;
		substituindo = id;
		replaceInput?.click();
	}

	async function aoEscolherSubstituto() {
		const file = replaceInput.files?.[0];
		// O File já foi capturado; libere a mesma seleção em qualquer saída.
		replaceInput.value = '';
		const id = substituindo;
		if (!file || id === null) return;
		const erro = motivoRecusa(file);
		if (erro) {
			substituindo = null;
			return toast.error(erro);
		}
		const dados = new FormData();
		dados.append('arquivo', file);
		try {
			verificandoSubstituto = true;
			const atualizado = await api.put<ArquivoCaso>(`${baseAtual}/arquivos/${id}`, dados);
			atualizar(lista.map((a) => (a.id === id ? atualizado : a)));
			toast.success('Arquivo substituído');
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Erro ao substituir arquivo'));
		} finally {
			verificandoSubstituto = false;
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
				`${baseAtual}/arquivos/${renomeando.arquivo.id}`,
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
				await api.delete(`${baseAtual}/arquivos/${id}`);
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
		// Mover segue a regra de renomear (servidor confere de novo).
		if (a && podeRenomear(a) && destinosMover.length)
			lista.push({ rotulo: 'Mover para…', icone: FolderInput, fazer: () => (movendo = [a.id]) });
		if (
			a &&
			!bloqueado &&
			(podeGerirAnexos || (baseAtual.startsWith('evento/') && podeRenomear(a)))
		) {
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
		} else if (e.key === ' ' && editavel) {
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
				{pasta === 'caso' && pastas.length
					? 'Solte aqui ou sobre uma pasta'
					: 'Solte os arquivos para enviar'}
			</div>
		{/if}
		<Card.Header class="gap-3">
			<Card.Title>
				<nav class="flex flex-wrap items-center gap-1" aria-label="Caminho dos arquivos">
					{#each caminho as segmento, i (`${segmento.tipo}-${segmento.base ?? segmento.id}`)}
						{#if i === 1 && caminho.length > 3}<span class="sm:hidden" aria-hidden="true">
								…
							</span>{/if}
						<span class={i > 0 && i < caminho.length - 2 ? 'hidden sm:contents' : 'contents'}>
							{#if i > 0}<span aria-hidden="true">/</span>{/if}
							<Button
								variant="ghost"
								size="sm"
								aria-label="{segmento.rotulo}{i === caminho.length - 1
									? ` (${noAtual !== null ? (arvore?.total ?? 0) : typeof pasta === 'number' ? arquivosNaPasta(pasta) : lista.length})`
									: ''}"
								aria-current={i === caminho.length - 1 ? 'page' : undefined}
								onclick={() => navegar(caminho.slice(0, i + 1))}
							>
								{segmento.rotulo}{i === caminho.length - 1
									? ` (${noAtual !== null ? (arvore?.total ?? 0) : typeof pasta === 'number' ? arquivosNaPasta(pasta) : lista.length})`
									: ''}
							</Button>
						</span>
					{/each}
				</nav>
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
				{#if mostraEnviar && permiteGerirPastas && caminho.filter((s) => s.tipo === 'pasta').length < 5}
					<Button
						size="sm"
						variant="outline"
						onclick={() => (editandoPasta = { id: null, nome: '' })}
						{...$soConsulta}
					>
						<FolderPlus class="mr-2 h-4 w-4" /> Nova pasta
					</Button>
				{/if}
				{#if mostraEnviar && editavel}
					<Button size="sm" onclick={() => fileInput?.click()} {...$soConsulta}>
						<Upload class="mr-2 h-4 w-4" /> Enviar
					</Button>
				{/if}
			</div>
		</Card.Header>

		<Card.Content class="space-y-3">
			<p class="text-sm text-muted-foreground">
				Os arquivos são verificados por antivírus antes de serem salvos.
			</p>
			{#if verificandoSubstituto}<p role="status">Verificando antivírus…</p>{/if}
			{#if fila.length}
				<ul class="space-y-2 rounded-md border p-3" aria-label="Envios">
					{#each fila as envio (envio.id)}
						<li class="flex items-center gap-3 text-sm">
							<span class="min-w-0 flex-1 truncate" title={envio.destino}>
								{envio.file.name}<span class="block text-xs text-muted-foreground">
									{envio.destino}
								</span>
							</span>
							{#if envio.estado === 'erro'}
								<span role="alert" class="text-destructive">{envio.erro}</span>
							{:else if envio.estado === 'verificando'}
								<progress class="h-2 w-24 sm:w-40" aria-label="Verificando antivírus"></progress>
								<span role="status">Verificando antivírus…</span>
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

			{#if editavel && !busca}
				{#each pastasVisiveis as p (p.id)}
					{@const quantos = arquivosNaPasta(p.id)}
					<div
						class={[
							'flex w-full items-center gap-1 rounded-lg border pr-1 text-sm transition-colors hover:bg-muted/50',
							pastaAlvo === p.id && 'relative z-20 border-primary bg-primary/10 ring-2 ring-primary'
						]}
						data-pasta={p.nome}
						role="group"
						aria-label={`Pasta ${p.nome}`}
						ondragover={(e) => sobrePasta(e, p.id)}
						ondragleave={(e) => saiuDaPasta(e, p.id)}
						ondrop={(e) => soltarNaPasta(e, p.id)}
					>
						<button
							type="button"
							class="flex min-w-0 flex-1 items-center gap-3 p-3 text-left"
							onclick={() => abrirPasta(p.id)}
						>
							<Folder class="h-5 w-5 shrink-0 text-muted-foreground" />
							<span class="min-w-0 flex-1 wrap-anywhere">{p.nome}</span>
							<span class="shrink-0 text-muted-foreground">
								{quantos === 1 ? '1 arquivo' : `${quantos} arquivos`}
							</span>
						</button>
						{#if permiteGerirPastas && podeGerirAnexos && !bloqueado}
							<DropdownMenu.Root>
								<DropdownMenu.Trigger>
									{#snippet child({ props })}
										<Button
											{...props}
											variant="ghost"
											size="icon"
											class="h-8 w-8 shrink-0"
											aria-label={`Ações da pasta ${p.nome}`}
										>
											<EllipsisVertical class="h-4 w-4" />
										</Button>
									{/snippet}
								</DropdownMenu.Trigger>
								<DropdownMenu.Content align="end">
									<DropdownMenu.Item onSelect={() => (editandoPasta = { id: p.id, nome: p.nome })}>
										<Pencil /> Renomear
									</DropdownMenu.Item>
									<DropdownMenu.Item onSelect={() => (movendoPasta = p)}>
										<FolderInput /> Mover
									</DropdownMenu.Item>
									<DropdownMenu.Item
										variant="destructive"
										disabled={quantos > 0}
										onSelect={() => excluirPasta(p)}
									>
										<Trash2 />
										{quantos > 0 ? 'Excluir (esvazie antes)' : 'Excluir'}
									</DropdownMenu.Item>
								</DropdownMenu.Content>
							</DropdownMenu.Root>
						{/if}
					</div>
				{/each}
			{/if}

			{#if arvore && !busca && pasta === 'caso'}
				{#each arvore.itens as no (no.chave)}
					<button
						type="button"
						class="flex w-full items-center gap-3 rounded-lg border border-dashed p-3 text-left text-sm hover:bg-muted/50"
						onclick={() => abrirNo(no)}
					>
						<Folder class="h-5 w-5 text-muted-foreground" /><span class="flex-1">{no.rotulo}</span>
						<span class="text-muted-foreground">{no.arquivos} arquivo(s)</span>
					</button>
				{/each}
				{#if arvore.total > arvore.per_page}
					<div class="flex gap-2">
						<Button variant="outline" disabled={paginaArvore <= 1} onclick={() => paginaArvore--}>
							Anterior
						</Button>
						<span>Página {paginaArvore}</span><Button
							variant="outline"
							disabled={paginaArvore * arvore.per_page >= arvore.total}
							onclick={() => paginaArvore++}
						>
							Próxima
						</Button>
					</div>
				{/if}
			{/if}

			{#if visiveis.length === 0}
				<div class="py-8 text-center text-sm text-muted-foreground">
					{#if busca}
						Nenhum arquivo encontrado para “{busca}”.
					{:else if noAtual !== null}
						Escolha um item para ver seus arquivos.
					{:else if typeof pasta === 'number'}
						<p>Pasta vazia.</p>
						{#if podeEnviar}<p>Arraste arquivos para cá, use “Enviar” ou “Mover para…”.</p>{/if}
					{:else if pastas.length}
						<p>Nenhum arquivo fora das pastas.</p>
					{:else}
						<p>Nenhum arquivo anexado.</p>
						{#if podeEnviar}<p>Arraste arquivos para cá ou use “Enviar”.</p>{/if}
					{/if}
				</div>
			{:else if visao === 'lista'}
				<div
					bind:this={container}
					class="min-w-0 overflow-x-auto"
					data-testid="rolagem-tabela-arquivos"
				>
					<Table.Root>
						<Table.Header>
							<Table.Row>
								{#if editavel}
									<Table.Head class="w-8">
										<Checkbox
											aria-label="Selecionar todos"
											checked={todosMarcados}
											indeterminate={!todosMarcados && selecionados.size > 0}
											onCheckedChange={(v) => marcarTodos(v === true)}
										/>
									</Table.Head>
								{/if}
								{#each [['nome', 'Nome', ''], ['tipo', 'Tipo', 'hidden sm:table-cell'], ['data', editavel ? 'Enviado' : 'Evento', 'hidden md:table-cell'], ['tamanho', 'Tamanho', 'hidden sm:table-cell']] as [valor, rotulo, classe] (valor)}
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
												draggable={Boolean(item.arquivo && podeRenomear(item.arquivo))}
												ondragstart={(e: DragEvent) => iniciarArraste(e, item)}
												aria-selected={editavel ? selecionados.has(item.id) : undefined}
												class="focus-visible:bg-muted/60 focus-visible:outline-none"
												onkeydown={(e: KeyboardEvent) => teclado(e, item)}
											>
												{#if editavel}
													<Table.Cell>
														<Checkbox
															aria-label={`Selecionar ${item.nome}`}
															checked={selecionados.has(item.id)}
															onCheckedChange={() => alternar(item.id)}
														/>
													</Table.Cell>
												{/if}
												<Table.Cell
													class="w-full max-w-0 min-w-64 whitespace-normal"
													data-testid="nome-arquivo-lista"
												>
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
				{#if editavel && selecionaveis.length}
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
											draggable={Boolean(item.arquivo && podeRenomear(item.arquivo))}
											ondragstart={(e) => iniciarArraste(e, item)}
											role="group"
											aria-label={item.nome}
											class={[
												'relative h-full rounded-lg border p-3 pt-9 transition-colors outline-none hover:bg-muted/40 focus-visible:ring-2 focus-visible:ring-ring',
												selecionados.has(item.id) && 'border-primary bg-primary/5'
											]}
											onkeydown={(e) => teclado(e, item)}
										>
											{#if editavel}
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

			{#if selecionados.size > 0 && editavel}
				<div
					class="sticky bottom-2 z-30 flex flex-wrap items-center gap-2 rounded-lg border bg-background p-2 shadow-md"
					data-testid="barra-selecao"
				>
					<span class="px-1 text-sm font-medium">{selecionados.size} selecionado(s)</span>
					<Button size="sm" variant="outline" onclick={baixarSelecionados}>
						<Download class="mr-1 h-4 w-4" />
						{selecionados.size > 1 ? 'Baixar (.zip)' : 'Baixar'}
					</Button>
					{#if podeAnexar && destinosMover.length}
						<Button
							size="sm"
							variant="outline"
							onclick={() => (movendo = [...selecionados])}
							{...$soConsulta}
						>
							<FolderInput class="mr-1 h-4 w-4" /> Mover
						</Button>
					{/if}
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

<Dialog.Root
	open={editandoPasta !== null}
	onOpenChange={(aberto) => {
		if (!aberto) editandoPasta = null;
	}}
>
	<Dialog.Content class="max-w-md">
		<form onsubmit={salvarPasta} class="space-y-4">
			<Dialog.Header>
				<Dialog.Title>{editandoPasta?.id === null ? 'Nova pasta' : 'Renomear pasta'}</Dialog.Title>
				<Dialog.Description>Organize os arquivos em até cinco níveis de pastas.</Dialog.Description>
			</Dialog.Header>
			{#if editandoPasta}
				<Input
					aria-label="Nome da pasta"
					maxlength={100}
					required
					bind:value={editandoPasta.nome}
					{@attach (el: HTMLInputElement) => el.select()}
				/>
			{/if}
			<Dialog.Footer>
				<Button type="button" variant="outline" onclick={() => (editandoPasta = null)}>
					Cancelar
				</Button>
				<Button type="submit" disabled={salvandoPasta || !editandoPasta?.nome.trim()}>
					{salvandoPasta ? 'Salvando…' : editandoPasta?.id === null ? 'Criar' : 'Salvar'}
				</Button>
			</Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>

<Dialog.Root
	open={movendo !== null}
	onOpenChange={(aberto) => {
		if (!aberto) movendo = null;
	}}
>
	<Dialog.Content class="max-w-md">
		<Dialog.Header>
			<Dialog.Title>
				{movendo?.length === 1 ? 'Mover arquivo para…' : `Mover ${movendo?.length} arquivos para…`}
			</Dialog.Title>
		</Dialog.Header>
		<ul class="space-y-1" aria-label="Destinos">
			{#each destinosMover as d (d.id ?? 'raiz')}
				<li>
					<button
						type="button"
						class="flex w-full items-center gap-3 rounded-md border p-2 text-left text-sm hover:bg-muted/50"
						onclick={() => mover(d.id)}
					>
						<Folder class="h-4 w-4 shrink-0 text-muted-foreground" />
						<span class="wrap-anywhere">{d.nome}</span>
					</button>
				</li>
			{/each}
		</ul>
	</Dialog.Content>
</Dialog.Root>

<Dialog.Root
	open={movendoPasta !== null}
	onOpenChange={(aberto) => {
		if (!aberto) movendoPasta = null;
	}}
>
	<Dialog.Content class="max-w-md">
		<Dialog.Header><Dialog.Title>Mover pasta para…</Dialog.Title></Dialog.Header>
		<Button variant="outline" onclick={() => moverPasta(null)}>Raiz dos arquivos</Button>
		{#each pastasOrdenadas.filter((p) => movendoPasta && !descendente(p.id, movendoPasta.id)) as p (p.id)}
			<Button variant="outline" onclick={() => moverPasta(p.id)}>{rotuloPasta(p)}</Button>
		{/each}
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
					“{itensCaso.find((i) => i.id === excluir?.[0])?.nome}” será apagado. Não há como desfazer.
				{:else}
					Os arquivos selecionados serão apagados. Não há como desfazer.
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
