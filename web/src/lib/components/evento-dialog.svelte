<script lang="ts">
	import { EXTENSOES_ACEITAS } from '#lib/components/arquivos/arquivos.ts';
	import AvisoRascunho from '#lib/components/forms/aviso-rascunho.svelte';
	import { usarRascunho } from '#lib/forms/rascunho.svelte.ts';
	import * as Dialog from '#lib/components/ui/dialog/index.ts';
	import { filesProxy, superForm, type SuperValidated } from 'sveltekit-superforms';
	import type { Infer } from 'sveltekit-superforms';
	import {
		eventoCreateFormSchema,
		type EventoCreateFormSchema
	} from '#lib/forms/schemas/evento-schema.ts';
	import { zod4Client } from 'sveltekit-superforms/adapters';
	import { SimpleDatePicker, SimpleInput, SimpleSelect, SimpleTextArea } from './forms';
	import { TIPO_EVENTO_OPTIONS } from '#lib/constants/tipo_evento.ts';
	import { Button } from './ui/button';
	import UsuarioSelectorDialog from './usuario-selector-dialog.svelte';
	import type { User } from '#lib/types/index.ts';
	import UserPlus from '@lucide/svelte/icons/user-plus';
	import X from '@lucide/svelte/icons/x';
	import { api } from '#lib/api-client.ts';
	import { enviarAnexosEvento } from '#lib/utils/anexos-evento.ts';
	import { CASO_PAPEIS_ANEXAM } from '#lib/types/caso.ts';
	import { ApiException } from '#lib/types/index.ts';
	import { toast } from 'svelte-sonner';
	import { page } from '$app/state';

	let {
		open = $bindable(false),
		onSuccess = async () => {},
		eventoFormData
	}: {
		open: boolean;
		onSuccess?: () => Promise<void>;
		eventoFormData: SuperValidated<Infer<EventoCreateFormSchema>>;
	} = $props();

	let eventoSalvoId = $state<number | null>(null);
	let progressoEnvio = $state('');
	let anexosPendentes = $state<File[]>([]);
	let enviando = $state(false);
	const enviados = new Set<File>();
	$effect(() => {
		if (!open) {
			eventoSalvoId = null;
			enviados.clear();
			progressoEnvio = '';
			anexosPendentes = [];
		}
	});

	const form = superForm(eventoFormData, {
		SPA: true,
		validators: zod4Client(eventoCreateFormSchema),
		resetForm: false,
		onSubmit: async ({ formData, cancel }) => {
			if (enviando) {
				cancel();
				return;
			}
			enviando = true;
			const selecionados = formData
				.getAll('arquivos')
				.filter((item): item is File => item instanceof File && Boolean(item.name));
			if (selecionados.length) anexosPendentes = selecionados;
			formData.delete('arquivos');
			for (const arquivo of anexosPendentes) formData.append('arquivos', arquivo);
			try {
				const casoId = page.params.id;

				// Create FormData for multipart upload
				const data = new FormData();
				for (const [key, value] of formData.entries()) {
					if (key !== 'arquivos' && key !== 'arquivo' && value !== null && value !== undefined) {
						data.append(key, value);
					}
				}

				if (eventoSalvoId === null) {
					const evento = await api.post<{ id: number }>(`caso/${casoId}/eventos`, data, {
						headers: {}
					});
					eventoSalvoId = evento.id;
				}
				await enviarAnexosEvento(
					eventoSalvoId,
					formData,
					enviados,
					(texto) => (progressoEnvio = texto)
				);

				rascunho.apagar();
				toast.success('Evento criado com sucesso!');
				open = false;
				await onSuccess();
			} catch (err) {
				if (eventoSalvoId !== null) {
					toast.error(
						err instanceof ApiException
							? `Evento salvo. ${err.message}`
							: 'Evento salvo. Falha no envio dos anexos; tente enviar novamente.'
					);
					await onSuccess();
					return;
				}
				if (err instanceof ApiException) {
					toast.error(err.message);
				} else {
					toast.error('Erro ao criar evento');
					console.error(err);
				}
			} finally {
				anexosPendentes = anexosPendentes.filter((arquivo) => !enviados.has(arquivo));
				$eventoFile = new DataTransfer().files;
				value = '';
				enviando = false;
				progressoEnvio = '';
			}
		}
	});

	const { form: formData, enhance } = form;

	let value = $state('');
	const eventoFile = filesProxy(form, 'arquivos');

	let selectedUsuario = $state<User | null>(null);

	function handleUsuarioSelected(usuario: User | null) {
		selectedUsuario = usuario;
		if (usuario) {
			$formData.id_usuario_responsavel = usuario.id;
		} else {
			$formData.id_usuario_responsavel = null;
		}
	}

	const rascunho = usarRascunho({
		nome: 'evento:novo',
		ler: () => ({
			...$formData,
			responsavel: selectedUsuario
				? ({
						id: selectedUsuario.id,
						nome: selectedUsuario.nome,
						email: selectedUsuario.email
					} as User)
				: null
		}),
		restaurar: ({ responsavel, ...dados }) => {
			$formData = { ...$formData, ...dados };
			if (responsavel !== undefined) selectedUsuario = responsavel;
		}
	});

	function removeUsuario() {
		selectedUsuario = null;
		$formData.id_usuario_responsavel = null;
	}
</script>

<Dialog.Root bind:open>
	<Dialog.Content class="max-h-[90vh] overflow-y-auto sm:max-w-[70vw]">
		<Dialog.Header>
			<Dialog.Title>Novo Evento</Dialog.Title>
			<Dialog.Description>Adicione um novo evento ao caso.</Dialog.Description>
		</Dialog.Header>

		<div class="py-4">
			<form class="space-y-6" use:enhance method="POST" enctype="multipart/form-data">
				<AvisoRascunho {rascunho} />
				<SimpleSelect
					label="Tipo de Evento"
					name="tipo"
					{form}
					bind:value={$formData.tipo}
					options={TIPO_EVENTO_OPTIONS}
				/>
				<SimpleTextArea
					label="Descrição"
					name="descricao"
					{form}
					bind:value={$formData.descricao}
				/>
				<SimpleDatePicker
					label="Data do Ocorrido"
					placeholder="Selecione a data"
					name="data_evento"
					{form}
					bind:value={$formData.data_evento}
				/>

				<div class="space-y-2">
					<p class="text-sm font-medium">Usuário Responsável</p>
					<UsuarioSelectorDialog
						{form}
						name="id_usuario_responsavel"
						bind:selectedUsuarioId={$formData.id_usuario_responsavel}
						onSelect={handleUsuarioSelected}
					>
						{#snippet trigger()}
							<UserPlus class="mr-2 h-4 w-4" />
							Selecionar Usuário
						{/snippet}
					</UsuarioSelectorDialog>

					{#if selectedUsuario}
						<div class="flex items-center justify-between rounded-lg bg-muted/50 p-3">
							<div class="min-w-0 flex-1">
								<p class="truncate text-sm font-medium">{selectedUsuario.nome}</p>
								<div class="flex gap-4 text-xs text-muted-foreground">
									<span>{selectedUsuario.email}</span>
								</div>
							</div>
							<Button
								variant="ghost"
								size="sm"
								class="h-8 w-8 p-0 hover:bg-transparent"
								onclick={removeUsuario}
								type="button"
							>
								<X class="h-3 w-3" />
							</Button>
						</div>
					{/if}
				</div>

				{#if CASO_PAPEIS_ANEXAM.includes(page.data.me?.urole ?? '')}
					<SimpleInput
						label="Anexos"
						name="arquivos"
						{form}
						bind:files={$eventoFile}
						disabled={enviando}
						bind:value
						type="file"
						accept={EXTENSOES_ACEITAS.join(',')}
						multiple
					/>
					<p class="text-sm text-muted-foreground">
						Tipos aceitos: {EXTENSOES_ACEITAS.join(', ')}. Até 100 MB por arquivo.
					</p>
				{/if}
				<p class="text-sm text-muted-foreground">
					Os arquivos são verificados por antivírus antes de serem salvos.
				</p>
				{#if !enviando && anexosPendentes.length}
					<p>Anexos pendentes: {anexosPendentes.map((arquivo) => arquivo.name).join(', ')}</p>
				{/if}
				<p role="status">{progressoEnvio}</p>

				<div class="flex justify-end gap-2">
					<Button variant="outline" onclick={() => (rascunho.apagar(), (open = false))}>
						Cancelar
					</Button>
					<Button disabled={enviando} type="submit">
						{eventoSalvoId ? 'Tentar enviar anexos' : 'Criar Evento'}
					</Button>
				</div>
			</form>
		</div>
	</Dialog.Content>
</Dialog.Root>
