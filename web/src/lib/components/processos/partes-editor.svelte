<script lang="ts" module>
	import type { LadoParte, ParteNovaInput, PoloParte, TipoParte } from '#lib/types/index.ts';

	/** Parte escolhida no formulário do processo (com ou sem caso). */
	export type ParteEditavel = {
		/** Nulo para atendido que ainda não é parte e para parte nova: a API cria ao salvar. */
		id_parte: number | null;
		id_atendido: number | null;
		nome: string;
		tipo: TipoParte;
		polo: PoloParte | null;
		lado: LadoParte | null;
		sem_triagem?: boolean;
		/** CPF/CNPJ do cadastro: inclui atendido de outra unidade achado pelo documento. */
		documento?: string;
		/** Parte sem atendido ainda não gravada: nasce na transação do processo. */
		nova?: ParteNovaInput;
	};

	export function chaveParte(p: ParteEditavel): string {
		if (p.nova) return `n${p.nova.cpf ?? p.nova.cnpj ?? ''}:${p.nova.nome}`;
		return p.id_parte !== null ? `p${p.id_parte}` : `a${p.id_atendido}`;
	}

	/** Corpo de `partes` para a API; erro de validação quando falta algo. */
	export function partesParaApi(partes: ParteEditavel[]) {
		if (partes.length === 0) return { erro: 'Informe pelo menos uma parte do processo' };
		const semLado = partes.find((p) => !p.lado);
		if (semLado) return { erro: `Escolha o lado de ${semLado.nome}` };
		return {
			partes: partes.map((p) => ({
				...(p.nova
					? { nova: p.nova }
					: p.id_parte !== null
						? { id_parte: p.id_parte }
						: { id_atendido: p.id_atendido, documento: p.documento }),
				polo: p.polo,
				lado: p.lado as LadoParte
			}))
		};
	}
</script>

<script lang="ts">
	import { siglaNpj } from '#lib/utils/npj.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import { Badge } from '#lib/components/ui/badge/index.ts';
	import { Input } from '#lib/components/ui/input/index.ts';
	import * as Dialog from '#lib/components/ui/dialog/index.ts';
	import * as Select from '#lib/components/ui/select/index.ts';
	import { api } from '#lib/api-client.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { toast } from 'svelte-sonner';
	import { validateCPF } from '#lib/utils/cpf-validator.ts';
	import {
		ApiException,
		LADO_PARTE_LABEL,
		POLO_PARTE_LABEL,
		TIPO_PARTE_LABEL,
		type ParteCandidata,
		type ParteConferida
	} from '#lib/types/index.ts';
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import UserPlus from '@lucide/svelte/icons/user-plus';
	import Search from '@lucide/svelte/icons/search';

	let { partes = $bindable([]) }: { partes?: ParteEditavel[] } = $props();

	const POLOS = Object.entries(POLO_PARTE_LABEL) as [PoloParte, string][];
	const LADOS = Object.entries(LADO_PARTE_LABEL) as [LadoParte, string][];
	const TIPOS = Object.entries(TIPO_PARTE_LABEL) as [TipoParte, string][];

	function incluir(
		c: ParteCandidata,
		lado: LadoParte | null = null,
		documento?: string,
		pendente?: ParteNovaInput
	) {
		const nova: ParteEditavel = {
			nova: pendente,
			documento,
			id_parte: c.id_parte,
			id_atendido: c.id_atendido,
			nome: c.nome,
			tipo: c.tipo,
			polo: null,
			lado,
			sem_triagem: c.sem_triagem
		};
		const ja = partes.some(
			(p) =>
				chaveParte(p) === chaveParte(nova) ||
				(nova.id_parte !== null && p.id_parte === nova.id_parte) ||
				(nova.id_atendido !== null && p.id_atendido === nova.id_atendido) ||
				(documento !== undefined && documentoDe(p) === documento)
		);
		if (ja) {
			toast.info(`${c.nome} já está entre as partes`);
			return false;
		}
		partes = [...partes, nova];
		return true;
	}

	function documentoDe(p: ParteEditavel): string | undefined {
		return p.nova ? (p.nova.cpf ?? p.nova.cnpj ?? undefined) : p.documento;
	}

	function remover(chave: string) {
		partes = partes.filter((p) => chaveParte(p) !== chave);
	}

	// --- busca no catálogo (partes e atendidos) ---
	let termo = $state('');
	let candidatas = $state<ParteCandidata[]>([]);
	let buscando = $state(false);
	let espera: ReturnType<typeof setTimeout> | undefined;

	async function procurar(q: string): Promise<ParteCandidata[]> {
		if (q.trim().length < 2) return [];
		return api.get<ParteCandidata[]>(`partes?q=${encodeURIComponent(q.trim())}`);
	}

	function aoDigitar() {
		clearTimeout(espera);
		espera = setTimeout(async () => {
			buscando = true;
			try {
				candidatas = await procurar(termo);
			} catch (err) {
				toast.error(mensagemDeErro(err, 'Não foi possível buscar as partes.'));
			} finally {
				buscando = false;
			}
		}, 300);
	}

	function escolher(c: ParteCandidata) {
		incluir(c);
		termo = '';
		candidatas = [];
	}

	// --- cadastro de parte sem atendido ---
	let aberto = $state(false);
	let enviando = $state(false);
	let nova = $state({
		tipo: 'fisica' as TipoParte,
		nome: '',
		cpf: '',
		cnpj: '',
		obs: '',
		lado: 'adversario' as LadoParte
	});
	let parecidas = $state<ParteCandidata[]>([]);
	let conflito = $state<{ id_atendido: number; nome: string; unidade: string }[]>([]);

	function abrirCadastro() {
		nova = { tipo: 'fisica', nome: termo.trim(), cpf: '', cnpj: '', obs: '', lado: 'adversario' };
		parecidas = [];
		conflito = [];
		aberto = true;
	}

	async function conferirNome() {
		try {
			parecidas = await procurar(nova.nome);
		} catch {
			parecidas = [];
		}
	}

	function usarExistente(c: ParteCandidata) {
		incluir(c, nova.lado);
		aberto = false;
	}

	async function cadastrar(event: SubmitEvent) {
		event.preventDefault();
		if (!nova.nome.trim()) {
			toast.error('Informe o nome da parte');
			return;
		}
		if (nova.cpf && !validateCPF(nova.cpf)) {
			toast.error('CPF inválido');
			return;
		}
		if (nova.cpf && nova.cnpj) {
			toast.error('Informe CPF ou CNPJ, não os dois');
			return;
		}
		enviando = true;
		try {
			// Só consulta: nada é gravado até salvar o processo. Documento com dono
			// (parte ou atendido) reaproveita o cadastro existente.
			const dados = {
				tipo: nova.tipo,
				nome: nova.nome.trim(),
				cpf: nova.cpf.replace(/\D/g, '') || null,
				cnpj: nova.cnpj.replace(/\D/g, '') || null,
				obs: nova.obs.trim() || null
			};
			const { candidata, aviso } = await api.post<ParteConferida>('partes/conferir', {
				...dados,
				lado: nova.lado
			});
			const documento = documentoDigitado();
			const incluida = candidata
				? incluir(candidata, nova.lado, documento)
				: incluir(
						{
							id_parte: null,
							id_atendido: null,
							nome: dados.nome,
							tipo: dados.tipo,
							sem_triagem: false
						},
						nova.lado,
						documento,
						dados
					);
			if (incluida) {
				if (aviso) toast.warning(aviso.mensagem, { duration: 10000 });
				else toast.success('Parte incluída. Ela será cadastrada ao salvar o processo.');
			}
			aberto = false;
		} catch (err) {
			// 409: mais de um atendido com o documento; o usuário escolhe.
			const candidatos = err instanceof ApiException ? err.details?.candidatos : undefined;
			if (Array.isArray(candidatos)) conflito = candidatos;
			toast.error(mensagemDeErro(err, 'Não foi possível cadastrar a parte.'));
		} finally {
			enviando = false;
		}
	}

	function documentoDigitado(): string | undefined {
		return (nova.cpf || nova.cnpj).replace(/\D/g, '') || undefined;
	}

	function usarAtendido(a: { id_atendido: number; nome: string }) {
		incluir(
			{
				id_parte: null,
				id_atendido: a.id_atendido,
				nome: a.nome,
				tipo: nova.tipo,
				sem_triagem: false
			},
			nova.lado,
			documentoDigitado()
		);
		aberto = false;
	}
</script>

<div class="space-y-4 rounded-lg border bg-card p-6">
	<div>
		<h2 class="text-lg font-semibold">Partes</h2>
		<p class="text-sm text-muted-foreground">
			Pelo menos uma parte, cada uma com o lado: representada por {siglaNpj()}, adversária ou
			interessada. O polo processual é opcional.
		</p>
	</div>

	<div class="flex flex-wrap items-start gap-2">
		<div class="relative min-w-0 flex-1 basis-64">
			<Search class="absolute top-2.5 left-2.5 h-4 w-4 text-muted-foreground" />
			<Input
				class="pl-8"
				placeholder="Buscar parte ou atendido pelo nome"
				aria-label="Buscar parte ou atendido pelo nome"
				bind:value={termo}
				oninput={aoDigitar}
			/>
			{#if termo.trim().length >= 2 && (candidatas.length > 0 || !buscando)}
				<ul
					class="absolute z-20 mt-1 max-h-72 w-full overflow-y-auto rounded-md border bg-popover shadow-md"
				>
					{#each candidatas as c (c.id_parte ?? `a${c.id_atendido}`)}
						<li>
							<button
								type="button"
								class="flex w-full flex-wrap items-center gap-2 px-3 py-2 text-left text-sm hover:bg-accent"
								onclick={() => escolher(c)}
							>
								<span class="font-medium">{c.nome}</span>
								{#if c.id_atendido}
									<Badge variant="outline">Atendido</Badge>
								{:else}
									<Badge variant="secondary">{TIPO_PARTE_LABEL[c.tipo]}</Badge>
								{/if}
								{#if c.unidade}
									<span class="text-xs text-muted-foreground">{c.unidade}</span>
								{/if}
								{#if c.sem_triagem}
									<Badge variant="secondary">Sem triagem</Badge>
								{/if}
							</button>
						</li>
					{:else}
						<li class="px-3 py-2 text-sm text-muted-foreground">Nenhuma parte encontrada.</li>
					{/each}
				</ul>
			{/if}
		</div>
		<Button type="button" variant="outline" onclick={abrirCadastro}>
			<UserPlus class="mr-2 h-4 w-4" />
			Cadastrar parte
		</Button>
	</div>

	{#if partes.length === 0}
		<p class="text-sm text-muted-foreground">Nenhuma parte escolhida.</p>
	{:else}
		<ul class="divide-y rounded-md border">
			{#each partes as parte (chaveParte(parte))}
				<li class="flex flex-wrap items-center gap-3 p-3">
					<span class="min-w-0 flex-1 font-medium">
						{parte.nome}
						{#if parte.id_atendido}
							<Badge variant="outline" class="ml-2">Atendido</Badge>
						{/if}
						{#if parte.nova}
							<Badge variant="secondary" class="ml-2" title="Cadastrada ao salvar o processo">
								Nova
							</Badge>
						{/if}
						{#if parte.sem_triagem}
							<Badge variant="secondary" class="ml-2">Sem triagem</Badge>
						{/if}
					</span>
					<Select.Root
						type="single"
						value={parte.lado ?? ''}
						onValueChange={(v) => (parte.lado = (v || null) as LadoParte | null)}
					>
						<Select.Trigger
							class="w-[160px] {parte.lado ? '' : 'border-destructive'}"
							aria-label="Lado de {parte.nome}"
						>
							{parte.lado ? LADO_PARTE_LABEL[parte.lado] : 'Lado (obrigatório)'}
						</Select.Trigger>
						<Select.Content>
							{#each LADOS as [valor, rotulo] (valor)}
								<Select.Item value={valor}>{rotulo}</Select.Item>
							{/each}
						</Select.Content>
					</Select.Root>
					<Select.Root
						type="single"
						value={parte.polo ?? ''}
						onValueChange={(v) => (parte.polo = (v || null) as PoloParte | null)}
					>
						<Select.Trigger class="w-[150px]" aria-label="Polo de {parte.nome}">
							{parte.polo ? POLO_PARTE_LABEL[parte.polo] : 'Polo (opcional)'}
						</Select.Trigger>
						<Select.Content>
							<Select.Item value="">Sem polo</Select.Item>
							{#each POLOS as [valor, rotulo] (valor)}
								<Select.Item value={valor}>{rotulo}</Select.Item>
							{/each}
						</Select.Content>
					</Select.Root>
					<Button
						type="button"
						variant="ghost"
						size="icon"
						title="Remover parte"
						aria-label="Remover {parte.nome}"
						onclick={() => remover(chaveParte(parte))}
					>
						<Trash2 class="h-4 w-4" />
					</Button>
				</li>
			{/each}
		</ul>
	{/if}
</div>

<Dialog.Root bind:open={aberto}>
	<Dialog.Content class="sm:max-w-lg">
		<Dialog.Header>
			<Dialog.Title>Cadastrar parte</Dialog.Title>
			<Dialog.Description>
				Parte que não é atendida por {siglaNpj()} (adversário, órgão público, empresa). Não vira atendido.
				Se o CPF ou CNPJ for de um atendido ou de outra parte, o cadastro existente é usado. A parte nova
				só é gravada ao salvar o processo.
			</Dialog.Description>
		</Dialog.Header>
		<form class="space-y-4" onsubmit={cadastrar}>
			<div class="grid gap-4 sm:grid-cols-2">
				<div>
					<span class="mb-1 block text-sm font-medium">Tipo</span>
					<Select.Root type="single" bind:value={nova.tipo}>
						<Select.Trigger class="w-full" aria-label="Tipo da parte">
							{TIPO_PARTE_LABEL[nova.tipo]}
						</Select.Trigger>
						<Select.Content>
							{#each TIPOS as [valor, rotulo] (valor)}
								<Select.Item value={valor}>{rotulo}</Select.Item>
							{/each}
						</Select.Content>
					</Select.Root>
				</div>
				<div>
					<span class="mb-1 block text-sm font-medium">Lado neste processo</span>
					<Select.Root type="single" bind:value={nova.lado}>
						<Select.Trigger class="w-full" aria-label="Lado neste processo">
							{LADO_PARTE_LABEL[nova.lado]}
						</Select.Trigger>
						<Select.Content>
							{#each LADOS as [valor, rotulo] (valor)}
								<Select.Item value={valor}>{rotulo}</Select.Item>
							{/each}
						</Select.Content>
					</Select.Root>
				</div>
			</div>
			<div>
				<label for="parte-nome" class="mb-1 block text-sm font-medium">Nome</label>
				<Input
					id="parte-nome"
					bind:value={nova.nome}
					maxlength={150}
					required
					onblur={conferirNome}
				/>
			</div>
			{#if parecidas.length > 0}
				<div class="rounded-md border border-dashed p-3 text-sm">
					<p class="mb-2 text-muted-foreground">Já cadastradas com nome parecido:</p>
					<ul class="space-y-1">
						{#each parecidas as c (c.id_parte ?? `a${c.id_atendido}`)}
							<li class="flex items-center justify-between gap-2">
								<span>
									{c.nome}
									{#if c.id_atendido}<Badge variant="outline" class="ml-1">Atendido</Badge>{/if}
								</span>
								<Button type="button" size="sm" variant="ghost" onclick={() => usarExistente(c)}>
									Usar esta
								</Button>
							</li>
						{/each}
					</ul>
				</div>
			{/if}
			<div class="grid gap-4 sm:grid-cols-2">
				<div>
					<label for="parte-cpf" class="mb-1 block text-sm font-medium">CPF</label>
					<Input id="parte-cpf" bind:value={nova.cpf} placeholder="Opcional" />
				</div>
				<div>
					<label for="parte-cnpj" class="mb-1 block text-sm font-medium">CNPJ</label>
					<Input id="parte-cnpj" bind:value={nova.cnpj} placeholder="Opcional" />
				</div>
			</div>
			{#if conflito.length > 0}
				<div class="rounded-md border border-destructive p-3 text-sm">
					<p class="mb-2">Mais de um atendido tem este documento. Escolha qual é a parte:</p>
					<ul class="space-y-1">
						{#each conflito as a (a.id_atendido)}
							<li class="flex items-center justify-between gap-2">
								<span>{a.nome} ({a.unidade})</span>
								<Button type="button" size="sm" variant="ghost" onclick={() => usarAtendido(a)}>
									Usar este
								</Button>
							</li>
						{/each}
					</ul>
				</div>
			{/if}
			<div>
				<label for="parte-obs" class="mb-1 block text-sm font-medium">Observações</label>
				<Input id="parte-obs" bind:value={nova.obs} placeholder="Opcional" />
			</div>
			<Dialog.Footer>
				<Button type="button" variant="outline" onclick={() => (aberto = false)}>Cancelar</Button>
				<Button type="submit" disabled={enviando}>Incluir</Button>
			</Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>
