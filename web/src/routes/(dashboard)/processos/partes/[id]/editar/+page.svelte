<script lang="ts">
	import * as AlertDialog from '#lib/components/ui/alert-dialog/index.ts';
	import * as Card from '#lib/components/ui/card/index.ts';
	import * as Select from '#lib/components/ui/select/index.ts';
	import BotaoVoltar from '#lib/components/botao-voltar.svelte';
	import { Button } from '#lib/components/ui/button/index.ts';
	import { Input } from '#lib/components/ui/input/index.ts';
	import { api } from '#lib/api-client.ts';
	import { aposSalvar, telaAnterior } from '#lib/navegacao.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { toast } from 'svelte-sonner';
	import {
		PROCESSO_PAPEIS_SEM_CASO,
		TIPO_PARTE_LABEL,
		type AvisoParte,
		type Parte,
		type ParteCandidata,
		type TipoParte
	} from '#lib/types/index.ts';
	import type { PageProps } from './$types';

	// Edição da parte (docs/plano-partes-processo.md, §3.2), em página como a do
	// atendido. Na parte que é atendido, nome e documentos vão para o cadastro dele.
	let { data }: PageProps = $props();
	const parte = $derived(data.parte);
	const me = $derived(data.me);
	const ficha = $derived(`/processos/partes/${parte.id}`);
	const admin = $derived(me.urole === 'admin');
	// Ligar parte avulsa a um atendido (plano-tela-partes, P5): só quem vê a unidade toda.
	const podeLigar = $derived(PROCESSO_PAPEIS_SEM_CASO.includes(me.urole));
	const TIPOS = Object.entries(TIPO_PARTE_LABEL) as [TipoParte, string][];

	function inicial(p: Parte) {
		return { tipo: p.tipo, nome: p.nome, cpf: p.cpf ?? '', cnpj: p.cnpj ?? '', obs: p.obs ?? '' };
	}
	// svelte-ignore state_referenced_locally
	let form = $state(inicial(data.parte));
	let salvando = $state(false);

	// Pessoa física tem CPF; jurídica e órgão público, CNPJ. O outro campo só
	// aparece se já vier preenchido (cadastro antigo), para poder ser apagado.
	const fisica = $derived(form.tipo === 'fisica');
	const mostraCpf = $derived(fisica || !!form.cpf.trim());
	const mostraCnpj = $derived(!fisica || !!form.cnpj.trim());
	const espacos = (v: string) => v.trim().replace(/\s+/g, ' ');
	const conflito = $derived(
		form.cpf.trim() && form.cnpj.trim()
			? 'Informe CPF ou CNPJ, não os dois.'
			: fisica && form.cnpj.trim()
				? 'Pessoa física não tem CNPJ: apague o CNPJ.'
				: !fisica && form.cpf.trim()
					? 'Pessoa jurídica ou órgão público não tem CPF: apague o CPF.'
					: ''
	);
	// Cadastro antigo em conflito só trava o Salvar quando tipo ou documento mudam;
	// editar nome ou observações continua possível (o servidor faz o mesmo).
	const mudouDocumento = $derived(
		form.tipo !== parte.tipo ||
			(espacos(form.cpf) || null) !== (parte.cpf || null) ||
			(espacos(form.cnpj) || null) !== (parte.cnpj || null)
	);
	const erroDocumento = $derived(mudouDocumento ? conflito : '');

	async function salvar(event: SubmitEvent) {
		event.preventDefault();
		if (erroDocumento) return;
		salvando = true;
		try {
			// Só o que mudou: ausente fica como está (CPF legado inválido segue editável).
			const atual = {
				tipo: form.tipo,
				nome: espacos(form.nome),
				cpf: espacos(form.cpf) || null,
				cnpj: espacos(form.cnpj) || null,
				obs: form.obs.trim() || null
			};
			const corpo = Object.fromEntries(
				Object.entries(atual).filter(([k, v]) => v !== parte[k as keyof Parte])
			);
			const { aviso } = await api.put<{ aviso: AvisoParte | null }>(`partes/${parte.id}`, corpo);
			if (aviso) toast.warning(aviso.mensagem, { duration: 10000 });
			else toast.success('Parte atualizada');
			await aposSalvar(telaAnterior() ?? ficha);
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível salvar a parte.'));
		} finally {
			salvando = false;
		}
	}

	let buscaAtendido = $state('');
	let atendidos = $state<ParteCandidata[]>([]);
	let ligarA = $state<ParteCandidata | null>(null);
	let ligando = $state(false);

	async function procurarAtendidos() {
		const q = buscaAtendido.trim();
		if (q.length < 2) {
			atendidos = [];
			return;
		}
		try {
			const lista = await api.get<ParteCandidata[]>(`partes?q=${encodeURIComponent(q)}`);
			// Atendido que já é parte não pode ser ligado (seria juntar duas partes).
			atendidos = lista.filter((c) => c.id_atendido !== null && c.id_parte === null);
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível buscar atendidos.'));
		}
	}

	async function ligar() {
		if (!ligarA) return;
		ligando = true;
		try {
			await api.post(`partes/${parte.id}/ligar`, { id_atendido: ligarA.id_atendido });
			toast.success('Parte ligada ao atendido');
			ligarA = null;
			await aposSalvar(ficha);
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível ligar a parte.'));
		} finally {
			ligando = false;
		}
	}

	let confirmarDesvinculo = $state(false);
	let desvinculando = $state(false);

	async function desvincular() {
		desvinculando = true;
		try {
			await api.post(`partes/${parte.id}/desvincular`, {});
			toast.success('Parte desvinculada do atendido');
			confirmarDesvinculo = false;
			await aposSalvar(ficha);
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível desvincular a parte.'));
		} finally {
			desvinculando = false;
		}
	}
</script>

<div class="space-y-6">
	<div class="flex flex-wrap items-start justify-between gap-4">
		<div>
			<h1 class="text-3xl font-bold tracking-tight">Editar parte</h1>
			<p class="mt-2 text-muted-foreground">
				{#if parte.id_atendido}
					Esta parte é um atendido: nome e documentos são gravados no cadastro dele, e a alteração
					fica registrada.
				{:else}
					Parte sem atendido. A alteração fica registrada.
				{/if}
			</p>
		</div>
		<BotaoVoltar padrao={ficha} />
	</div>

	{#if !parte.pode_editar}
		<p class="text-sm text-muted-foreground">Você não pode editar esta parte.</p>
	{:else}
		<Card.Root>
			<Card.Header><Card.Title>Dados</Card.Title></Card.Header>
			<Card.Content>
				<form class="max-w-2xl space-y-4" onsubmit={salvar}>
					<div>
						<span class="mb-1 block text-sm font-medium">Tipo</span>
						<Select.Root type="single" bind:value={form.tipo}>
							<Select.Trigger class="w-full" aria-label="Tipo da parte">
								{TIPO_PARTE_LABEL[form.tipo]}
							</Select.Trigger>
							<Select.Content>
								{#each TIPOS as [valor, rotulo] (valor)}
									<Select.Item value={valor}>{rotulo}</Select.Item>
								{/each}
							</Select.Content>
						</Select.Root>
					</div>
					<div>
						<label for="editar-parte-nome" class="mb-1 block text-sm font-medium">Nome</label>
						<Input
							id="editar-parte-nome"
							bind:value={form.nome}
							maxlength={parte.id_atendido ? 80 : 150}
							required
						/>
					</div>
					<div class="grid gap-4 sm:grid-cols-2">
						{#if mostraCpf}
							<div>
								<label for="editar-parte-cpf" class="mb-1 block text-sm font-medium">CPF</label>
								<Input id="editar-parte-cpf" bind:value={form.cpf} placeholder="Opcional" />
							</div>
						{/if}
						{#if mostraCnpj}
							<div>
								<label for="editar-parte-cnpj" class="mb-1 block text-sm font-medium">CNPJ</label>
								<Input id="editar-parte-cnpj" bind:value={form.cnpj} placeholder="Opcional" />
							</div>
						{/if}
					</div>
					{#if erroDocumento}
						<p class="text-sm text-destructive" role="alert">{erroDocumento}</p>
					{:else if conflito}
						<p class="text-sm text-muted-foreground" role="status">
							Cadastro antigo: {conflito} Os demais campos podem ser salvos assim mesmo.
						</p>
					{/if}
					<div>
						<label for="editar-parte-obs" class="mb-1 block text-sm font-medium">Observações</label>
						<Input id="editar-parte-obs" bind:value={form.obs} placeholder="Opcional" />
					</div>
					<div class="flex gap-2">
						<Button type="submit" disabled={salvando || !!erroDocumento}>Salvar</Button>
						<BotaoVoltar padrao={ficha}>Cancelar</BotaoVoltar>
					</div>
				</form>
			</Card.Content>
		</Card.Root>

		{#if podeLigar && !parte.id_atendido}
			<Card.Root>
				<Card.Header>
					<Card.Title>Ligar a um atendido</Card.Title>
					<Card.Description>
						A parte passa a usar nome e documento do cadastro do atendido. O nome atual vira
						variação e os processos mantêm o mesmo lado.
					</Card.Description>
				</Card.Header>
				<Card.Content class="max-w-2xl space-y-2">
					<Input
						bind:value={buscaAtendido}
						ondebounceinput={procurarAtendidos}
						debounceMs={400}
						placeholder="Nome do atendido"
						aria-label="Nome do atendido"
					/>
					{#if atendidos.length}
						<ul class="divide-y rounded-md border text-sm">
							{#each atendidos as a (a.id_atendido)}
								<li class="flex items-center justify-between gap-2 px-3 py-2">
									<span>
										{a.nome}
										{#if a.unidade}<span class="text-muted-foreground"> · {a.unidade}</span>{/if}
									</span>
									<Button
										type="button"
										size="sm"
										variant="outline"
										aria-label="Ligar a {a.nome}"
										onclick={() => (ligarA = a)}
									>
										Ligar
									</Button>
								</li>
							{/each}
						</ul>
					{:else if buscaAtendido.trim().length >= 2}
						<p class="text-xs text-muted-foreground">Nenhum atendido sem parte com esse nome.</p>
					{/if}
				</Card.Content>
			</Card.Root>
		{/if}

		{#if admin && parte.id_atendido}
			<Card.Root>
				<Card.Header>
					<Card.Title>Vínculo com o atendido</Card.Title>
					<Card.Description>Para corrigir cadastro ligado por engano.</Card.Description>
				</Card.Header>
				<Card.Content>
					<Button type="button" variant="destructive" onclick={() => (confirmarDesvinculo = true)}>
						Desvincular do atendido
					</Button>
				</Card.Content>
			</Card.Root>
		{/if}
	{/if}
</div>

<AlertDialog.Root bind:open={confirmarDesvinculo}>
	<AlertDialog.Content>
		<AlertDialog.Header>
			<AlertDialog.Title>Desvincular {parte.nome} do atendido?</AlertDialog.Title>
			<AlertDialog.Description>
				A parte passa a ter nome e documento próprios (copiados do atendido) e continua nos mesmos
				processos, com o mesmo lado. O atendido não é alterado. A ação fica no histórico.
			</AlertDialog.Description>
		</AlertDialog.Header>
		<AlertDialog.Footer>
			<AlertDialog.Cancel disabled={desvinculando}>Cancelar</AlertDialog.Cancel>
			<Button variant="destructive" disabled={desvinculando} onclick={desvincular}>
				Desvincular
			</Button>
		</AlertDialog.Footer>
	</AlertDialog.Content>
</AlertDialog.Root>

<AlertDialog.Root open={ligarA !== null} onOpenChange={(v) => !v && (ligarA = null)}>
	<AlertDialog.Content>
		<AlertDialog.Header>
			<AlertDialog.Title>Ligar {parte.nome} a {ligarA?.nome}?</AlertDialog.Title>
			<AlertDialog.Description>
				Nome e documento passam a vir do cadastro do atendido{ligarA?.unidade
					? ` (${ligarA.unidade})`
					: ''}. A ação fica no histórico; desfazer exige um administrador.
			</AlertDialog.Description>
		</AlertDialog.Header>
		<AlertDialog.Footer>
			<AlertDialog.Cancel disabled={ligando}>Cancelar</AlertDialog.Cancel>
			<Button disabled={ligando} onclick={ligar}>Ligar</Button>
		</AlertDialog.Footer>
	</AlertDialog.Content>
</AlertDialog.Root>
