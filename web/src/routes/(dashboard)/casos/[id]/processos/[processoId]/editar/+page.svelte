<script lang="ts">
	import ProcessoForm from '#lib/forms/processo-form.svelte';
	import type { PageData } from './$types';
	import Button from '#lib/components/ui/button/button.svelte';

	let { data }: { data: PageData } = $props();
	const { processo } = $derived(data);
</script>

<div class="min-h-screen bg-background">
	<div class="w-full min-w-0 py-1">
		<div class="mb-8">
			<div class="flex items-center justify-between">
				<div>
					<h1 class="text-3xl font-bold tracking-tight text-foreground">
						Editar Processo {processo.identificacao || `#${processo.id}`}
					</h1>
					<p class="mt-2 text-muted-foreground">Atualize as informações do processo no sistema</p>
				</div>
				<Button variant="outline" href="/casos/{processo.id_caso}/processos/{processo.id}">
					Voltar
				</Button>
			</div>
		</div>
	</div>
	{#key processo.id}
		<ProcessoForm
			data={data.form}
			casoId={processo.id_caso ?? undefined}
			processoId={processo.id}
			isCreateMode={false}
		/>
	{/key}
</div>
