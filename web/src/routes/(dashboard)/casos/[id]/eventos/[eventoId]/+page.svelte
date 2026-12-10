<script lang="ts">
	import BotaoVoltar from '#lib/components/botao-voltar.svelte';
	import { soConsulta } from '#lib/stores/unidade.ts';
	import AnexosEvento from '#lib/components/anexos-evento.svelte';
	import { Button } from '#lib/components/ui/button/index.ts';
	import * as Card from '#lib/components/ui/card/index.ts';
	import InfoCard from '#lib/components/ui/info-card.svelte';
	import type { PageProps } from './$types';
	import Edit from '@lucide/svelte/icons/edit';
	import { TIPO_EVENTO } from '#lib/constants/tipo_evento.ts';
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import { toast } from 'svelte-sonner';
	import { api } from '#lib/api-client.ts';
	import { ApiException } from '#lib/types/index.ts';
	import ConfirmAction from '#lib/components/confirm-action.svelte';
	import { goto } from '$app/navigation';
	import { Badge } from '#lib/components/ui/badge/index.ts';
	import Newspaper from '@lucide/svelte/icons/newspaper';

	let { data }: PageProps = $props();
	const { evento, caso } = $derived(data);

	// Regra herdada da v2: só o admin ou quem criou o evento pode excluí-lo.
	const podeExcluir = $derived(
		evento.status && (data.me?.urole === 'admin' || evento.id_criado_por === data.me?.id)
	);

	async function excluir() {
		try {
			await api.delete(`caso/${caso.id}/eventos/${evento.id}`);
			toast.success('Evento excluído com sucesso');
			await goto(`/casos/${caso.id}?aba=eventos`);
		} catch (err) {
			if (err instanceof ApiException) toast.error(err.message);
			else toast.error('Erro ao excluir evento');
		}
	}

	function formatDateTime(dateString: string) {
		const date = new Date(dateString);
		return date.toLocaleString('pt-BR');
	}

	function formatDate(dateString: string) {
		const date = new Date(dateString);
		// data_evento is a calendar date — format in UTC to avoid a timezone day-shift.
		return date.toLocaleDateString('pt-BR', { timeZone: 'UTC' });
	}

	function getTipoLabel(tipo: string) {
		const tipoMap: Record<string, string> = {
			[TIPO_EVENTO.AUDIENCIA]: 'Audiência',
			[TIPO_EVENTO.CONCILIACAO]: 'Conciliação',
			[TIPO_EVENTO.DECISAO_JUDICIAL]: 'Decisão Judicial',
			[TIPO_EVENTO.REDISTRIBUICAO_DO_CASO]: 'Redistribuição do Caso',
			[TIPO_EVENTO.ENCERRAMENTO_DO_CASO]: 'Encerramento do Caso',
			[TIPO_EVENTO.DOCUMENTOS]: 'Documentos',
			[TIPO_EVENTO.PROTOCOLO_DE_PETICAO]: 'Protocolo de Petição',
			[TIPO_EVENTO.DILIGENCIA_EXTERNA]: 'Diligência Externa',
			[TIPO_EVENTO.CONTATO]: 'Contato',
			[TIPO_EVENTO.REUNIAO]: 'Reunião',
			[TIPO_EVENTO.OUTROS]: 'Outros'
		};
		return tipoMap[tipo] || tipo;
	}

	const eventoInfoData = $derived([
		{ label: 'ID', value: evento.id.toString() },
		{ label: 'Número do Evento', value: evento.num_evento?.toString() || '--' },
		{ label: 'Tipo', value: getTipoLabel(evento.tipo) },
		{ label: 'Data do Evento', value: evento.data_evento, formatter: formatDate },
		{ label: 'Responsável', value: evento.usuario_responsavel?.nome || '--' },
		{ label: 'Status', value: evento.status ? 'Ativo' : 'Inativo' }
	]);

	const doDjen = $derived(evento.origem === 'djen');

	const auditInfoData = $derived([
		{
			label: 'Criado Por',
			value: evento.criado_por?.nome || (doDjen ? 'Rotina do DJEN' : '--')
		},
		{ label: 'Data de Criação', value: evento.data_criacao, formatter: formatDateTime }
	]);
</script>

<div class="space-y-6">
	<div class="flex items-center justify-between">
		<div>
			<div class="flex flex-wrap items-center gap-2">
				<h1 class="text-3xl font-bold tracking-tight">
					Evento #{evento.num_evento || evento.id}
				</h1>
				{#if doDjen}
					<Badge variant="outline">DJEN</Badge>
					{#if evento.djen_ativa === false}
						<Badge variant="destructive">Publicação cancelada no DJEN</Badge>
					{/if}
				{/if}
			</div>
			<p class="text-muted-foreground">
				<a href="/casos/{caso.id}?aba=eventos" class="hover:underline">Caso #{caso.id}</a>
				/ {getTipoLabel(evento.tipo)}
			</p>
		</div>
		<div class="flex gap-2">
			<BotaoVoltar padrao="/casos/{caso.id}?aba=eventos" />
			{#if doDjen && evento.id_djen_comunicacao && data.me?.tenant?.djen_ativo}
				<Button variant="outline" href="/djen/publicacoes/{evento.id_djen_comunicacao}">
					<Newspaper class="mr-2 h-4 w-4" />
					Ver publicação
				</Button>
			{/if}

			<Button href="/casos/{caso.id}/eventos/{evento.id}/editar" {...$soConsulta}>
				<Edit class="mr-2 h-4 w-4" />
				Editar
			</Button>
			{#if podeExcluir}
				<ConfirmAction
					title="Excluir evento?"
					description="O evento deixará de aparecer no caso e os arquivos anexados serão apagados."
					confirmText="Excluir"
					onConfirm={excluir}
					bloqueio={$soConsulta}
					buttonSize="default"
				>
					{#snippet trigger()}
						<Trash2 class="mr-2 h-4 w-4" />
						Excluir
					{/snippet}
				</ConfirmAction>
			{/if}
		</div>
	</div>

	<div class="grid gap-6 md:grid-cols-2">
		<InfoCard title="Informações do Evento" items={eventoInfoData} />
		<InfoCard title="Informações de Auditoria" items={auditInfoData} />

		{#if evento.descricao}
			<Card.Root class="md:col-span-2">
				<Card.Header>
					<Card.Title>Descrição</Card.Title>
				</Card.Header>
				<Card.Content>
					<p class="text-sm whitespace-pre-wrap">{evento.descricao}</p>
				</Card.Content>
			</Card.Root>
		{/if}

		<Card.Root class="min-w-0 md:col-span-2">
			<Card.Header><Card.Title>Anexos do Evento</Card.Title></Card.Header>
			<Card.Content>
				<AnexosEvento
					casoId={caso.id}
					eventoId={evento.id}
					arquivos={evento.arquivos}
					criadorId={evento.id_criado_por}
					ativo={evento.status}
					usuario={data.me}
				/>
			</Card.Content>
		</Card.Root>
	</div>
</div>
