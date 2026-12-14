<script lang="ts">
	import { aposSalvar } from '#lib/navegacao.ts';
	import BotaoVoltar from '#lib/components/botao-voltar.svelte';
	import AvisoRascunho from '#lib/components/forms/aviso-rascunho.svelte';
	import { usarRascunho } from '#lib/forms/rascunho.svelte.ts';
	import { untrack } from 'svelte';
	import { avisarErro } from '#lib/utils/erros.ts';
	import { superForm } from 'sveltekit-superforms';
	import { zod4Client } from 'sveltekit-superforms/adapters';
	import { atendidoCreateFormSchema, legacyEditSchema } from './schemas/atendido-schema';
	import {
		SimpleInput,
		MaskedInput,
		SimpleSelect,
		SimpleTextArea,
		SimpleDatePicker
	} from '#lib/components/forms/index.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import * as Card from '#lib/components/ui/card/index.ts';
	import { fetchCepData } from '#lib/utils/cep.ts';
	import { toast } from 'svelte-sonner';
	import { api } from '#lib/api-client.ts';
	import type { Atendido } from '#lib/types/index.ts';
	import { siglaNpj, vinculoInstituicao } from '#lib/utils/npj.ts';

	let {
		data,
		isCreateMode = false,
		atendidoId,
		onError,
		onUpdate,
		legacyOriginal,
		hideSubmitButton = false,
		cancelarPara = '/plantao/atendidos-assistidos'
	}: {
		data: any;
		isCreateMode?: boolean;
		atendidoId?: number;
		onError?: (error: any) => void;
		onUpdate?: (responseData: any) => void;
		hideSubmitButton?: boolean;
		legacyOriginal?: Record<string, unknown>;
		/** Destino do Cancelar quando não há tela anterior do app. */
		cancelarPara?: string;
	} = $props();

	const original = untrack(() => legacyOriginal);
	const originalCheck = original ? atendidoCreateFormSchema.safeParse(original) : null;
	const pendingFields =
		originalCheck && !originalCheck.success
			? [...new Set(originalCheck.error.issues.map((i) => String(i.path[0])))].filter((f) =>
					['cpf', 'cnpj', 'procurou_outro_local', 'pj_constituida'].includes(f)
				)
			: [];
	const pendingLabels: Record<string, string> = {
		cpf: 'CPF',
		cnpj: 'CNPJ',
		procurou_outro_local: 'Procurou outro local?',
		pj_constituida: 'PJ constituída?'
	};
	const form = superForm(data, {
		SPA: true,
		resetForm: false,
		validators: zod4Client(original ? legacyEditSchema(original) : atendidoCreateFormSchema),
		onUpdate: async ({ form, result }) => {
			try {
				if (result.type === 'failure') {
					toast.error('Por favor resolva os erros de preenchimento');
					return;
				}

				const payload = { ...form.data };
				// Preservar inclusive null e valores legados sem normalizações implícitas.
				if (original)
					for (const field of ['cpf', 'cnpj', 'procurou_outro_local', 'pj_constituida']) {
						if ((payload[field] ?? '') === (original[field] ?? '')) delete payload[field];
					}
				const response = isCreateMode
					? await api.post<Atendido>('atendido', form.data)
					: await api.put<Atendido>(`atendido/${atendidoId}`, payload);

				rascunho.apagar();
				toast.success(
					isCreateMode ? 'Atendido criado com sucesso!' : 'Atendido atualizado com sucesso!'
				);

				// Use custom onUpdate callback if provided, otherwise default redirect
				if (onUpdate) {
					onUpdate(response);
				} else {
					await aposSalvar(`/plantao/atendidos-assistidos/${response.id}`);
				}
			} catch (error) {
				console.error('Atendido form error:', error);
				avisarErro(
					error,
					'Erro ao salvar atendido. Por favor, tente novamente.',
					(id) => `/plantao/atendidos-assistidos/${id}`
				);
				onError?.(error);
			}
		}
	});

	const { form: formData, enhance } = form;

	const rascunho = usarRascunho({
		nome: `atendido:${atendidoId ?? 'novo'}`,
		ler: () => $formData,
		restaurar: (dados) => ($formData = { ...$formData, ...dados })
	});

	// "Pretende constituir PJ" era texto livre: a resposta antiga fica, mas é apontada.
	const respostaAntigaPretende = $derived(
		$formData.pretende_constituir_pj &&
			!['sim', 'nao', 'talvez'].includes($formData.pretende_constituir_pj)
			? $formData.pretende_constituir_pj
			: null
	);

	let showRepresentanteLegal = $derived(
		$formData.pj_constituida === 'sim' && $formData.repres_legal === false
	);

	let isLoadingCep = $state(false);
	// Seed the last-looked-up CEP to avoid refetching when editing an existing atendido.
	let lastCepLookup = $state(($formData.cep ?? '').replace(/\D/g, ''));

	$effect(() => {
		const cep = $formData.cep;
		if (!cep) {
			return;
		}

		const cleanCep = cep.replace(/\D/g, '');

		// Only trigger lookup when we have exactly 8 digits and it's different from last lookup
		if (cleanCep.length === 8 && cleanCep !== lastCepLookup) {
			handleCepLookup(cleanCep);
		}
	});

	async function handleCepLookup(cleanCep: string) {
		if (isLoadingCep) return;

		lastCepLookup = cleanCep;
		isLoadingCep = true;

		const result = await fetchCepData(cleanCep);

		isLoadingCep = false;

		if (result.success && result.data) {
			$formData.logradouro = result.data.logradouro;
			$formData.bairro = result.data.bairro;
			$formData.cidade = result.data.cidade;
			$formData.estado = result.data.estado;

			toast.success('Endereço preenchido automaticamente!');
		} else {
			toast.error(result.error || 'Erro ao buscar CEP. Preencha manualmente.');
		}
	}
</script>

{#if pendingFields.length}
	<p class="mb-4 text-sm text-muted-foreground" role="note">
		Pendências do cadastro antigo: {pendingFields.map((f) => pendingLabels[f]).join(', ')}. Você
		pode editar outros campos preservando essas pendências. Ao corrigir esses dados, informe valores
		válidos. Respostas ausentes não serão preenchidas automaticamente.
	</p>
{/if}
<form method="POST" use:enhance class="space-y-6">
	<AvisoRascunho {rascunho} />
	<Card.Root>
		<Card.Header>
			<Card.Title>Dados Pessoais</Card.Title>
		</Card.Header>
		<Card.Content class="grid gap-4 md:grid-cols-2">
			<div class="md:col-span-2">
				<SimpleInput
					label="Nome Completo"
					name="nome"
					{form}
					bind:value={$formData.nome}
					placeholder="Digite o nome completo"
				/>
			</div>

			<SimpleDatePicker
				label="Data de Nascimento"
				name="data_nascimento"
				{form}
				bind:value={$formData.data_nascimento}
			/>

			<MaskedInput
				label="CPF (opcional)"
				name="cpf"
				{form}
				bind:value={$formData.cpf}
				placeholder="000.000.000-00"
				maskType="cpf"
			/>

			<MaskedInput
				label="CNPJ (opcional)"
				name="cnpj"
				{form}
				bind:value={$formData.cnpj}
				placeholder="00.000.000/0000-00"
				maskType="cnpj"
			/>

			<SimpleSelect
				label="Estado Civil"
				name="estado_civil"
				{form}
				bind:value={$formData.estado_civil}
				options={[
					{ value: 'solteiro', label: 'Solteiro' },
					{ value: 'casado', label: 'Casado' },
					{ value: 'divorciado', label: 'Divorciado' },
					{ value: 'separado', label: 'Separado' },
					{ value: 'uniao', label: 'União estável' },
					{ value: 'viuvo', label: 'Viúvo' }
				]}
				placeholder="Selecione"
			/>

			<MaskedInput
				label="Telefone"
				name="telefone"
				type="tel"
				autocomplete="tel"
				{form}
				bind:value={$formData.telefone}
				placeholder="(00) 0000-0000"
				maskType="phone"
			/>

			<MaskedInput
				label="Celular"
				name="celular"
				type="tel"
				autocomplete="tel"
				{form}
				bind:value={$formData.celular}
				placeholder="(00) 00000-0000"
				maskType="cellphone"
			/>

			<SimpleInput
				label="E-mail (opcional)"
				name="email"
				{form}
				bind:value={$formData.email}
				placeholder="email@exemplo.com"
			/>
		</Card.Content>
	</Card.Root>

	<Card.Root>
		<Card.Header>
			<Card.Title>Endereço</Card.Title>
		</Card.Header>
		<Card.Content class="grid gap-4 md:grid-cols-2">
			<MaskedInput
				label="CEP"
				name="cep"
				{form}
				bind:value={$formData.cep}
				placeholder="00000-000"
				maskType="cep"
			/>

			<div class="md:col-span-2">
				<SimpleInput
					label="Logradouro"
					name="logradouro"
					{form}
					bind:value={$formData.logradouro}
					placeholder={isLoadingCep ? 'Buscando...' : 'Digite o logradouro'}
					disabled={isLoadingCep}
				/>
			</div>

			<SimpleInput
				label="Número (opcional)"
				name="numero"
				{form}
				bind:value={$formData.numero}
				placeholder="Nº"
			/>

			<SimpleInput
				label="Complemento"
				name="complemento"
				{form}
				bind:value={$formData.complemento}
				placeholder="Apto, Bloco, etc"
			/>

			<SimpleInput
				label="Bairro (opcional)"
				name="bairro"
				{form}
				bind:value={$formData.bairro}
				placeholder={isLoadingCep ? 'Buscando...' : 'Digite o bairro'}
				disabled={isLoadingCep}
			/>

			<SimpleInput
				label="Cidade"
				name="cidade"
				{form}
				bind:value={$formData.cidade}
				placeholder={isLoadingCep ? 'Buscando...' : 'Digite a cidade'}
				disabled={isLoadingCep}
			/>

			<SimpleInput
				label="Estado"
				name="estado"
				{form}
				bind:value={$formData.estado}
				placeholder={isLoadingCep ? 'Buscando...' : 'UF'}
				disabled={isLoadingCep}
			/>
		</Card.Content>
	</Card.Root>

	<Card.Root>
		<Card.Header>
			<Card.Title>Como conheceu {siglaNpj()}</Card.Title>
		</Card.Header>
		<Card.Content class="grid gap-4">
			<SimpleSelect
				label="Como conheceu"
				name="como_conheceu"
				{form}
				bind:value={$formData.como_conheceu}
				options={[
					{ value: 'assist', label: 'Assistidos/ex-assistidos' },
					{ value: 'integ', label: vinculoInstituicao() },
					{ value: 'orgaos_pub', label: 'Órgãos públicos' },
					{ value: 'meios_com', label: 'Meios de comunicação' },
					{ value: 'nucleos', label: 'Núcleos de prática jurídica' },
					{ value: 'conhec', label: 'Amigos, familiares ou conhecidos' },
					{ value: 'outros', label: 'Outros' }
				]}
				placeholder="Selecione"
			/>

			{#if $formData.como_conheceu === 'orgaos_pub'}
				<SimpleInput
					label="Indicação do Órgão (opcional)"
					name="indicacao_orgao"
					{form}
					bind:value={$formData.indicacao_orgao}
					placeholder="Qual órgão indicou?"
				/>
			{/if}

			<SimpleSelect
				label="Procurou outro local?"
				name="procurou_outro_local"
				{form}
				bind:value={$formData.procurou_outro_local}
				options={[
					{ value: 'sim', label: 'Sim' },
					{ value: 'nao', label: 'Não' }
				]}
				placeholder="Selecione"
			/>

			{#if $formData.procurou_outro_local === 'sim'}
				<SimpleInput
					label="Qual local procurou?"
					name="procurou_qual_local"
					{form}
					bind:value={$formData.procurou_qual_local}
					placeholder="Informe qual local"
				/>
			{/if}
		</Card.Content>
	</Card.Root>

	<Card.Root>
		<Card.Header>
			<Card.Title>Informações de Pessoa Jurídica</Card.Title>
		</Card.Header>
		<Card.Content class="grid gap-4">
			<SimpleSelect
				label="PJ Constituída?"
				name="pj_constituida"
				{form}
				bind:value={$formData.pj_constituida}
				options={[
					{ value: 'sim', label: 'Sim' },
					{ value: 'nao', label: 'Não' }
				]}
				placeholder="Selecione"
			/>

			{#if $formData.pj_constituida === 'sim'}
				<SimpleSelect
					label="O atendido é o representante?"
					name="repres_legal"
					{form}
					bind:value={
						() => ($formData.repres_legal == null ? '' : $formData.repres_legal ? 'sim' : 'nao'),
						(v: string) => ($formData.repres_legal = v === 'sim')
					}
					options={[
						{ value: 'sim', label: 'Sim' },
						{ value: 'nao', label: 'Não' }
					]}
					placeholder="Selecione"
				/>

				{#if showRepresentanteLegal}
					<div class="grid gap-4 border-l-4 border-primary pl-4 md:grid-cols-2">
						<div class="md:col-span-2">
							<SimpleInput
								label="Nome do Representante"
								name="nome_repres_legal"
								{form}
								bind:value={$formData.nome_repres_legal}
								placeholder="Nome completo"
							/>
						</div>

						<MaskedInput
							label="CPF do Representante (opcional)"
							name="cpf_repres_legal"
							{form}
							bind:value={$formData.cpf_repres_legal}
							placeholder="000.000.000-00"
							maskType="cpf"
						/>

						<SimpleInput
							label="RG do Representante (opcional)"
							name="rg_repres_legal"
							{form}
							bind:value={$formData.rg_repres_legal}
							placeholder="RG"
						/>

						<MaskedInput
							label="Contato do Representante (opcional)"
							name="contato_repres_legal"
							type="tel"
							{form}
							bind:value={$formData.contato_repres_legal}
							placeholder="(00) 00000-0000"
							maskType="cellphone"
						/>

						<SimpleDatePicker
							label="Data de Nascimento do Representante (opcional)"
							name="nascimento_repres_legal"
							{form}
							bind:value={$formData.nascimento_repres_legal}
						/>
					</div>
				{/if}
			{:else if $formData.pj_constituida === 'nao'}
				<SimpleSelect
					label="Pretende constituir PJ?"
					name="pretende_constituir_pj"
					{form}
					bind:value={$formData.pretende_constituir_pj}
					options={[
						{ value: 'sim', label: 'Sim' },
						{ value: 'nao', label: 'Não' },
						{ value: 'talvez', label: 'Talvez' }
					]}
					placeholder="Selecione"
				/>
				{#if respostaAntigaPretende}
					<p class="text-sm text-amber-700" role="note">
						Resposta do cadastro antigo: “{respostaAntigaPretende}”. Escolha Sim, Não ou Talvez.
					</p>
				{/if}
			{/if}
		</Card.Content>
	</Card.Root>

	<Card.Root>
		<Card.Header>
			<Card.Title>Observações</Card.Title>
		</Card.Header>
		<Card.Content>
			<SimpleTextArea
				label="Observações"
				name="obs"
				{form}
				bind:value={$formData.obs}
				placeholder="Observações gerais sobre o atendido..."
			/>
		</Card.Content>
	</Card.Root>

	{#if !hideSubmitButton}
		<div class="flex justify-end gap-4">
			<BotaoVoltar padrao={cancelarPara} onclick={() => rascunho.apagar()}>Cancelar</BotaoVoltar>
			<Button type="submit">
				{isCreateMode ? 'Criar Atendido' : 'Salvar Alterações'}
			</Button>
		</div>
	{/if}
</form>
