<script lang="ts">
	import { Button } from '#lib/components/ui/button/index.ts';
	import type { AcervoItem } from '#lib/types/djen.ts';
	import SeletorParte, { type EscolhaParte } from './seletor-parte.svelte';
	let {
		item,
		ocupado,
		importar
	}: { item: AcervoItem; ocupado: boolean; importar: (parte: EscolhaParte | null) => void } =
		$props();
	const candidatos = $derived(item.atendidos_sugeridos ?? []);
	let manual = $state<EscolhaParte | null | undefined>(undefined);
	let mexeu = $state(false);
	const escolha = $derived(
		mexeu
			? manual
			: candidatos.length === 1
				? { id_parte: null, id_atendido: candidatos[0].id, nome: candidatos[0].nome }
				: undefined
	);
</script>

<div class="space-y-2 rounded-md border bg-background/70 p-3">
	<p class="text-sm font-medium">Parte para importar</p>
	{#if item.id_processo}
		<p class="text-sm text-muted-foreground">A publicação será vinculada ao processo existente.</p>
	{:else}
		<p class="text-xs text-muted-foreground">
			{candidatos.length === 1
				? 'Parte sugerida por nome completo ou variação cadastrada. Confirme antes de importar.'
				: candidatos.length > 1
					? 'Mais de uma parte corresponde aos destinatários. Escolha quem associar.'
					: 'Nenhuma parte identificada pelo nome. Busque, cadastre uma nova ou importe sem parte.'}
		</p>
		<SeletorParte
			valor={escolha}
			escolher={(e) => {
				manual = e;
				mexeu = true;
			}}
			rotulo={`Parte da publicação ${item.id_djen}`}
			sugeridos={candidatos}
			destinatarios={(item.partes_com_polo?.map((p) => p.nome) ?? item.partes ?? []).filter(
				(n): n is string => !!n
			)}
			disabled={ocupado}
		/>
	{/if}
	<Button
		disabled={ocupado || (!item.id_processo && escolha === undefined)}
		onclick={() => importar(item.id_processo ? null : (escolha ?? null))}
	>
		{item.id_processo
			? 'Importar publicação'
			: escolha === undefined
				? 'Escolha a parte'
				: escolha
					? 'Confirmar parte e importar'
					: 'Importar sem parte'}
	</Button>
</div>
