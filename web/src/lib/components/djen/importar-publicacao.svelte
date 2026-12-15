<script lang="ts">
	import DicaAcao, { DICA_IMPORTAR } from '#lib/components/djen/dica-acao.svelte';
	import { Button } from '#lib/components/ui/button/index.ts';
	import type { AcervoItem } from '#lib/types/djen.ts';
	import SeletorParte, {
		faltaLado,
		sugestoesParte,
		type EscolhaParte
	} from './seletor-parte.svelte';
	let {
		item,
		ocupado,
		importar
	}: { item: AcervoItem; ocupado: boolean; importar: (parte: EscolhaParte | null) => void } =
		$props();
	const sugestoes = $derived(sugestoesParte([item]));
	const candidatos = $derived(sugestoes.opcoes);
	const pelaOrigem = $derived(sugestoes.pelaOrigem);
	// Pelo número, não pela captura: o processo pode ter sido cadastrado depois.
	const existente = $derived(!!(item.id_processo || item.processo_cadastrado));
	let manual = $state<EscolhaParte | null | undefined>(undefined);
	let mexeu = $state(false);
	const escolha = $derived(mexeu ? manual : sugestoes.escolha);
</script>

<div class="space-y-2 rounded-md border bg-background/70 p-3">
	<p class="text-sm font-medium">Parte para importar</p>
	{#if existente}
		<p class="text-sm text-muted-foreground">A publicação será vinculada ao processo existente.</p>
	{:else}
		<p class="text-xs text-muted-foreground">
			{pelaOrigem.length === 1
				? `Parte sugerida pelo nome monitorado que trouxe a publicação${pelaOrigem[0].estimada ? ' (origem estimada)' : ''}. Confirme antes de importar.`
				: pelaOrigem.length > 1
					? 'Mais de uma parte tem o nome monitorado como variação. Escolha quem associar.'
					: candidatos.length === 1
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
	<DicaAcao texto={DICA_IMPORTAR}>
		{#snippet children(props)}<Button
				{...props}
				disabled={ocupado || (!existente && (escolha === undefined || faltaLado(escolha)))}
				onclick={() => importar(existente ? null : (escolha ?? null))}
			>
				{existente
					? 'Importar publicação'
					: escolha === undefined
						? 'Escolha a parte'
						: faltaLado(escolha)
							? 'Escolha o lado da parte'
							: escolha
								? 'Confirmar parte e importar'
								: 'Importar sem parte'}
			</Button>{/snippet}
	</DicaAcao>
</div>
