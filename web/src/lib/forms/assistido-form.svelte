<script lang="ts">
	import { aposSalvar } from '#lib/navegacao.ts';
	import BotaoVoltar from '#lib/components/botao-voltar.svelte';
	import AvisoRascunho from '#lib/components/forms/aviso-rascunho.svelte';
	import { usarRascunho } from '#lib/forms/rascunho.svelte.ts';
	import DadosJuridicosForm from './dados-juridicos-form.svelte';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { superForm } from 'sveltekit-superforms';
	import { zod4Client } from 'sveltekit-superforms/adapters';
	import {
		assistidoCreateFormSchema,
		type AssistidoCreateFormData
	} from './schemas/assistido-schema';
	import { SimpleInput, SimpleSelect, SimpleTextArea } from '#lib/components/forms/index.ts';
	import SimpleCurrencyInput from '#lib/components/forms/simple-currency-input.svelte';
	import { Button } from '#lib/components/ui/button/index.ts';
	import * as Card from '#lib/components/ui/card/index.ts';
	import { api } from '#lib/api-client.ts';
	import { toast } from 'svelte-sonner';
	import type { Atendido } from '#lib/types/index.ts';

	let {
		data,
		atendidoId,
		onError,
		onUpdate,
		isAssistido = false,
		pessoaJuridica = false
	}: {
		data: any;
		atendidoId?: number;
		onError?: (error: any) => void;
		onUpdate?: (responseData: any) => void;
		isAssistido?: boolean;
		pessoaJuridica?: boolean;
	} = $props();

	const form = superForm<AssistidoCreateFormData>(data, {
		SPA: true,
		dataType: 'json',
		validators: zod4Client(assistidoCreateFormSchema),
		onUpdate: async ({ form, result }) => {
			try {
				if (result.type === 'failure') {
					toast.error('Por favor resolva os erros de preenchimento');
					return;
				}

				const response = isAssistido
					? await api.put<Atendido>(`atendido/${atendidoId}/assistido`, form.data)
					: await api.post<Atendido>(`atendido/${atendidoId}/tornar-assistido`, form.data);

				rascunho.apagar();
				toast.success(
					isAssistido
						? 'Assistido atualizado com sucesso!'
						: 'Atendido convertido em assistido com sucesso!'
				);

				if (onUpdate) {
					onUpdate(response);
				} else {
					await aposSalvar('/plantao/atendidos-assistidos');
				}
			} catch (error) {
				console.error('Assistido form error:', error);
				toast.error(mensagemDeErro(error, 'Erro ao salvar assistido. Por favor, tente novamente.'));
				onError?.(error);
			}
		}
	});

	const { form: formData, enhance } = form;

	const rascunho = usarRascunho({
		nome: `assistido:${atendidoId}`,
		ler: () => $formData,
		restaurar: (dados) => ($formData = { ...$formData, ...dados })
	});

	let showBeneficioDetails = $derived(
		$formData.beneficio && $formData.beneficio !== 'nao' && $formData.beneficio !== 'nao_info'
	);
	let showVeiculosDetails = $derived($formData.possui_veiculos);
	let showDoencaDetails = $derived($formData.doenca_grave_familia === 'sim');
	let showImoveisQuantidade = $derived($formData.possui_outros_imoveis);
</script>

<form method="POST" use:enhance class="space-y-6">
	<AvisoRascunho {rascunho} />
	{#if pessoaJuridica && $formData.assistido_pessoa_juridica}
		<DadosJuridicosForm {form} bind:dados={$formData.assistido_pessoa_juridica} />
	{/if}
	<Card.Root>
		<Card.Header>
			<Card.Title>Dados Pessoais</Card.Title>
		</Card.Header>
		<Card.Content class="grid gap-4 md:grid-cols-2">
			<SimpleSelect
				label="Sexo"
				name="sexo"
				{form}
				bind:value={$formData.sexo}
				options={[
					{ value: 'M', label: 'Masculino' },
					{ value: 'F', label: 'Feminino' },
					{ value: 'O', label: 'Outro' }
				]}
				placeholder="Selecione"
			/>

			<SimpleInput
				label="RG"
				name="rg"
				{form}
				bind:value={$formData.rg}
				placeholder="Digite o RG"
			/>

			<SimpleInput
				label="Profissão"
				name="profissao"
				{form}
				bind:value={$formData.profissao}
				placeholder="Digite a profissão"
			/>

			<SimpleSelect
				label="Raça/Cor"
				name="raca"
				{form}
				bind:value={$formData.raca}
				options={[
					{ value: 'indigena', label: 'Indígena' },
					{ value: 'preta', label: 'Preta' },
					{ value: 'parda', label: 'Parda' },
					{ value: 'amarela', label: 'Amarela' },
					{ value: 'branca', label: 'Branca' },
					{ value: 'nao_declarado', label: 'Prefere não declarar' }
				]}
				placeholder="Selecione"
			/>

			<SimpleSelect
				label="Grau de Instrução"
				name="grau_instrucao"
				{form}
				bind:value={$formData.grau_instrucao}
				options={[
					{ value: 'nao_frequentou', label: 'Não frequentou a escola' },
					{ value: 'infantil_inc', label: 'Educação infantil incompleta' },
					{ value: 'infantil_comp', label: 'Educação infantil completa' },
					{ value: 'fundamental1_inc', label: 'Fundamental 1° ao 5° ano incompleto' },
					{ value: 'fundamental1_comp', label: 'Fundamental 1° ao 5° ano completo' },
					{ value: 'fundamental2_inc', label: 'Fundamental 6° ao 9° ano incompleto' },
					{ value: 'fundamental2_comp', label: 'Fundamental 6° ao 9° ano completo' },
					{ value: 'medio_inc', label: 'Ensino médio incompleto' },
					{ value: 'medio_comp', label: 'Ensino médio completo' },
					{ value: 'tecnico_inc', label: 'Curso técnico incompleto' },
					{ value: 'tecnico_comp', label: 'Curso técnico completo' },
					{ value: 'superior_inc', label: 'Ensino superior incompleto' },
					{ value: 'superior_comp', label: 'Ensino superior completo' },
					{ value: 'nao_info', label: 'Não informou' }
				]}
				placeholder="Selecione"
			/>
		</Card.Content>
	</Card.Root>

	<Card.Root>
		<Card.Header>
			<Card.Title>Informações Financeiras</Card.Title>
		</Card.Header>
		<Card.Content class="grid gap-4 md:grid-cols-2">
			<SimpleCurrencyInput
				label="Salário (R$)"
				name="salario"
				{form}
				bind:value={$formData.salario}
			/>

			<SimpleCurrencyInput
				label="Renda Familiar (R$)"
				name="renda_familiar"
				{form}
				bind:value={$formData.renda_familiar}
			/>

			<SimpleSelect
				label="Benefício"
				name="beneficio"
				{form}
				bind:value={$formData.beneficio}
				options={[
					{ value: 'ben_prestacao_continuada', label: 'Benefício de prestação continuada' },
					{ value: 'renda_basica', label: 'Renda Básica' },
					{ value: 'bolsa_escola', label: 'Bolsa escola' },
					{ value: 'bolsa_moradia', label: 'Bolsa moradia' },
					{ value: 'cesta_basica', label: 'Cesta básica' },
					{ value: 'valegas', label: 'Vale Gás' },
					{ value: 'nao', label: 'Não' },
					{ value: 'outro', label: 'Outro' },
					{ value: 'nao_info', label: 'Não informou' }
				]}
				placeholder="Selecione"
			/>

			{#if showBeneficioDetails}
				<SimpleInput
					label="Qual benefício?"
					name="qual_beneficio"
					{form}
					bind:value={$formData.qual_beneficio}
					placeholder="Especifique"
				/>
			{/if}

			<SimpleSelect
				label="Contribui com INSS?"
				name="contribui_inss"
				{form}
				bind:value={$formData.contribui_inss}
				options={[
					{ value: 'sim', label: 'Sim' },
					{ value: 'enq_trabalhava', label: 'Enquanto trabalhava' },
					{ value: 'nao', label: 'Não' },
					{ value: 'nao_info', label: 'Não informou' }
				]}
				placeholder="Selecione"
			/>

			<SimpleSelect
				label="Participação na Renda"
				name="participacao_renda"
				{form}
				bind:value={$formData.participacao_renda}
				options={[
					{ value: 'principal', label: 'Principal responsável' },
					{ value: 'contribuinte', label: 'Contribuinte' },
					{ value: 'dependente', label: 'Dependente' }
				]}
				placeholder="Selecione"
			/>

			<SimpleInput
				label="Quantidade de Pessoas na Moradia"
				name="qtd_pessoas_moradia"
				type="number"
				{form}
				bind:value={$formData.qtd_pessoas_moradia}
				placeholder="1"
			/>
		</Card.Content>
	</Card.Root>

	<Card.Root>
		<Card.Header>
			<Card.Title>Moradia e Patrimônio</Card.Title>
		</Card.Header>
		<Card.Content class="grid gap-4">
			<SimpleSelect
				label="Tipo de Moradia"
				name="tipo_moradia"
				{form}
				bind:value={$formData.tipo_moradia}
				options={[
					{ value: 'propria_quitada', label: 'Própria quitada' },
					{ value: 'propria_financiada', label: 'Própria financiada' },
					{ value: 'moradia_cedida', label: 'Cedida' },
					{ value: 'ocupada_irregular', label: 'Ocupada/Irregular' },
					{ value: 'em_construcao', label: 'Em construção' },
					{ value: 'alugada', label: 'Alugada' },
					{ value: 'parentes_amigos', label: 'Casa de parentes ou amigos' },
					{ value: 'situacao_rua', label: 'Situação de rua' }
				]}
				placeholder="Selecione"
			/>

			<div class="flex items-center space-x-2">
				<input
					type="checkbox"
					id="possui_outros_imoveis"
					bind:checked={$formData.possui_outros_imoveis}
					class="h-4 w-4 rounded border-gray-300"
				/>
				<label
					for="possui_outros_imoveis"
					class="text-sm leading-none font-medium peer-disabled:cursor-not-allowed peer-disabled:opacity-70"
				>
					Possui outros imóveis?
				</label>
			</div>

			{#if showImoveisQuantidade}
				<SimpleInput
					label="Quantos imóveis?"
					name="quantos_imoveis"
					type="number"
					{form}
					bind:value={$formData.quantos_imoveis}
					placeholder="0"
				/>
			{/if}

			<div class="flex items-center space-x-2">
				<input
					type="checkbox"
					id="possui_veiculos"
					bind:checked={$formData.possui_veiculos}
					class="h-4 w-4 rounded border-gray-300"
				/>
				<label
					for="possui_veiculos"
					class="text-sm leading-none font-medium peer-disabled:cursor-not-allowed peer-disabled:opacity-70"
				>
					Possui veículos?
				</label>
			</div>

			{#if showVeiculosDetails}
				<div class="grid gap-4 border-l-4 border-primary pl-4 md:grid-cols-2">
					<SimpleInput
						label="Quantos veículos?"
						name="quantos_veiculos"
						type="number"
						{form}
						bind:value={$formData.quantos_veiculos}
						placeholder="0"
					/>

					<SimpleInput
						label="Ano do(s) veículo(s)"
						name="ano_veiculo"
						{form}
						bind:value={$formData.ano_veiculo}
						placeholder="Ex: 2020"
					/>

					<div class="md:col-span-2">
						<SimpleTextArea
							label="Observações sobre veículos"
							name="possui_veiculos_obs"
							{form}
							bind:value={$formData.possui_veiculos_obs}
							placeholder="Marca, modelo, estado, etc..."
						/>
					</div>
				</div>
			{/if}
		</Card.Content>
	</Card.Root>

	<Card.Root>
		<Card.Header>
			<Card.Title>Saúde</Card.Title>
		</Card.Header>
		<Card.Content class="grid gap-4">
			<SimpleSelect
				label="Há doença grave na família?"
				name="doenca_grave_familia"
				{form}
				bind:value={$formData.doenca_grave_familia}
				options={[
					{ value: 'sim', label: 'Sim' },
					{ value: 'nao', label: 'Não' }
				]}
				placeholder="Selecione"
			/>

			{#if showDoencaDetails}
				<div class="grid gap-4 border-l-4 border-destructive pl-4 md:grid-cols-2">
					<SimpleSelect
						label="Quem é a pessoa doente?"
						name="pessoa_doente"
						{form}
						bind:value={$formData.pessoa_doente}
						options={[
							{ value: 'propria_pessoa', label: 'Própria pessoa' },
							{ value: 'companheira_companheiro', label: 'Cônjuge ou Companheiro(a)' },
							{ value: 'filhos', label: 'Filhos' },
							{ value: 'pais', label: 'Pais' },
							{ value: 'avos', label: 'Avós' },
							{ value: 'sogros', label: 'Sogros' },
							{ value: 'outros', label: 'Outros' }
						]}
						placeholder="Selecione"
					/>

					<SimpleCurrencyInput
						label="Gastos com Medicação (R$)"
						name="gastos_medicacao"
						{form}
						bind:value={$formData.gastos_medicacao}
					/>

					<div class="md:col-span-2">
						<SimpleTextArea
							label="Observações sobre a doença"
							name="pessoa_doente_obs"
							{form}
							bind:value={$formData.pessoa_doente_obs}
							placeholder="Detalhes sobre a doença, tratamento, etc..."
						/>
					</div>
				</div>
			{/if}
		</Card.Content>
	</Card.Root>

	<Card.Root>
		<Card.Header>
			<Card.Title>Observações Gerais</Card.Title>
		</Card.Header>
		<Card.Content>
			<SimpleTextArea
				label="Observações"
				name="obs"
				{form}
				bind:value={$formData.obs}
				placeholder="Observações gerais sobre o assistido..."
			/>
		</Card.Content>
	</Card.Root>

	{#if isAssistido}
		<input type="hidden" name="isAssistido" value="true" />
	{/if}

	<div class="flex justify-end gap-4">
		<BotaoVoltar padrao="/plantao/atendidos-assistidos" onclick={() => rascunho.apagar()}>
			Cancelar
		</BotaoVoltar>
		<Button type="submit">Salvar {isAssistido ? 'Alterações' : 'Assistido'}</Button>
	</div>
</form>
