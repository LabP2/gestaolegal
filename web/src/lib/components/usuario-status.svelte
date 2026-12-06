<script lang="ts">
	import { refreshAll } from '$app/navigation';
	import { toast } from 'svelte-sonner';
	import { api } from '#lib/api-client.ts';
	import * as AlertDialog from '#lib/components/ui/alert-dialog/index.js';
	import { Button } from '#lib/components/ui/button/index.ts';
	import { Input } from '#lib/components/ui/input/index.ts';
	import { Label } from '#lib/components/ui/label/index.ts';
	import { Switch } from '#lib/components/ui/switch/index.ts';
	import type { User } from '#lib/types/index.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';

	let { user, proprio }: { user: User; proprio: boolean } = $props();

	let aberto = $state(false);
	let salvando = $state(false);
	// Data local de hoje (AAAA-MM-DD), sugerida a cada abertura do modal.
	let dataSaida = $state('');
	$effect(() => {
		if (aberto) dataSaida = new Date().toLocaleDateString('en-CA');
	});

	async function confirmar() {
		const { id, nome, status } = user;
		salvando = true;
		try {
			if (status) await api.delete(`user/${id}${dataSaida ? `?data_saida=${dataSaida}` : ''}`);
			else await api.post(`user/${id}/reativar`);
			aberto = false;
			toast.success(
				status
					? `Conta de ${nome} desativada. Para reativar, marque "Incluir inativos".`
					: `Conta de ${nome} reativada.`
			);
			await refreshAll();
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível alterar o status do usuário.'));
		} finally {
			salvando = false;
		}
	}
</script>

<div class="flex items-center gap-2">
	<!-- O interruptor só muda depois da confirmação: o clique apenas abre o modal. -->
	<Switch
		bind:checked={() => user.status, () => (aberto = true)}
		disabled={proprio}
		title={proprio ? 'Você não pode desativar a própria conta' : undefined}
		aria-label={`${user.status ? 'Desativar' : 'Reativar'} ${user.nome}`}
	/>
	<span class="text-sm">{user.status ? 'Ativo' : 'Inativo'}</span>
</div>

<AlertDialog.Root bind:open={aberto}>
	<AlertDialog.Content>
		<AlertDialog.Header>
			<AlertDialog.Title>
				{user.status ? 'Desativar' : 'Reativar'}
				{user.nome}?
			</AlertDialog.Title>
			<AlertDialog.Description>
				{user.status
					? 'A pessoa perde o acesso ao sistema imediatamente. O cadastro é mantido e pode ser reativado depois.'
					: 'A pessoa volta a acessar o sistema com a mesma senha e as mesmas permissões.'}
			</AlertDialog.Description>
		</AlertDialog.Header>
		{#if user.status}
			<div class="space-y-2">
				<Label for="data-desligamento">Deseja registrar a data de desligamento?</Label>
				<Input id="data-desligamento" type="date" bind:value={dataSaida} disabled={salvando} />
				<p class="text-xs text-muted-foreground">Deixe em branco para não registrar.</p>
			</div>
		{/if}
		<AlertDialog.Footer>
			<AlertDialog.Cancel disabled={salvando}>Cancelar</AlertDialog.Cancel>
			<Button
				variant={user.status ? 'destructive' : 'default'}
				disabled={salvando}
				onclick={confirmar}
			>
				{user.status ? 'Desativar' : 'Reativar'}
			</Button>
		</AlertDialog.Footer>
	</AlertDialog.Content>
</AlertDialog.Root>
