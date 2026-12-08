<script lang="ts">
	import AvisoRascunho from '#lib/components/forms/aviso-rascunho.svelte';
	import { usarRascunho } from '#lib/forms/rascunho.svelte.ts';
	import { formatarCnj } from '#lib/utils/cnj.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import * as Form from '#lib/components/ui/form/index.js';
	import { Button } from '#lib/components/ui/button/index.ts';
	import {
		FormSection,
		SimpleInput,
		SimpleSelect,
		SimpleTextArea
	} from '#lib/components/forms/index.ts';
	import { processoCreateFormSchema } from './schemas/processo-schema';
	import { superForm, type Infer, type SuperValidated } from 'sveltekit-superforms';
	import SimpleCurrencyInput from '#lib/components/forms/simple-currency-input.svelte';
	import { zod4Client } from 'sveltekit-superforms/adapters';
	import { api } from '#lib/api-client.ts';
	import { toast } from 'svelte-sonner';
	import { goto } from '$app/navigation';
	import { get } from 'svelte/store';
	import type { Caso } from '#lib/types/index.ts';
	import type { Snippet } from 'svelte';
	import type { ParteEditavel } from '#lib/components/processos/partes-editor.svelte';

	let {
		data,
		onUpdate,
		onError,
		onCancel,
		isCreateMode = true,
		casoId,
		processoId,
		salvar,
		extra,
		partes = $bindable()
	}: {
		data: SuperValidated<Infer<typeof processoCreateFormSchema>>;
		isCreateMode?: boolean;
		casoId?: number;
		processoId?: number;
		onUpdate?: (data: any) => void;
		onError?: (error: any) => void;
		onCancel?: () => void;
		/** Envio próprio; sem ele, cria pela rota do caso e edita por `/api/processos/<id>`. */
		salvar?: (dados: Infer<typeof processoCreateFormSchema>) => Promise<{ id: number }>;
		/** Seção extra antes dos botões (partes do processo sem caso). */
		extra?: Snippet;
		/** Partes editadas em `extra`: entram no rascunho (inclusive a parte nova pendente). */
		partes?: ParteEditavel[];
	} = $props();

	const processoForm = superForm(data, {
		SPA: true,
		dataType: 'json',
		validators: zod4Client(processoCreateFormSchema),
		resetForm: false,
		taintedMessage: 'Tem certeza que deseja sair? Você perderá qualquer alteração não salva.',
		onUpdate: async ({ form, result }) => {
			try {
				if (result.type === 'failure') {
					toast.error('Por favor resolva os erros de preenchimento');
					return;
				}

				const response = salvar
					? await salvar(form.data)
					: isCreateMode
						? await api.post<Caso>(`caso/${casoId}/processos`, form.data)
						: await api.put<Caso>(`processos/${processoId}`, form.data);

				rascunho.apagar();
				toast.success(
					isCreateMode ? 'Processo criado com sucesso!' : 'Processo atualizado com sucesso!'
				);

				if (onUpdate) {
					onUpdate(response);
				} else {
					await goto(`/processos/${response.id}`, { refreshAll: true });
				}
			} catch (error) {
				console.error('Processo form error:', error);
				toast.error(mensagemDeErro(error, 'Erro ao salvar processo. Por favor, tente novamente.'));
				onError?.(error);
			}
		}
	});

	const { form: formData, enhance, submitting } = processoForm;

	const rascunho = usarRascunho({
		nome: `processo:${processoId ?? `novo:${casoId ?? ''}`}`,
		ler: () => ({ ...$formData, ...(partes ? { partes } : {}) }),
		restaurar: ({ partes: restauradas, ...dados }) => {
			$formData = { ...$formData, ...dados };
			if (restauradas && partes) partes = restauradas as ParteEditavel[];
		}
	});

	const especieOptions = [
		{ value: 'Ação', label: 'Ação' },
		{ value: 'Recurso', label: 'Recurso' },
		{ value: 'Mandado de Segurança', label: 'Mandado de Segurança' },
		{ value: 'Habeas Corpus', label: 'Habeas Corpus' },
		{ value: 'Execução', label: 'Execução' },
		{ value: 'Embargos', label: 'Embargos' },
		{ value: 'Apelação', label: 'Apelação' },
		{ value: 'Agravo', label: 'Agravo' },
		{ value: 'Outros', label: 'Outros' }
	].sort((a, b) => a.label.localeCompare(b.label, 'pt-BR'));

	const probabilidadeOptions = [
		{ value: 'Alta', label: 'Alta' },
		{ value: 'Média', label: 'Média' },
		{ value: 'Baixa', label: 'Baixa' }
	];

	const posicaoAssistidoOptions = [
		{ value: 'Autor', label: 'Autor' },
		{ value: 'Réu', label: 'Réu' },
		{ value: 'Interessado', label: 'Interessado' },
		{ value: 'Terceiro', label: 'Terceiro' }
	];
</script>

<form method="POST" use:enhance class="space-y-8">
	<AvisoRascunho {rascunho} />
	<FormSection
		title="Dados do Processo"
		description="Informações principais sobre o processo"
		columns="2"
	>
		<SimpleSelect
			label="Espécie"
			name="especie"
			form={processoForm}
			bind:value={$formData.especie}
			options={especieOptions}
			placeholder="Selecione a espécie"
		/>

		<SimpleInput
			label="Número"
			name="numero"
			form={processoForm}
			bind:value={() => $formData.numero ?? '', (v: string) => ($formData.numero = formatarCnj(v))}
			placeholder="0000000-00.0000.0.00.0000"
			type="text"
		/>

		<SimpleInput
			label="Vara"
			name="vara"
			form={processoForm}
			bind:value={$formData.vara}
			placeholder="Vara responsável"
		/>

		<SimpleInput
			label="Link"
			name="link"
			form={processoForm}
			bind:value={$formData.link}
			placeholder="Link para o processo (opcional)"
		/>

		<SimpleSelect
			label="Probabilidade de Sucesso"
			name="probabilidade"
			form={processoForm}
			bind:value={$formData.probabilidade}
			options={probabilidadeOptions}
			placeholder="Selecione a probabilidade"
		/>

		<SimpleSelect
			label="Posição do Assistido"
			name="posicao_assistido"
			form={processoForm}
			bind:value={$formData.posicao_assistido}
			options={posicaoAssistidoOptions}
			placeholder="Selecione a posição"
		/>
	</FormSection>

	<FormSection title="Valores" description="Valores relacionados ao processo" columns="2">
		<SimpleCurrencyInput
			label="Valor da Causa Inicial"
			name="valor_causa_inicial"
			form={processoForm}
			bind:value={$formData.valor_causa_inicial}
		/>

		<SimpleCurrencyInput
			label="Valor da Causa Atual"
			name="valor_causa_atual"
			form={processoForm}
			bind:value={$formData.valor_causa_atual}
		/>
	</FormSection>

	<FormSection title="Datas" description="Datas importantes do processo" columns="2">
		<SimpleInput
			label="Data de Distribuição"
			name="data_distribuicao"
			form={processoForm}
			bind:value={$formData.data_distribuicao}
			placeholder="Data de distribuição"
			type="date"
		/>

		<SimpleInput
			label="Data de Trânsito em Julgado"
			name="data_transito_em_julgado"
			form={processoForm}
			bind:value={$formData.data_transito_em_julgado}
			placeholder="Data de trânsito em julgado"
			type="date"
		/>
	</FormSection>

	<FormSection title="Detalhes" description="Informações adicionais do processo" columns="1">
		<SimpleTextArea
			label="Identificação"
			name="identificacao"
			form={processoForm}
			bind:value={$formData.identificacao}
			placeholder="Identificação do processo..."
			rows={3}
		/>

		<SimpleTextArea
			label="Observações"
			name="obs"
			form={processoForm}
			bind:value={$formData.obs}
			placeholder="Observações adicionais..."
			rows={4}
		/>
	</FormSection>

	{@render extra?.()}

	<div class="flex items-center justify-between border-t border-border pt-6">
		<Button type="button" variant="outline" onclick={() => (rascunho.apagar(), onCancel?.())}>
			Cancelar
		</Button>
		<div class="flex gap-3">
			<Form.Button class="min-w-[140px]" disabled={$submitting}>
				{$submitting ? 'Salvando...' : isCreateMode ? 'Criar Processo' : 'Salvar Alterações'}
			</Form.Button>
		</div>
	</div>
</form>
