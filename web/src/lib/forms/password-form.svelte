<script lang="ts">
	import { aposSalvar } from '#lib/navegacao.ts';
	import BotaoVoltar from '#lib/components/botao-voltar.svelte';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { superForm, type Infer, type SuperValidated } from 'sveltekit-superforms';
	import { zod4Client } from 'sveltekit-superforms/adapters';
	import { passwordChangeSchema, type PasswordChangeSchema } from './schemas/password-schema';
	import { Button } from '#lib/components/ui/button/index.ts';
	import { SimpleInput } from '#lib/components/forms/index.ts';
	import * as Card from '#lib/components/ui/card/index.ts';
	import { api } from '#lib/api-client.ts';
	import { toast } from 'svelte-sonner';

	let {
		data,
		isAdmin = false,
		isOwnProfile = false,
		userName = '',
		userEmail = '',
		userId,
		onError
	}: {
		data: SuperValidated<Infer<PasswordChangeSchema>>;
		isAdmin?: boolean;
		isOwnProfile?: boolean;
		userName?: string;
		userEmail?: string;
		userId: string | number;
		onError?: (error: any) => void;
	} = $props();

	const form = superForm(data, {
		SPA: true,
		validators: zod4Client(passwordChangeSchema),
		resetForm: false,
		onUpdate: async ({ form, result }) => {
			try {
				if (result.type === 'failure') {
					toast.error('Por favor resolva os erros de preenchimento');
					return;
				}

				const response = await api.put<void>(`user/${userId}/password`, {
					currentPassword: form.data.currentPassword,
					newPassword: form.data.newPassword,
					fromAdmin: isAdmin && !isOwnProfile
				});

				toast.success('Senha alterada com sucesso!');
				await aposSalvar(`/usuarios/${userId}`);
			} catch (error) {
				console.error('Password change error:', error);
				toast.error(mensagemDeErro(error, 'Erro ao alterar senha. Por favor, tente novamente.'));
				onError?.(error);
			}
		}
	});

	const { form: formData, enhance } = form;

	const showCurrentPassword = $derived(!isAdmin || isOwnProfile);
</script>

<form method="POST" use:enhance class="space-y-6">
	<Card.Root>
		<Card.Header>
			<Card.Title>
				{isAdmin && !isOwnProfile ? 'Alterar Senha do Usuário' : 'Alterar Minha Senha'}
			</Card.Title>
			<Card.Description>
				{isAdmin && !isOwnProfile
					? `Alterando senha de ${userName} (${userEmail})`
					: 'Digite sua senha atual e a nova senha desejada'}
			</Card.Description>
		</Card.Header>
		<Card.Content class="space-y-4">
			{#if isAdmin && !isOwnProfile}
				<div class="rounded-md border border-blue-200 bg-blue-50 p-4">
					<p class="text-sm text-blue-800">
						Como administrador, você pode alterar a senha deste usuário sem conhecer a senha atual.
					</p>
				</div>
			{/if}

			{#if showCurrentPassword}
				<SimpleInput
					label="Senha Atual"
					name="currentPassword"
					{form}
					bind:value={$formData.currentPassword}
					placeholder="Digite sua senha atual"
					type="password"
					autocomplete="current-password"
				/>
			{/if}

			<div>
				<SimpleInput
					label="Nova Senha"
					name="newPassword"
					{form}
					bind:value={$formData.newPassword}
					placeholder="Digite a nova senha"
					type="password"
					autocomplete="new-password"
				/>
				<p class="mt-1 text-sm text-gray-600">A senha deve ter pelo menos 8 caracteres</p>
			</div>

			<SimpleInput
				label="Confirmar Nova Senha"
				name="confirmPassword"
				{form}
				bind:value={$formData.confirmPassword}
				placeholder="Confirme a nova senha"
				type="password"
				autocomplete="new-password"
			/>
		</Card.Content>
	</Card.Root>

	<div class="flex justify-end gap-4">
		<BotaoVoltar padrao={`/usuarios/${userId}`}>Cancelar</BotaoVoltar>
		<Button type="submit">Alterar Senha</Button>
	</div>
</form>
