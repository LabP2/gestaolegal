<script lang="ts">
	import * as AlertDialog from '#lib/components/ui/alert-dialog/index.js';
	import { Button } from '#lib/components/ui/button/index.ts';
	import { Switch } from '#lib/components/ui/switch/index.ts';
	import { soConsulta } from '#lib/stores/unidade.ts';

	// Chave ativar/inativar das listas. Inativar pede confirmação com `aviso`;
	// reativar é imediato. A chave só muda depois que `alterar` termina.
	let {
		ativo,
		nome,
		titulo,
		aviso,
		alterar
	}: {
		ativo: boolean;
		nome: string;
		/** Título da confirmação de inativar. */
		titulo: string;
		aviso: string;
		alterar: (ativo: boolean) => Promise<void>;
	} = $props();

	let confirmando = $state(false);
	let salvando = $state(false);

	async function mudar(novo: boolean) {
		salvando = true;
		try {
			await alterar(novo);
			confirmando = false;
		} finally {
			salvando = false;
		}
	}
</script>

<div class="flex items-center gap-2">
	<Switch
		bind:checked={() => !!ativo, (novo) => (novo ? mudar(true) : (confirmando = true))}
		disabled={salvando || $soConsulta.disabled}
		title={$soConsulta.title}
		aria-label={`${ativo ? 'Inativar' : 'Reativar'} ${nome}`}
	/>
	<span class="text-sm">{ativo ? 'Ativo' : 'Inativo'}</span>
</div>

<AlertDialog.Root bind:open={confirmando}>
	<AlertDialog.Content>
		<AlertDialog.Header>
			<AlertDialog.Title>{titulo}</AlertDialog.Title>
			<AlertDialog.Description>{aviso}</AlertDialog.Description>
		</AlertDialog.Header>
		<AlertDialog.Footer>
			<AlertDialog.Cancel disabled={salvando}>Cancelar</AlertDialog.Cancel>
			<Button variant="destructive" disabled={salvando} onclick={() => mudar(false)}>
				Inativar
			</Button>
		</AlertDialog.Footer>
	</AlertDialog.Content>
</AlertDialog.Root>
