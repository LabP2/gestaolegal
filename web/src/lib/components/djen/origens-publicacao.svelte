<script lang="ts" module>
	import { formatarCnj } from '#lib/utils/cnj.ts';
	import type { OrigemPublicacao } from '#lib/types/djen.ts';

	export function rotuloOrigem({ tipo, valor }: Pick<OrigemPublicacao, 'tipo' | 'valor'>) {
		if (tipo === 'oab') {
			const [numero, uf] = valor.split('/');
			return `OAB ${uf} ${numero}`;
		}
		return tipo === 'processo' ? `Processo ${formatarCnj(valor)}` : `Nome: ${valor}`;
	}
</script>

<script lang="ts">
	import { Badge } from '#lib/components/ui/badge/index.ts';
	let { origens = [] }: { origens?: OrigemPublicacao[] } = $props();
</script>

{#if origens.length}
	<div class="flex flex-wrap items-center gap-2" aria-label="Origem da publicação">
		{#each origens as origem}
			<Badge
				variant="outline"
				class={`max-w-full rounded-2xl px-3 py-1 text-left break-words whitespace-normal ${origem.estimada ? 'border-dashed text-muted-foreground' : ''}`}
				title={origem.estimada
					? 'Origem estimada: deduzida das partes, advogados e número do processo, para publicação anterior ao registro da origem'
					: origem.automatica
						? 'Trazida pelo monitoramento automático'
						: 'Trazida por busca manual'}
			>
				{#if origem.tipo === 'processo'}
					<!-- Um só item do flex do Badge, para a quebra cair entre o rótulo e o número, nunca no hífen do CNJ. -->
					<span>Processo <span class="whitespace-nowrap">{formatarCnj(origem.valor)}</span></span>
				{:else}{rotuloOrigem(origem)}{/if}{#if origem.estimada}<span class="ml-1 italic">
						(estimada)
					</span>{/if}
			</Badge>
		{/each}
	</div>
{/if}
