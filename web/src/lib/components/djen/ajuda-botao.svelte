<script lang="ts">
	import * as Tooltip from '#lib/components/ui/tooltip/index.ts';
	import CircleHelp from '@lucide/svelte/icons/circle-help';
	let { acao, texto }: { acao: string; texto: string } = $props();
	const id = $props.id();
</script>

<!-- O texto fica no DOM (sr-only) para o leitor de tela ler mesmo sem abrir o tooltip. -->
<Tooltip.Root delayDuration={0}>
	<Tooltip.Trigger
		type="button"
		class="inline-flex size-6 shrink-0 items-center justify-center rounded-full text-muted-foreground hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
		aria-label={`Ajuda: ${acao}`}
		aria-describedby={id}
	>
		<CircleHelp class="size-4" />
	</Tooltip.Trigger>
	<Tooltip.Content role="tooltip" class="max-w-xs">{texto}</Tooltip.Content>
</Tooltip.Root>
<span {id} class="sr-only">{texto}</span>
