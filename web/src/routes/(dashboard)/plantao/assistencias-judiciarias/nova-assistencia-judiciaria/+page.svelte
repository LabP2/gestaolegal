<script lang="ts">
	import BotaoVoltar from '#lib/components/botao-voltar.svelte';
	import AssistenciaJudiciariaForm from '#lib/forms/assistencia-judiciaria-form.svelte';
	import type { PageData } from './$types';
	import { toast } from 'svelte-sonner';

	let { data }: { data: PageData } = $props();

	function onError() {
		toast.error('Erro ao criar assistência judiciária');
	}
</script>

<div class="w-full min-w-0 py-1">
	<div class="mb-8">
		<div class="flex items-center justify-between">
			<div>
				<h1 class="text-3xl font-bold tracking-tight text-foreground">
					Nova Assistência Judiciária
				</h1>
				<p class="mt-2 text-muted-foreground">
					Cadastre um novo órgão de assistência judiciária no sistema
				</p>
			</div>
			<BotaoVoltar padrao="/plantao/assistencias-judiciarias" />
		</div>
	</div>
	<AssistenciaJudiciariaForm data={data.form} isCreateMode={true} {onError} />
</div>
