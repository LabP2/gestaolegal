<script lang="ts">
	import BotaoVoltar from '#lib/components/botao-voltar.svelte';
	import UserForm from '#lib/forms/user-form.svelte';
	import type { PageData } from './$types';
	import Button from '#lib/components/ui/button/button.svelte';
	import KeyIcon from '@lucide/svelte/icons/key';

	let { data }: { data: PageData } = $props();

	const isOwnProfile = $derived(data.user.id === data.me.id);
</script>

<div class="min-h-screen bg-background">
	<div class="w-full min-w-0 py-1">
		<div class="mb-8">
			<div class="flex items-center justify-between">
				<div>
					<h1 class="text-3xl font-bold tracking-tight text-foreground">
						Editar {data.form.data.nome}
					</h1>
					<p class="mt-2 text-muted-foreground">Atualize as informações do usuário no sistema</p>
				</div>
				<div class="flex gap-2">
					{#if isOwnProfile || data.me.urole === 'admin'}
						<Button
							href={`/usuarios/${isOwnProfile ? 'eu' : data.user.id}/alterar-senha`}
							variant="outline"
						>
							<KeyIcon />
							Alterar Senha
						</Button>
					{/if}
					<BotaoVoltar padrao="/usuarios" />
				</div>
			</div>
		</div>
	</div>
	{#key data.user.id}
		<!-- Quem não é admin só edita o próprio perfil, e PUT /user/<id> é só de admin. -->
		<UserForm
			data={data.form}
			userId={data.user.id}
			isCreateMode={false}
			endpoint={data.me.urole === 'admin' ? undefined : 'user/me'}
		/>
	{/key}
</div>
