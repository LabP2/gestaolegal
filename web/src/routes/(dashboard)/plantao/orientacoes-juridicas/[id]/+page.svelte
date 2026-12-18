<script lang="ts">
	import { page } from '$app/state';
	import Abas from '#lib/components/abas.svelte';
	import ArquivosDoDono from '#lib/components/arquivos/arquivos-do-dono.svelte';
	const abaArquivos = $derived(page.url.searchParams.get('aba') === 'arquivos');

	import { soConsulta } from '#lib/stores/unidade.ts';
	import type { PageData } from './$types';
	import Button from '#lib/components/ui/button/button.svelte';
	import * as Card from '#lib/components/ui/card/index.ts';
	import BotaoVoltar from '#lib/components/botao-voltar.svelte';
	import CabecalhoDetalhe from '#lib/components/detalhe/cabecalho-detalhe.svelte';
	import CardDescricao from '#lib/components/detalhe/card-descricao.svelte';
	import CardDefinicoes from '#lib/components/detalhe/card-definicoes.svelte';
	import { Badge } from '#lib/components/ui/badge/index.ts';
	import Edit from '@lucide/svelte/icons/edit';
	import EncaminharAssistenciaDialog from '#lib/components/encaminhar-assistencia-dialog.svelte';
	import { refreshAll } from '$app/navigation';
	import { api } from '#lib/api-client.ts';
	import { textoDoHtml } from '#lib/texto-rico.ts';

	let { data }: { data: PageData } = $props();
	let { orientacao, assistencias } = $derived(data);

	// Lápis do card: mesmo PUT da tela de edição. A orientação não tem histórico de alterações.
	async function salvarDescricao(descricao: string) {
		await api.put(`orientacao_juridica/${orientacao.id}`, { descricao });
		await refreshAll();
	}

	async function refreshEncaminhamentos() {
		await refreshAll();
	}

	function formatDate(dateString: string | null | undefined): string {
		if (!dateString) return 'Não informado';
		const date = new Date(dateString);
		return date.toLocaleDateString('pt-BR', {
			day: '2-digit',
			month: '2-digit',
			year: 'numeric',
			hour: '2-digit',
			minute: '2-digit'
		});
	}

	const areaDireitoLabels: Record<string, string> = {
		administrativo: 'Administrativo',
		ambiental: 'Ambiental',
		civel: 'Cível',
		empresarial: 'Empresarial',
		mediacao: 'Mediação',
		penal: 'Penal',
		trabalhista: 'Trabalhista'
	};

	const subAreaLabels: Record<string, string> = {
		administrativo: 'Administrativo',
		previdenciario: 'Previdenciário',
		tributario: 'Tributário',
		consumidor: 'Consumidor',
		contratos: 'Contratos',
		resp_civil: 'Responsabilidade Civil',
		responsabilidade_civil: 'Responsabilidade Civil',
		reais: 'Reais',
		familia: 'Família',
		sucessoes: 'Sucessões'
	};
</script>

<div class="min-w-0 space-y-6">
	<CabecalhoDetalhe
		titulo="Orientação #{orientacao.id}"
		atendidos={orientacao.atendidos?.map((atendido) => atendido.nome)}
		area={areaDireitoLabels[orientacao.area_direito] || orientacao.area_direito}
		subArea={orientacao.sub_area && (subAreaLabels[orientacao.sub_area] || orientacao.sub_area)}
	>
		{#snippet selos()}
			<Badge variant={orientacao.status ? 'default' : 'secondary'} data-testid="selo-status">
				{orientacao.status ? 'Ativo' : 'Inativo'}
			</Badge>
		{/snippet}
		{#snippet acoes()}
			<BotaoVoltar padrao="/plantao/orientacoes-juridicas" />
			<Button href="/plantao/orientacoes-juridicas/{orientacao.id}/editar" {...$soConsulta}>
				<Edit class="mr-2 h-4 w-4" />
				Editar
			</Button>
		{/snippet}
	</CabecalhoDetalhe>

	<Abas
		itens={[
			{ id: 'principal', nome: 'Orientação' },
			{ id: 'arquivos', nome: 'Arquivos' }
		]}
		atual={abaArquivos ? 'arquivos' : 'principal'}
		rotulo="Seções de orientação"
	/>
	{#if !abaArquivos}
		<div class="space-y-6">
			<div class="grid gap-6 md:grid-cols-3">
				<CardDescricao
					texto={orientacao.descricao}
					class="md:col-span-2"
					onSalvar={$soConsulta.disabled ? undefined : salvarDescricao}
					validar={(html) =>
						textoDoHtml(html).length < 10 ? 'Descrição deve ter pelo menos 10 caracteres' : null}
				/>
				<CardDefinicoes
					titulo="Informações gerais"
					itens={[
						{ rotulo: 'Data de criação', valor: formatDate(orientacao.data_criacao) },
						{ rotulo: 'Criado por', valor: orientacao.usuario?.nome }
					]}
				/>
			</div>

			{#if orientacao.atendidos && orientacao.atendidos.length > 0}
				<Card.Root>
					<Card.Header>
						<Card.Title>Partes Envolvidas</Card.Title>
					</Card.Header>
					<Card.Content>
						<div class="space-y-2">
							{#each orientacao.atendidos as atendido}
								<div class="flex items-center justify-between rounded-md bg-muted p-3">
									<p class="font-medium">{atendido.nome}</p>
									<Button
										variant="outline"
										size="sm"
										href="/plantao/atendidos-assistidos/{atendido.id}"
									>
										Ver Detalhes
									</Button>
								</div>
							{/each}
						</div>
					</Card.Content>
				</Card.Root>
			{/if}

			<Card.Root>
				<Card.Header>
					<div class="flex items-center justify-between">
						<div>
							<Card.Title>Assistências Judiciárias</Card.Title>
							<Card.Description>
								Encaminhamentos desta orientação para assistências judiciárias
							</Card.Description>
						</div>
						<EncaminharAssistenciaDialog
							orientacaoId={orientacao.id}
							onEncaminhado={refreshEncaminhamentos}
						/>
					</div>
				</Card.Header>
				<Card.Content>
					{#if assistencias && assistencias.length > 0}
						<div class="space-y-2">
							{#each assistencias as assistencia}
								<div class="flex items-center justify-between rounded-md bg-muted p-3">
									<div>
										<p class="font-medium">{assistencia.nome}</p>
										{#if assistencia.cidade}
											<p class="text-sm text-muted-foreground">{assistencia.cidade}</p>
										{/if}
									</div>
									<Button
										variant="outline"
										size="sm"
										href="/plantao/assistencias-judiciarias/{assistencia.id}"
									>
										Ver Detalhes
									</Button>
								</div>
							{/each}
						</div>
					{:else}
						<p class="text-sm text-muted-foreground">Nenhuma assistência judiciária encaminhada</p>
					{/if}
				</Card.Content>
			</Card.Root>
		</div>
	{/if}
	<ArquivosDoDono base={`orientacao_juridica/${orientacao.id}`} visivel={abaArquivos} />
</div>
