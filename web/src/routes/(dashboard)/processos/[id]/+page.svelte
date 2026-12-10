<script lang="ts">
	import { page } from '$app/state';
	import Abas from '#lib/components/abas.svelte';
	import ArquivosDoDono from '#lib/components/arquivos/arquivos-do-dono.svelte';
	const abaArquivos = $derived(page.url.searchParams.get('aba') === 'arquivos');

	import { siglaNpj } from '#lib/utils/npj.ts';
	import { soConsulta } from '#lib/stores/unidade.ts';
	import { formatarCnj } from '#lib/utils/cnj.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import * as Card from '#lib/components/ui/card/index.ts';
	import { Badge } from '#lib/components/ui/badge/index.ts';
	import InfoCard from '#lib/components/ui/info-card.svelte';
	import ConfirmAction from '#lib/components/confirm-action.svelte';
	import VincularProcessoCaso from '#lib/components/djen/vincular-processo-caso.svelte';
	import PublicacoesProcesso from '#lib/components/djen/publicacoes-processo.svelte';
	import EtiquetaChip from '#lib/components/processos/etiqueta-chip.svelte';
	import ParteDialog from '#lib/components/processos/parte-dialog.svelte';
	import { partesParaApi } from '#lib/components/processos/partes-editor.svelte';
	import { api } from '#lib/api-client.ts';
	import { afterNavigate, goto, refreshAll } from '$app/navigation';
	import { toast } from 'svelte-sonner';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import {
		LADO_PARTE_LABEL,
		POLO_PARTE_LABEL,
		PROCESSO_PAPEIS_SEM_CASO,
		TIPO_PARTE_LABEL
	} from '#lib/types/index.ts';
	import Pencil from '@lucide/svelte/icons/pencil';
	import Plus from '@lucide/svelte/icons/plus';
	import Edit from '@lucide/svelte/icons/edit';
	import Briefcase from '@lucide/svelte/icons/briefcase';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const processo = $derived(data.processo);
	const me = $derived(data.me);

	const semCaso = $derived(processo.id_caso === null);

	// Voltar: quem chegou por outra tela do sistema volta a ela (preserva filtros da lista).
	// Aberto direto, em nova aba ou vindo das próprias subpáginas, vai para o caso (ou a lista).
	const voltarPadrao = $derived(
		semCaso ? '/processos' : `/casos/${processo.id_caso}?aba=processos`
	);
	let veioDeOutraTela = $state(false);
	afterNavigate(({ from }) => {
		veioDeOutraTela =
			!!from && !from.url.pathname.startsWith(`/processos/${processo.id}`) && history.length > 1;
	});
	function voltar(event: MouseEvent) {
		if (!veioDeOutraTela) return;
		event.preventDefault();
		history.back();
	}
	// Mesma régua da API: processo de caso só o admin inativa; sem caso, a gestão da unidade.
	const podeInativar = $derived(
		processo.status &&
			(semCaso ? PROCESSO_PAPEIS_SEM_CASO.includes(me.urole) : me.urole === 'admin')
	);
	const linkEditar = $derived(`/processos/${processo.id}/editar`);
	const podeEditarPartes = $derived(processo.partes.some((p) => p.pode_editar));

	let parteEmEdicao = $state<number | null>(null);
	let dialogoParte = $state(false);

	function editarParte(idParte: number) {
		parteEmEdicao = idParte;
		dialogoParte = true;
	}

	/** Inclui um atendido do caso como representado, mantendo as demais partes. */
	async function incluirAtendido(a: { id_atendido: number; nome: string }) {
		const corpo = partesParaApi([
			...processo.partes.map((p) => ({ ...p })),
			{
				id_parte: null,
				id_atendido: a.id_atendido,
				nome: a.nome,
				tipo: 'fisica' as const,
				polo: null,
				lado: 'representado' as const
			}
		]);
		if (corpo.erro) {
			toast.error(`${corpo.erro} antes de incluir (Editar processo).`);
			return;
		}
		try {
			await api.put(`processos/${processo.id}`, { partes: corpo.partes });
			toast.success(`${a.nome} incluído como representado`);
			await refreshAll();
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível incluir a parte.'));
		}
	}

	function formatDate(valor?: string | null): string {
		if (!valor) return 'Não informado';
		// Datas de calendário: UTC evita o deslocamento de um dia.
		return new Date(valor).toLocaleDateString('pt-BR', { timeZone: 'UTC' });
	}

	function formatCurrency(valor?: number | null): string {
		if (valor === null || valor === undefined) return 'Não informado';
		return new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(valor);
	}

	const info = $derived([
		{ label: 'Espécie', value: processo.especie },
		{ label: 'Número', value: formatarCnj(processo.numero) || 'Não informado' },
		...(processo.vara ? [{ label: 'Vara', value: processo.vara }] : []),
		...(processo.probabilidade ? [{ label: 'Probabilidade', value: processo.probabilidade }] : []),
		...(processo.posicao_assistido
			? [{ label: 'Posição do assistido', value: processo.posicao_assistido }]
			: []),
		{ label: 'Status', value: processo.status ? 'Ativo' : 'Inativo' },
		...(processo.criado_por ? [{ label: 'Criado por', value: processo.criado_por.nome }] : [])
	]);

	const datas = $derived([
		{ label: 'Distribuição', value: formatDate(processo.data_distribuicao) },
		{ label: 'Trânsito em julgado', value: formatDate(processo.data_transito_em_julgado) },
		{ label: 'Valor da causa inicial', value: formatCurrency(processo.valor_causa_inicial) },
		{ label: 'Valor da causa atual', value: formatCurrency(processo.valor_causa_atual) }
	]);

	async function inativar() {
		try {
			await api.delete(`processos/${processo.id}`);
			toast.success('Processo inativado');
			await refreshAll();
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível inativar o processo.'));
		}
	}
</script>

<Abas
	itens={[
		{ id: 'principal', nome: 'Processo' },
		{ id: 'arquivos', nome: 'Arquivos' }
	]}
	atual={abaArquivos ? 'arquivos' : 'principal'}
	rotulo="Seções de processo"
/>
{#if !abaArquivos}
	<div class="space-y-6">
		<div class="flex flex-wrap items-center justify-between gap-4">
			<div class="min-w-0">
				<div class="flex flex-wrap items-center gap-3">
					<h1 class="text-3xl font-bold tracking-tight break-all">
						{formatarCnj(processo.numero) || processo.identificacao || `Processo #${processo.id}`}
					</h1>
					<Badge variant={processo.status ? 'default' : 'secondary'}>
						{processo.status ? 'Ativo' : 'Inativo'}
					</Badge>
					{#if semCaso}
						<Badge variant="outline">Sem caso</Badge>
					{/if}
				</div>
				{#if processo.identificacao && processo.numero}
					<p class="mt-1 text-muted-foreground">{processo.identificacao}</p>
				{/if}
				{#if processo.etiquetas.length}
					<div class="mt-2 flex flex-wrap gap-1">
						{#each processo.etiquetas as etiqueta (etiqueta.id)}
							<a href="/processos?etiquetas={etiqueta.id}" title="Processos com esta etiqueta">
								<EtiquetaChip {etiqueta} class="hover:opacity-80" />
							</a>
						{/each}
					</div>
				{/if}
				{#if processo.link}
					<a
						href={processo.link}
						target="_blank"
						rel="noopener noreferrer"
						class="text-sm break-all text-primary hover:underline"
					>
						{processo.link}
					</a>
				{/if}
			</div>
			<div class="flex flex-wrap gap-2">
				<Button variant="outline" href={voltarPadrao} onclick={voltar}>Voltar</Button>
				{#if semCaso && processo.status && PROCESSO_PAPEIS_SEM_CASO.includes(me.urole)}
					<VincularProcessoCaso processoId={processo.id} />
				{/if}
				{#if !semCaso}
					<Button variant="outline" href="/casos/{processo.id_caso}">
						<Briefcase class="mr-2 h-4 w-4" />
						Caso #{processo.id_caso}
					</Button>
				{/if}
				{#if podeInativar}
					<ConfirmAction
						title="Inativar processo?"
						description="O processo sai da lista de ativos. As publicações do DJEN continuam vinculadas."
						confirmText="Inativar"
						triggerText="Inativar"
						buttonSize="default"
						onConfirm={inativar}
						bloqueio={$soConsulta}
					/>
				{/if}
				<Button href={linkEditar} {...$soConsulta}>
					<Edit class="mr-2 h-4 w-4" />
					Editar
				</Button>
			</div>
		</div>

		<div class="grid gap-6 md:grid-cols-2">
			<InfoCard title="Informações do processo" items={info} />
			<InfoCard title="Datas e valores" items={datas} />

			<Card.Root class="md:col-span-2">
				<Card.Header>
					<Card.Title>Partes</Card.Title>
					<Card.Description>
						Lado: parte representada por {siglaNpj()}, adversária ou interessada. Polo: posição no
						processo.
					</Card.Description>
				</Card.Header>
				<Card.Content>
					{#if processo.partes.length === 0}
						<p class="text-sm text-muted-foreground">Nenhuma parte.</p>
					{:else}
						<ul class="divide-y">
							{#each processo.partes as parte (parte.id)}
								<li class="flex flex-wrap items-center gap-2 py-2">
									{#if parte.id_atendido && parte.ficha_visivel}
										<a
											href="/plantao/atendidos-assistidos/{parte.id_atendido}"
											class="font-medium hover:underline"
										>
											{parte.nome}
										</a>
									{:else}
										<span class="font-medium">{parte.nome}</span>
									{/if}
									{#if parte.lado}
										<Badge variant={parte.lado === 'representado' ? 'default' : 'outline'}>
											{LADO_PARTE_LABEL[parte.lado]}
										</Badge>
									{:else}
										<Badge variant="destructive" title="Vínculo migrado: falta escolher o lado">
											Lado a revisar
										</Badge>
									{/if}
									{#if parte.polo}
										<Badge variant="outline">{POLO_PARTE_LABEL[parte.polo]}</Badge>
									{/if}
									{#if parte.id_atendido}
										<Badge variant="secondary">Atendido</Badge>
									{:else}
										<Badge variant="secondary">{TIPO_PARTE_LABEL[parte.tipo]}</Badge>
									{/if}
									{#if parte.sem_triagem}
										<Badge variant="secondary">Sem triagem</Badge>
									{/if}
									{#if parte.pode_editar && !$soConsulta.disabled}
										<Button
											variant="ghost"
											size="icon"
											class="ml-auto h-8 w-8"
											title="Editar dados da parte"
											aria-label="Editar dados de {parte.nome}"
											onclick={() => editarParte(parte.id_parte)}
										>
											<Pencil class="h-4 w-4" />
										</Button>
									{/if}
								</li>
							{/each}
						</ul>
					{/if}
					{#if processo.atendidos_do_caso_fora?.length}
						<div class="mt-4 rounded-md border border-dashed p-3">
							<p class="mb-2 text-sm text-muted-foreground">Atendidos do caso fora das partes:</p>
							<ul class="space-y-1">
								{#each processo.atendidos_do_caso_fora as a (a.id_atendido)}
									<li class="flex flex-wrap items-center justify-between gap-2 text-sm">
										<span>{a.nome}</span>
										{#if podeEditarPartes || PROCESSO_PAPEIS_SEM_CASO.includes(me.urole)}
											<Button
												variant="outline"
												size="sm"
												onclick={() => incluirAtendido(a)}
												{...$soConsulta}
											>
												<Plus class="mr-1 h-4 w-4" />
												Incluir como representado
											</Button>
										{/if}
									</li>
								{/each}
							</ul>
						</div>
					{/if}
				</Card.Content>
			</Card.Root>

			<PublicacoesProcesso {processo} {me} class="md:col-span-2" />

			{#if processo.obs}
				<Card.Root class="md:col-span-2">
					<Card.Header>
						<Card.Title>Observações</Card.Title>
					</Card.Header>
					<Card.Content>
						<p class="text-sm whitespace-pre-wrap">{processo.obs}</p>
					</Card.Content>
				</Card.Root>
			{/if}
		</div>
	</div>

	<ParteDialog
		idParte={parteEmEdicao}
		bind:open={dialogoParte}
		urole={me.urole}
		onSalvo={refreshAll}
	/>
{/if}
<ArquivosDoDono base={`processos/${processo.id}`} visivel={abaArquivos} />
