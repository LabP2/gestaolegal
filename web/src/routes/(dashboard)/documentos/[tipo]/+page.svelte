<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { toast } from 'svelte-sonner';
	import { api } from '#lib/api-client.ts';
	import BotaoVoltar from '#lib/components/botao-voltar.svelte';
	import { Button } from '#lib/components/ui/button/index.ts';
	import * as Card from '#lib/components/ui/card/index.ts';
	import { Input } from '#lib/components/ui/input/index.ts';
	import { Textarea } from '#lib/components/ui/textarea/index.ts';
	import { BRAZILIAN_STATES_OPTIONS } from '#lib/constants/demographics.ts';
	import { soConsulta, unidadeAtiva } from '#lib/stores/unidade.ts';
	import {
		ApiException,
		apiDoDono,
		arquivosDoDono,
		type CampoDocumento,
		type Colaborador,
		type DocumentoGerado,
		type ValorCampo
	} from '#lib/types/index.ts';
	import { mascararCnjParcial } from '#lib/utils/cnj.ts';
	import { validateCPF } from '#lib/utils/cpf-validator.ts';
	import { baixarArquivoDaApi } from '#lib/utils/download.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import Plus from '@lucide/svelte/icons/plus';
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	// O navegador lembra o último local de assinatura usado, por NPJ, unidade e conta.
	const chaveCidade = $derived(
		`documentos:cidade:${data.me.tenant?.sigla ?? ''}:${$unidadeAtiva ?? ''}:${data.me.id}`
	);
	const formulario = $derived(data.formulario);
	const dono = $derived(formulario.dono);
	const fichaDono = $derived(arquivosDoDono(dono.tipo, dono.id).replace('?aba=arquivos', ''));

	let valores = $state<Record<string, ValorCampo>>({});
	let erros = $state<Record<string, string>>({});
	let gerando = $state(false);
	let gerado = $state<DocumentoGerado | null>(null);

	$effect.pre(() => {
		const lembrada = localStorage.getItem(chaveCidade) ?? '';
		valores = Object.fromEntries(
			formulario.campos.map((c) => [
				c.nome,
				c.tipo === 'cidade' && !c.valor ? lembrada : structuredClone($state.snapshot(c.valor))
			])
		);
		erros = {};
		gerado = null;
	});

	const grupos = $derived([
		{
			titulo: 'Dados do cadastro',
			campos: formulario.campos.filter((c) => c.grupo === 'cadastro')
		},
		{ titulo: 'A preencher', campos: formulario.campos.filter((c) => c.grupo === 'preencher') }
	]);

	function escolher(chave: 'atendido' | 'processo', valor: string) {
		const query = new URLSearchParams(page.url.search);
		query.set(chave, valor);
		goto(`?${query}`, { replace: true });
	}

	function mascararCpf(valor: string): string {
		const d = valor.replace(/\D/g, '').slice(0, 11);
		return d
			.replace(/^(\d{3})(\d)/, '$1.$2')
			.replace(/^(\d{3})\.(\d{3})(\d)/, '$1.$2.$3')
			.replace(/\.(\d{3})(\d)/, '.$1-$2');
	}

	function vazio(valor: ValorCampo | undefined): boolean {
		return Array.isArray(valor) ? valor.length === 0 : !String(valor ?? '').trim();
	}

	function validar(): boolean {
		const novos: Record<string, string> = {};
		for (const c of formulario.campos) {
			const valor = valores[c.nome];
			if (c.obrigatorio && vazio(valor)) novos[c.nome] = 'Preenchimento obrigatório';
			else if (c.tipo === 'cpf' && !vazio(valor) && !validateCPF(String(valor)))
				novos[c.nome] = 'CPF inválido';
		}
		erros = novos;
		return Object.keys(novos).length === 0;
	}

	async function gerar(evento: SubmitEvent) {
		evento.preventDefault();
		if (!validar()) {
			toast.error('Confira os campos destacados.');
			return;
		}
		gerando = true;
		try {
			const resposta = await api.post<DocumentoGerado>(
				`${apiDoDono(dono.tipo, dono.id)}/documentos/gerar`,
				{ tipo: formulario.tipo, valores: $state.snapshot(valores) }
			);
			gerado = resposta;
			const cidade = formulario.campos.find((c) => c.tipo === 'cidade');
			if (cidade) localStorage.setItem(chaveCidade, String(valores[cidade.nome] ?? ''));
			toast.success('Documento salvo em Arquivos');
			await baixarArquivoDaApi(
				`${apiDoDono(dono.tipo, dono.id)}/arquivos/${resposta.arquivo.id}/download`,
				resposta.arquivo.nome ?? `${formulario.titulo}.docx`
			);
		} catch (err) {
			const campo = err instanceof ApiException ? err.details?.field : undefined;
			if (typeof campo === 'string' && campo in valores)
				erros = { [campo]: mensagemDeErro(err, 'Valor inválido') };
			toast.error(mensagemDeErro(err, 'Não foi possível gerar o documento.'));
		} finally {
			gerando = false;
		}
	}

	function lista(nome: string): string[] {
		return valores[nome] as string[];
	}

	function pessoas(nome: string): Colaborador[] {
		return valores[nome] as Colaborador[];
	}

	const classeSelect =
		'block w-full rounded-md border bg-background px-3 py-2 text-sm text-foreground';
</script>

{#snippet campo(c: CampoDocumento)}
	<div class="space-y-1" data-campo={c.nome}>
		<label for="campo-{c.nome}" class="text-sm font-medium">
			{c.rotulo}{#if c.obrigatorio}<span class="text-destructive"> *</span>{/if}
		</label>
		{#if c.tipo === 'uf'}
			<select id="campo-{c.nome}" class={classeSelect} bind:value={valores[c.nome]}>
				<option value="">Selecione</option>
				{#each BRAZILIAN_STATES_OPTIONS as uf (uf.value)}
					<option value={uf.value}>{uf.value} ({uf.label})</option>
				{/each}
			</select>
		{:else if c.tipo === 'lista'}
			<div class="space-y-2">
				{#each lista(c.nome) as item, i (i)}
					<div class="flex gap-2">
						<Input
							aria-label="{c.rotulo}: item {i + 1}"
							maxlength={c.maximo}
							value={item}
							oninput={(e) => (lista(c.nome)[i] = e.currentTarget.value)}
						/>
						<Button
							type="button"
							variant="ghost"
							size="icon"
							aria-label="Remover item {i + 1}"
							onclick={() => lista(c.nome).splice(i, 1)}
						>
							<Trash2 class="h-4 w-4" />
						</Button>
					</div>
				{/each}
				{#if lista(c.nome).length < 10}
					<Button type="button" variant="outline" size="sm" onclick={() => lista(c.nome).push('')}>
						<Plus class="mr-1 h-4 w-4" />
						Adicionar item
					</Button>
				{/if}
			</div>
		{:else if c.tipo === 'colaboradores'}
			<!-- Estreito: nome numa linha inteira, UF, número e remover embaixo. -->
			<div class="@container space-y-2">
				{#each pessoas(c.nome) as pessoa, i (i)}
					<div
						class="grid grid-cols-[6rem_minmax(0,1fr)_auto] gap-2 rounded-md border p-2 @2xl:grid-cols-[minmax(0,1fr)_7rem_8rem_auto] @2xl:border-0 @2xl:p-0"
						data-testid="pessoa-{i + 1}"
					>
						<Input
							aria-label="Nome {i + 1}"
							class="col-span-3 @2xl:col-span-1"
							maxlength={120}
							bind:value={pessoa.nome}
						/>
						<select aria-label="UF da OAB {i + 1}" class={classeSelect} bind:value={pessoa.uf_oab}>
							<option value="">UF</option>
							{#each BRAZILIAN_STATES_OPTIONS as uf (uf.value)}
								<option value={uf.value}>{uf.value}</option>
							{/each}
						</select>
						<Input aria-label="Número da OAB {i + 1}" maxlength={15} bind:value={pessoa.num_oab} />
						<Button
							type="button"
							variant="ghost"
							size="icon"
							aria-label="Remover pessoa {i + 1}"
							onclick={() => pessoas(c.nome).splice(i, 1)}
						>
							<Trash2 class="h-4 w-4" />
						</Button>
					</div>
				{/each}
				{#if pessoas(c.nome).length < 10}
					<div class="flex flex-wrap gap-2">
						{#if c.opcoes?.length}
							<select
								aria-label="Adicionar pessoa do cadastro"
								class="{classeSelect} w-full min-w-0 @md:w-auto"
								value=""
								onchange={(e) => {
									const escolhida = c.opcoes?.[Number(e.currentTarget.value)];
									if (escolhida) pessoas(c.nome).push({ ...escolhida });
									e.currentTarget.value = '';
								}}
							>
								<option value="">Adicionar pessoa do cadastro…</option>
								{#each c.opcoes as opcao, i (i)}
									<option value={i}>{opcao.nome} ({opcao.uf_oab} {opcao.num_oab})</option>
								{/each}
							</select>
						{/if}
						<Button
							type="button"
							variant="outline"
							size="sm"
							onclick={() => pessoas(c.nome).push({ nome: '', uf_oab: '', num_oab: '' })}
						>
							<Plus class="mr-1 h-4 w-4" />
							Adicionar pessoa
						</Button>
					</div>
				{/if}
			</div>
		{:else if c.tipo === 'texto' && c.maximo > 200}
			<Textarea
				id="campo-{c.nome}"
				rows={4}
				maxlength={c.maximo}
				bind:value={valores[c.nome] as string}
				aria-invalid={erros[c.nome] ? true : undefined}
			/>
		{:else}
			<Input
				id="campo-{c.nome}"
				type={c.tipo === 'data' ? 'date' : c.tipo === 'hora' ? 'time' : 'text'}
				maxlength={c.tipo === 'data' || c.tipo === 'hora' ? undefined : c.maximo}
				list={c.sugestoes.length ? `sugestoes-${c.nome}` : undefined}
				inputmode={c.tipo === 'cpf' || c.tipo === 'cnj' ? 'numeric' : undefined}
				bind:value={valores[c.nome]}
				oninput={(e) => {
					if (c.tipo === 'cpf') valores[c.nome] = mascararCpf(e.currentTarget.value);
					if (c.tipo === 'cnj' && /^[\d.\-\s]*$/.test(e.currentTarget.value))
						valores[c.nome] = mascararCnjParcial(e.currentTarget.value);
				}}
				aria-invalid={erros[c.nome] ? true : undefined}
			/>
			{#if c.sugestoes.length}
				<datalist id="sugestoes-{c.nome}">
					{#each c.sugestoes as s (s)}<option value={s}></option>{/each}
				</datalist>
			{/if}
		{/if}
		{#if erros[c.nome]}
			<p class="text-sm text-destructive">{erros[c.nome]}</p>
		{:else if c.origem}
			<p class="text-xs text-muted-foreground">Sugerido {c.origem}</p>
		{:else if c.ajuda}
			<p class="text-xs text-muted-foreground">{c.ajuda}</p>
		{/if}
	</div>
{/snippet}

<div class="space-y-6">
	<div class="flex flex-wrap items-center justify-between gap-4">
		<div>
			<h1 class="text-3xl font-bold tracking-tight">{formulario.titulo}</h1>
			<p class="mt-1 text-muted-foreground">
				Gerar documento a partir de
				<a class="text-primary hover:underline" href={fichaDono}>
					{dono.tipo === 'caso'
						? `Caso #${dono.id}`
						: dono.tipo === 'processo'
							? `Processo #${dono.id}`
							: `Atendido #${dono.id}`}
				</a>
			</p>
		</div>
		<BotaoVoltar padrao={fichaDono} />
	</div>

	<p class="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900" role="note">
		Os campos vêm preenchidos com o cadastro e podem ser alterados aqui. A alteração vale só para
		este documento: o cadastro não muda. Para corrigi-lo, edite a ficha.
	</p>

	{#if gerado}
		<div
			class="rounded-md border border-green-300 bg-green-50 p-3 text-sm text-green-900"
			role="status"
		>
			Documento salvo em Arquivos: {gerado.arquivo.nome}.
			<a class="font-medium underline" href={arquivosDoDono(dono.tipo, dono.id)}>Abrir Arquivos</a>
		</div>
	{/if}

	<form class="space-y-6" onsubmit={gerar} novalidate>
		{#if formulario.atendidos.length > 1 || (dono.tipo === 'caso' && formulario.processos.length)}
			<Card.Root>
				<Card.Header><Card.Title>Origem dos dados</Card.Title></Card.Header>
				<Card.Content class="grid gap-4 md:grid-cols-2">
					{#if formulario.atendidos.length > 1}
						<label class="space-y-1 text-sm font-medium">
							Outorgante (atendido)
							<select
								class={classeSelect}
								value={formulario.atendido_id ?? ''}
								onchange={(e) => escolher('atendido', e.currentTarget.value)}
								data-testid="escolher-atendido"
							>
								<option value="" disabled>Escolha o atendido</option>
								{#each formulario.atendidos as a (a.id)}<option value={a.id}>
										{a.nome}
									</option>{/each}
							</select>
						</label>
					{/if}
					{#if dono.tipo === 'caso' && formulario.processos.length}
						<label class="space-y-1 text-sm font-medium">
							Processo
							<select
								class={classeSelect}
								value={formulario.processo_id ?? 0}
								onchange={(e) => escolher('processo', e.currentTarget.value)}
								data-testid="escolher-processo"
							>
								<option value={0}>Nenhum processo</option>
								{#each formulario.processos as p (p.id)}
									<option value={p.id}>{p.numero || p.identificacao || `Processo #${p.id}`}</option>
								{/each}
							</select>
						</label>
					{/if}
				</Card.Content>
			</Card.Root>
		{/if}

		{#each grupos as grupo (grupo.titulo)}
			{#if grupo.campos.length}
				<Card.Root>
					<Card.Header><Card.Title>{grupo.titulo}</Card.Title></Card.Header>
					<Card.Content class="grid gap-4 md:grid-cols-2">
						{#each grupo.campos as c (c.nome)}
							<div
								class={c.tipo === 'lista' || c.tipo === 'colaboradores' || c.maximo > 200
									? 'md:col-span-2'
									: ''}
							>
								{@render campo(c)}
							</div>
						{/each}
					</Card.Content>
				</Card.Root>
			{/if}
		{/each}

		<div class="flex justify-end">
			<Button type="submit" disabled={gerando || !!$soConsulta.disabled} title={$soConsulta.title}>
				{gerando ? 'Gerando…' : 'Gerar documento'}
			</Button>
		</div>
	</form>
</div>
