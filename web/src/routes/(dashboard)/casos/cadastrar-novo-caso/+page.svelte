<script lang="ts">
	import CasoForm from '#lib/forms/caso-form.svelte';
	import { CASO_PAPEIS_ANEXAM } from '#lib/types/index.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();

	function handleError(error: any) {
		console.error('Error creating caso:', error);
	}
</script>

<div class="space-y-6">
	<div>
		<h1 class="text-3xl font-bold tracking-tight">Novo Caso</h1>
		<p class="text-muted-foreground">Cadastre um novo caso no sistema</p>
	</div>

	<!-- O formulário já vem em cards, na disposição do detalhe. -->
	<CasoForm
		data={data.form}
		onError={handleError}
		isCreateMode={true}
		currentUserId={data.me?.id}
		podeAnexar={CASO_PAPEIS_ANEXAM.includes(data.me?.urole ?? '')}
		usuarios={data.usuarios}
		assistidos={data.assistidos}
	/>
</div>
