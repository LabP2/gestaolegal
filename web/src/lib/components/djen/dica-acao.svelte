<script lang="ts" module>
	/** Textos das ações sobre publicações, iguais em todas as telas do DJEN. */
	export const DICA_IMPORTAR =
		'Vincula cada publicação ao processo de mesmo número CNJ da unidade ativa; sem processo, cria um processo sem caso, com a parte escolhida ou sem parte. Processo com caso recebe evento e notificação. A publicação fica marcada como pertinente, e o processo criado passa a ser monitorado pelo número. Logo depois, o histórico completo de cada processo criado é buscado no DJEN, um por vez; o que não for buscado fica para a rotina das 04h.';
	export const DICA_DESCARTAR =
		'Marca a publicação como descartada e a registra como exemplo não pertinente para a classificação. Ela continua no acervo, com a situação Descartada, e ainda pode ser importada depois, o que desfaz o descarte.';
</script>

<script lang="ts">
	import * as Tooltip from '#lib/components/ui/tooltip/index.ts';
	import type { Snippet } from 'svelte';

	/** Tooltip no próprio botão: `children` recebe as props do gatilho (inclui aria-describedby). */
	let { texto, children }: { texto: string; children: Snippet<[Record<string, unknown>]> } =
		$props();
	const id = $props.id();
</script>

<Tooltip.Root delayDuration={300}>
	<Tooltip.Trigger>
		{#snippet child({ props })}{@render children({ ...props, 'aria-describedby': id })}{/snippet}
	</Tooltip.Trigger>
	<Tooltip.Content role="tooltip" class="max-w-sm">{texto}</Tooltip.Content>
</Tooltip.Root>
<!-- No DOM mesmo fechado: o leitor de tela lê a descrição ao focar o botão. -->
<span {id} class="sr-only">{texto}</span>
