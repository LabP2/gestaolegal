<script lang="ts">
	import { aposSalvar } from '#lib/navegacao.ts';
	import BotaoVoltar from '#lib/components/botao-voltar.svelte';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { superForm, type Infer, type SuperValidated } from 'sveltekit-superforms';
	import { zod4Client } from 'sveltekit-superforms/adapters';
	import {
		orientacaoJuridicaCreateFormSchema,
		type OrientacaoJuridicaCreateFormSchema
	} from './schemas/orientacao-juridica-schema';
	import { AvisoRascunho, SimpleEditorRico, SimpleSelect } from '#lib/components/forms/index.ts';
	import { usarRascunho } from './rascunho.svelte.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import * as Card from '#lib/components/ui/card/index.ts';
	import AtendidoSelectorDialog from '#lib/components/atendido-selector-dialog.svelte';
	import { Badge } from '#lib/components/ui/badge/index.ts';
	import type {
		Atendido,
		ListAssistenciaJudiciaria,
		OrientacaoJuridica
	} from '#lib/types/index.ts';
	import CardAssistencias from '#lib/components/detalhe/card-assistencias.svelte';
	import X from '@lucide/svelte/icons/x';
	import UserPlus from '@lucide/svelte/icons/user-plus';
	import UserRoundPlus from '@lucide/svelte/icons/user-round-plus';
	import {
		AREA_DIREITO_OPTIONS,
		SUB_AREA_DIREITO_ADMINISTRATIVO_OPTIONS,
		SUB_AREA_DIREITO_CIVEL_OPTIONS
	} from '#lib/constants/index.ts';
	import { toast } from 'svelte-sonner';
	import { api } from '#lib/api-client.ts';
	import { get } from 'svelte/store';
	import { onMount, tick } from 'svelte';
	import { page } from '$app/state';
	import { receberAtendidoNovo } from '#lib/utils/atendido-novo.ts';

	let {
		data,
		isCreateMode = false,
		orientacaoId,
		onUpdate,
		hideSubmitButton = false,
		orientacao,
		assistencias
	}: {
		data: SuperValidated<Infer<OrientacaoJuridicaCreateFormSchema>>;
		isCreateMode?: boolean;
		orientacaoId?: number;
		onUpdate?: (responseData: any) => void;
		hideSubmitButton?: boolean;
		orientacao?: any;
		/** Encaminhamentos, só para leitura (edição). */
		assistencias?: ListAssistenciaJudiciaria[];
	} = $props();

	const form = superForm(data, {
		SPA: true,
		dataType: 'json',
		validators: zod4Client(orientacaoJuridicaCreateFormSchema),
		resetForm: false,
		onUpdate: async ({ form, result }) => {
			try {
				if (result.type === 'failure') {
					toast.error('Por favor resolva os erros de preenchimento');
					return;
				}

				const targetOrientacaoId = orientacaoId ?? orientacao?.id;

				const response = isCreateMode
					? await api.post<OrientacaoJuridica>('orientacao_juridica', form.data)
					: await api.put<OrientacaoJuridica>(
							`orientacao_juridica/${targetOrientacaoId}`,
							form.data
						);

				rascunho.apagar();
				toast.success(
					isCreateMode
						? 'Orientação jurídica criada com sucesso!'
						: 'Orientação jurídica atualizada com sucesso!'
				);

				onUpdate?.(response);

				// After creating or editing, land on the record's detail page so the
				// user can review what they just saved (issue: redirect to view).
				await aposSalvar(`/plantao/orientacoes-juridicas/${response.id}`);
			} catch (error) {
				console.error('Orientacao juridica form error:', error);
				toast.error(
					mensagemDeErro(error, 'Erro ao salvar orientação jurídica. Por favor, tente novamente.')
				);
			}
		}
	});

	const { form: formData, enhance } = form;

	let selectedAtendidos = $state<Atendido[]>(orientacao?.atendidos || []);

	const rascunho = usarRascunho({
		nome: `orientacao:${orientacaoId ?? orientacao?.id ?? 'nova'}`,
		ler: () => ({
			...$formData,
			atendidos: selectedAtendidos.map(({ id, nome }) => ({ id, nome })) as Atendido[]
		}),
		restaurar: ({ atendidos, ...dados }) => {
			$formData = { ...$formData, ...dados };
			if (atendidos) selectedAtendidos = atendidos;
		}
	});

	let showSubArea = $derived(
		$formData.area_direito === 'civel' || $formData.area_direito === 'administrativo'
	);
	let subAreaOptions = $derived(
		$formData.area_direito === 'civel'
			? SUB_AREA_DIREITO_CIVEL_OPTIONS
			: $formData.area_direito === 'administrativo'
				? SUB_AREA_DIREITO_ADMINISTRATIVO_OPTIONS
				: []
	);

	function handleAtendidosSelected(atendidos: Atendido[]) {
		selectedAtendidos = atendidos;
		$formData.atendidos_ids = atendidos.map((a) => a.id);
	}

	// Volta do atalho "Cadastrar novo atendido": associa o recém-criado. Espera um tick,
	// como o rascunho, para somar ao que ele restaurou em vez de ser sobrescrito.
	onMount(async () => {
		const novo = receberAtendidoNovo(page.url.pathname);
		if (!novo) return;
		await tick();
		if (!selectedAtendidos.some((a) => a.id === novo.id))
			handleAtendidosSelected([...selectedAtendidos, novo as Atendido]);
	});

	function removeAtendido(atendidoId: number) {
		selectedAtendidos = selectedAtendidos.filter((a) => a.id !== atendidoId);
		$formData.atendidos_ids = selectedAtendidos.map((a) => a.id);
	}
</script>

<form method="POST" use:enhance class="space-y-6">
	<AvisoRascunho {rascunho} />
	<!-- Mesma disposição do detalhe: descrição em 2 colunas, informações gerais ao lado, partes abaixo. -->
	<div class="grid gap-6 md:grid-cols-3">
		<Card.Root class="min-w-0 md:col-span-2" data-testid="card-descricao">
			<Card.Header>
				<Card.Title>Descrição</Card.Title>
			</Card.Header>
			<Card.Content>
				<SimpleEditorRico
					label="Descrição"
					rotuloOculto
					name="descricao"
					{form}
					bind:value={$formData.descricao}
					placeholder="Descreva detalhadamente a orientação jurídica prestada..."
				/>
			</Card.Content>
		</Card.Root>

		<Card.Root class="min-w-0" data-testid="card-informacoes">
			<Card.Header>
				<Card.Title>Informações gerais</Card.Title>
			</Card.Header>
			<Card.Content class="grid gap-4">
				<SimpleSelect
					label="Área do Direito"
					name="area_direito"
					{form}
					bind:value={$formData.area_direito}
					options={AREA_DIREITO_OPTIONS}
					placeholder="Selecione a área do direito"
				/>

				{#if showSubArea}
					<SimpleSelect
						label="Sub-área"
						name="sub_area"
						{form}
						bind:value={$formData.sub_area}
						options={subAreaOptions}
						placeholder="Selecione a sub-área"
					/>
				{/if}
			</Card.Content>
		</Card.Root>
	</div>

	<Card.Root data-testid="card-partes">
		<Card.Header>
			<Card.Title>Partes Envolvidas</Card.Title>
			<Card.Description>
				Selecione os atendidos relacionados a esta orientação jurídica
			</Card.Description>
		</Card.Header>
		<Card.Content class="space-y-4">
			<div class="flex flex-wrap gap-2">
				<!-- Envolto: o campo oculto do seletor não pode virar item do flex (gap sobrando). -->
				<div>
					<AtendidoSelectorDialog
						{form}
						name="atendidos_ids"
						bind:selectedAtendidosIds={$formData.atendidos_ids}
						onSelect={handleAtendidosSelected}
					>
						{#snippet trigger()}
							<UserPlus class="mr-2 h-4 w-4" />
							Adicionar Atendidos
						{/snippet}
					</AtendidoSelectorDialog>
				</div>
				<Button
					variant="outline"
					href="/plantao/atendidos-assistidos/novo-atendido?retorno={encodeURIComponent(
						page.url.pathname
					)}"
				>
					<UserRoundPlus class="mr-2 h-4 w-4" />
					Cadastrar novo atendido
				</Button>
			</div>

			{#if selectedAtendidos.length > 0}
				<div class="space-y-2">
					<p class="text-sm font-medium">
						{selectedAtendidos.length} atendido(s) selecionado(s):
					</p>
					<div class="flex flex-wrap gap-2">
						{#each selectedAtendidos as atendido (atendido.id)}
							<Badge variant="secondary" class="py-1 pr-1 pl-3">
								<span class="mr-2">{atendido.nome}</span>
								<Button
									variant="ghost"
									size="sm"
									class="h-4 w-4 p-0 hover:bg-transparent"
									onclick={() => removeAtendido(atendido.id)}
									type="button"
								>
									<X class="h-3 w-3" />
								</Button>
							</Badge>
						{/each}
					</div>
				</div>
			{:else}
				<p class="text-sm text-muted-foreground">Nenhum atendido selecionado</p>
			{/if}
		</Card.Content>
	</Card.Root>

	{#if assistencias}
		<CardAssistencias {assistencias} />
	{/if}

	{#if !hideSubmitButton}
		<div class="flex justify-end gap-4">
			<BotaoVoltar
				padrao={orientacaoId
					? `/plantao/orientacoes-juridicas/${orientacaoId}`
					: '/plantao/orientacoes-juridicas'}
				onclick={() => rascunho.apagar()}
			>
				Cancelar
			</BotaoVoltar>
			<Button type="submit">
				{isCreateMode ? 'Criar Orientação Jurídica' : 'Salvar Alterações'}
			</Button>
		</div>
	{/if}
</form>
