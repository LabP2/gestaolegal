<script lang="ts">
	import * as Dialog from '#lib/components/ui/dialog/index.ts';
	import ProcessoForm from '#lib/forms/processo-form.svelte';
	import PartesEditor, {
		partesParaApi,
		type ParteEditavel
	} from '#lib/components/processos/partes-editor.svelte';
	import { api } from '#lib/api-client.ts';
	import {
		ApiException,
		type Atendido,
		type Processo,
		type ProcessoDetalhe
	} from '#lib/types/index.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { toast } from 'svelte-sonner';
	import type { Infer, SuperValidated } from 'sveltekit-superforms';
	import type { ProcessoCreateFormSchema } from '#lib/forms/schemas/processo-schema.ts';
	import { toISODateInput } from '#lib/utils/date.ts';
	import { untrack } from 'svelte';

	let {
		casoId,
		processo,
		formData,
		clientes = [],
		open = $bindable(false),
		onSuccess
	}: {
		casoId: number;
		formData: SuperValidated<Infer<ProcessoCreateFormSchema>>;
		processo?: Processo;
		/** Atendidos do caso: entram como representados no processo novo. */
		clientes?: Atendido[];
		open?: boolean;
		onSuccess?: () => void | Promise<void>;
	} = $props();

	const POLO_DA_POSICAO: Record<string, ParteEditavel['polo']> = {
		autor: 'ativo',
		reu: 'passivo',
		réu: 'passivo',
		interessado: 'outro',
		terceiro: 'outro'
	};

	let partes = $state<ParteEditavel[]>([]);
	// Edição: as partes vêm do detalhe do processo (o item da lista do caso não as traz).
	let partesCarregadas = $state(false);
	// Remonta o formulário a cada abertura, não ao fechar: remontar no fechamento
	// criava um formulário novo durante a animação, que regravava o rascunho já salvo (#326).
	let aberturas = $state(0);
	$effect(() => {
		if (open) untrack(() => aberturas++);
	});
	$effect(() => {
		if (open && processo) carregarPartes(processo.id);
		if (open && !processo) {
			partes = clientes.map((c) => ({
				id_parte: null,
				id_atendido: c.id,
				nome: c.nome,
				tipo: 'fisica',
				polo: null,
				lado: 'representado',
				sem_triagem: c.sem_triagem
			}));
		}
	});

	async function carregarPartes(id: number) {
		partesCarregadas = false;
		partes = [];
		try {
			const detalhe = await api.get<ProcessoDetalhe>(`processos/${id}`);
			partes = detalhe.partes.map((p) => ({
				id_parte: p.id_parte,
				id_atendido: p.id_atendido,
				nome: p.nome,
				tipo: p.tipo,
				polo: p.polo,
				lado: p.lado,
				sem_triagem: p.sem_triagem
			}));
			partesCarregadas = true;
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível carregar as partes do processo.'));
		}
	}

	async function editar(dados: Infer<ProcessoCreateFormSchema>) {
		if (!processo || !partesCarregadas)
			throw new ApiException('Aguarde o carregamento das partes', 'VALIDATION_ERROR');
		const corpo = partesParaApi(partes);
		if (corpo.erro) throw new ApiException(corpo.erro, 'VALIDATION_ERROR');
		return api.put<Processo>(`processos/${processo.id}`, { ...dados, partes: corpo.partes });
	}

	async function criar(dados: Infer<ProcessoCreateFormSchema>) {
		const corpo = partesParaApi(
			partes.map((p) => ({
				...p,
				// Polo do representado vem da posição do assistido, se o usuário não escolheu.
				polo:
					p.polo ??
					(p.lado === 'representado'
						? (POLO_DA_POSICAO[(dados.posicao_assistido ?? '').toLowerCase()] ?? null)
						: null)
			}))
		);
		if (corpo.erro) throw new ApiException(corpo.erro, 'VALIDATION_ERROR');
		return api.post<Processo>(`caso/${casoId}/processos`, { ...dados, partes: corpo.partes });
	}

	const isEditMode = $derived(!!processo);

	// When editing, seed the form with the existing processo's values. Dates come
	// from the API as GMT strings and must be normalised to ISO for the inputs.
	const seededForm = $derived(
		processo
			? {
					...formData,
					// Não reutilizar o ID do formulário vazio retornado pelo layout.
					id: `processo-modal-editar-${processo.id}`,
					data: {
						...formData.data,
						especie: processo.especie,
						numero: processo.numero ?? null,
						identificacao: processo.identificacao ?? null,
						vara: processo.vara ?? null,
						link: processo.link ?? null,
						probabilidade: processo.probabilidade ?? null,
						posicao_assistido: processo.posicao_assistido ?? null,
						valor_causa_inicial: processo.valor_causa_inicial ?? null,
						valor_causa_atual: processo.valor_causa_atual ?? null,
						data_distribuicao: toISODateInput(processo.data_distribuicao) ?? null,
						data_transito_em_julgado: toISODateInput(processo.data_transito_em_julgado) ?? null,
						obs: processo.obs ?? null,
						status: processo.status ?? true
					}
				}
			: formData
	);

	async function handleSuccess() {
		open = false;
		await onSuccess?.();
	}
</script>

<Dialog.Root bind:open>
	<Dialog.Content class="max-h-[90vh] overflow-y-auto sm:max-w-[70vw]">
		<Dialog.Header>
			<Dialog.Title>
				{isEditMode ? 'Editar Processo' : 'Novo Processo'}
			</Dialog.Title>
			<Dialog.Description>
				{isEditMode ? 'Atualize as informações do processo' : 'Adicione um novo processo ao caso'}
			</Dialog.Description>
		</Dialog.Header>

		<div class="py-4">
			{#key `${processo?.id ?? 'novo'}-${aberturas}`}
				<!-- Edição: o formulário só monta com as partes carregadas, para o rascunho
					 partir delas e restaurar por cima. -->
				{#if processo && !partesCarregadas}
					<p class="text-sm text-muted-foreground">Carregando partes…</p>
				{:else}
					<ProcessoForm
						data={seededForm}
						isCreateMode={!isEditMode}
						{casoId}
						processoId={processo?.id}
						salvar={isEditMode ? editar : criar}
						bind:partes
						onUpdate={handleSuccess}
						onCancel={() => (open = false)}
					>
						{#snippet extra()}
							<PartesEditor bind:partes />
						{/snippet}
					</ProcessoForm>
				{/if}
			{/key}
		</div>
	</Dialog.Content>
</Dialog.Root>
