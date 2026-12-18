<script lang="ts">
	import BotaoVoltar from '#lib/components/botao-voltar.svelte';
	import OrientacaoJuridicaForm from '#lib/forms/orientacao-juridica-form.svelte';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();
</script>

<div class="min-h-screen bg-background">
	<div class="w-full min-w-0 py-1">
		<div class="mb-8">
			<div class="flex items-center justify-between">
				<div>
					<h1 class="text-3xl font-bold tracking-tight text-foreground">
						Editar Orientação Jurídica
					</h1>
					<p class="mt-2 text-muted-foreground">
						Atualize as informações da orientação jurídica no sistema
					</p>
				</div>
				<BotaoVoltar padrao="/plantao/orientacoes-juridicas/{data.orientacao.id}" />
			</div>
		</div>
	</div>
	{#key data.orientacao.id}
		<OrientacaoJuridicaForm
			data={data.form}
			orientacao={data.orientacao}
			assistencias={data.assistencias}
			orientacaoId={data.orientacao.id}
		/>
	{/key}
</div>
