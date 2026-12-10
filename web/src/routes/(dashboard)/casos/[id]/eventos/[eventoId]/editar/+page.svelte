<script lang="ts">
	import { aposSalvar } from '#lib/navegacao.ts';
	import BotaoVoltar from '#lib/components/botao-voltar.svelte';
	import { EXTENSOES_ACEITAS } from '#lib/components/arquivos/arquivos.ts';
	import AvisoRascunho from '#lib/components/forms/aviso-rascunho.svelte';
	import { usarRascunho } from '#lib/forms/rascunho.svelte.ts';
	import AnexosEvento from '#lib/components/anexos-evento.svelte';
	import { Button } from '#lib/components/ui/button/index.ts';
	import * as Card from '#lib/components/ui/card/index.ts';
	import type { PageProps } from './$types';
	import { TIPO_EVENTO_OPTIONS } from '#lib/constants/tipo_evento.ts';
	import { superForm } from 'sveltekit-superforms';
	import { zod4Client } from 'sveltekit-superforms/adapters';
	import { eventoUpdateFormSchema } from '#lib/forms/schemas/evento-schema.ts';
	import {
		SimpleDatePicker,
		SimpleInput,
		SimpleSelect,
		SimpleTextArea
	} from '#lib/components/forms/index.ts';
	import { filesProxy } from 'sveltekit-superforms';
	import { toast } from 'svelte-sonner';
	import UsuarioSelectorDialog from '#lib/components/usuario-selector-dialog.svelte';
	import type { User, UsuarioResumo } from '#lib/types/index.ts';
	import UserPlus from '@lucide/svelte/icons/user-plus';
	import X from '@lucide/svelte/icons/x';
	import { api } from '#lib/api-client.ts';
	import { enviarAnexosEvento } from '#lib/utils/anexos-evento.ts';
	import { CASO_PAPEIS_ANEXAM } from '#lib/types/caso.ts';
	import { ApiException } from '#lib/types/index.ts';

	let { data }: PageProps = $props();
	const { evento, caso } = $derived(data);
	const initialForm = data.form;
	// Evento criado de uma publicação do DJEN: tipo, data e descrição vêm da
	// publicação e a API recusa alteração (docs/plano-djen.md, §5).
	const doDjen = $derived(evento.origem === 'djen');

	let fileInputValue = $state('');

	let progressoEnvio = $state('');
	let anexosPendentes = $state<File[]>([]);
	let enviando = $state(false);
	const enviados = new Set<File>();

	const form = superForm(initialForm, {
		id: 'evento-edit-form',
		SPA: true,
		validators: zod4Client(eventoUpdateFormSchema),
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
				const submission = new FormData();

				const tipo = formData.get('tipo');
				if (!doDjen && typeof tipo === 'string') {
					submission.append('tipo', tipo);
				}

				const dataEvento = formData.get('data_evento');
				if (!doDjen && typeof dataEvento === 'string') {
					submission.append('data_evento', dataEvento);
				}

				const status = formData.get('status');
				if (status !== null) {
					submission.append('status', status.toString());
				}

				const descricao = formData.get('descricao');
				if (!doDjen && typeof descricao === 'string' && descricao.trim() !== '') {
					submission.append('descricao', descricao);
				}

				const responsavel = formData.get('id_usuario_responsavel');
				if (typeof responsavel === 'string' && responsavel !== '') {
					submission.append('id_usuario_responsavel', responsavel);
				}

				await api.put(`caso/${caso.id}/eventos/${evento.id}`, submission, {
					headers: {}
				});
				await enviarAnexosEvento(
					evento.id,
					formData,
					enviados,
					(texto) => (progressoEnvio = texto)
				);

				rascunho.apagar();
				toast.success('Evento atualizado com sucesso!');
				await aposSalvar(`/casos/${caso.id}/eventos/${evento.id}`);
			} catch (err) {
				if (err instanceof ApiException) {
					toast.error(err.message);
				} else {
					toast.error('Erro ao atualizar evento');
					console.error(err);
				}
			} finally {
				anexosPendentes = anexosPendentes.filter((arquivo) => !enviados.has(arquivo));
				$eventoFile = new DataTransfer().files;
				fileInputValue = '';
				enviando = false;
				progressoEnvio = '';
			}
		}
	});

	const { form: formData, enhance } = form;

	const eventoFile = filesProxy(form, 'arquivos');

	let selectedUsuario = $state<UsuarioResumo | null>(evento.usuario_responsavel || null);

	function handleUsuarioSelected(usuario: User | null) {
		selectedUsuario = usuario;
		if (usuario) {
			$formData.id_usuario_responsavel = usuario.id;
		} else {
			$formData.id_usuario_responsavel = null;
		}
	}

	const rascunho = usarRascunho({
		nome: 'evento',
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

	// $effect(() => {
	// 	if (evento.usuario_responsavel) {
	// 		selectedUsuario = evento.usuario_responsavel;
	// 	}
	// });

	function getTipoLabel(tipo: string) {
		const option = TIPO_EVENTO_OPTIONS.find((opt) => opt.value === tipo);
		return option?.label || tipo;
	}
</script>

<div class="space-y-6">
	<div class="flex items-center justify-between">
		<div>
			<h1 class="text-3xl font-bold tracking-tight">
				Editar Evento #{evento.num_evento || evento.id}
			</h1>
			<p class="text-muted-foreground">
				<a href="/casos/{caso.id}?aba=eventos" class="hover:underline">Caso #{caso.id}</a>
				/ {getTipoLabel(evento.tipo)}
			</p>
		</div>
		<BotaoVoltar padrao="/casos/{caso.id}/eventos/{evento.id}" />
	</div>

	<Card.Root>
		<Card.Header>
			<Card.Title>Editar Evento</Card.Title>
		</Card.Header>
		<Card.Content>
			<form method="POST" enctype="multipart/form-data" use:enhance class="space-y-6">
				<AvisoRascunho {rascunho} />
				{#if doDjen}
					<div class="space-y-2 rounded-md border bg-muted/50 p-4 text-sm">
						<p class="font-medium">Evento criado de uma publicação do DJEN</p>
						<p class="text-muted-foreground">
							Tipo, data e descrição vêm da publicação e não podem ser alterados. Responsável,
							status e anexos continuam editáveis.
						</p>
						<p><span class="font-medium">Tipo:</span> {getTipoLabel(evento.tipo)}</p>
						<p><span class="font-medium">Data:</span> {evento.data_evento}</p>
						<p class="whitespace-pre-line">
							<span class="font-medium">Descrição:</span>
							{evento.descricao || '--'}
						</p>
					</div>
				{:else}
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
						label="Data do Evento"
						placeholder="Selecione a data"
						name="data_evento"
						{form}
						bind:value={$formData.data_evento}
					/>
				{/if}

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

				<div class="space-y-2">
					{#if CASO_PAPEIS_ANEXAM.includes(data.me?.urole ?? '')}
						<SimpleInput
							label="Adicionar anexos"
							name="arquivos"
							{form}
							bind:files={$eventoFile}
							disabled={enviando}
							bind:value={fileInputValue}
							type="file"
							accept={EXTENSOES_ACEITAS.join(',')}
							multiple
						/>
						<p class="text-sm text-muted-foreground">
							Tipos aceitos: {EXTENSOES_ACEITAS.join(', ')}. Até 100 MB por arquivo.
						</p>
						<p class="text-sm text-muted-foreground">
							Os novos arquivos serão adicionados aos anexos existentes.
						</p>
					{/if}
					<p class="text-sm text-muted-foreground">
						Os arquivos são verificados por antivírus antes de serem salvos.
					</p>
					{#if !enviando && anexosPendentes.length}
						<p>Anexos pendentes: {anexosPendentes.map((arquivo) => arquivo.name).join(', ')}</p>
					{/if}
					<p role="status">{progressoEnvio}</p>
					<AnexosEvento
						casoId={caso.id}
						eventoId={evento.id}
						arquivos={evento.arquivos}
						criadorId={evento.id_criado_por}
						ativo={evento.status}
						usuario={data.me}
					/>
				</div>

				<div class="flex justify-end gap-2">
					<BotaoVoltar
						padrao="/casos/{caso.id}/eventos/{evento.id}"
						onclick={() => rascunho.apagar()}
					>
						Cancelar
					</BotaoVoltar>
					<Button disabled={enviando} type="submit">Salvar Alterações</Button>
				</div>
			</form>
		</Card.Content>
	</Card.Root>
</div>
