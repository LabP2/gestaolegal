<script lang="ts">
	import CasoForm from '#lib/forms/caso-form.svelte';
	import type { PageData } from './$types';
	import { toast } from 'svelte-sonner';
	import Button from '#lib/components/ui/button/button.svelte';
	import { PAPEIS_DEFERIMENTO } from '#lib/constants/user-roles.ts';
	import { sufixoAba } from '#lib/constants/caso-abas.ts';
	import { page } from '$app/state';

	let { data }: { data: PageData } = $props();
	// Volta (e, depois de salvar, segue) para a aba de onde a edição foi aberta.
	const voltar = $derived(`/casos/${data.caso.id}${sufixoAba(page.url.searchParams.get('aba'))}`);

	function onError(error: App.Error | Error | string) {
		if (typeof error === 'string') {
			toast.error(error);
			return;
		}
		toast.error(error.message as string);
	}
</script>

<div class="space-y-6">
	<div class="flex items-center justify-between">
		<div>
			<h1 class="text-3xl font-bold tracking-tight">Editar Caso #{data.caso.id}</h1>
			<p class="text-muted-foreground">Atualize as informações do caso no sistema</p>
		</div>
		<Button variant="outline" href={voltar}>Voltar</Button>
	</div>

	<div class="rounded-lg border bg-card p-6">
		{#key data.caso.id}
			<CasoForm
				data={data.form}
				casoId={data.caso.id}
				caso={data.caso}
				{onError}
				isCreateMode={false}
				podeDeferir={PAPEIS_DEFERIMENTO.includes(data.me?.urole ?? '')}
				usuarios={data.usuarios}
				assistidos={data.assistidos}
				destino={voltar}
			/>
		{/key}
	</div>
</div>
