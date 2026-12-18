<script lang="ts">
	/**
	 * Botão "Gerar documento" das fichas (caso, processo, atendido): lista os
	 * tipos com modelo instalado no NPJ que saem daquele registro. Sem tipo
	 * nenhum, ou sem papel que gere, não aparece.
	 */
	import { onMount } from 'svelte';
	import { api } from '#lib/api-client.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import * as DropdownMenu from '#lib/components/ui/dropdown-menu/index.ts';
	import { soConsulta } from '#lib/stores/unidade.ts';
	import {
		DOCUMENTO_PAPEIS_GERAM,
		type DonoDocumento,
		type TipoDocumento
	} from '#lib/types/index.ts';
	import FileSignature from '@lucide/svelte/icons/file-signature';

	let { dono, id, urole }: { dono: DonoDocumento; id: number; urole: string } = $props();

	let tipos = $state<TipoDocumento[]>([]);

	onMount(async () => {
		if (!DOCUMENTO_PAPEIS_GERAM.includes(urole)) return;
		try {
			const resposta = await api.get<{ documentos: TipoDocumento[] }>('documentos');
			tipos = resposta.documentos.filter((t) => t.donos.includes(dono));
		} catch {
			tipos = []; // sem catálogo, sem botão: a ficha continua funcionando
		}
	});
</script>

{#if tipos.length}
	<DropdownMenu.Root>
		<DropdownMenu.Trigger>
			{#snippet child({ props })}
				<Button {...props} variant="outline" data-testid="gerar-documento" {...$soConsulta}>
					<FileSignature class="mr-2 h-4 w-4" />
					Gerar documento
				</Button>
			{/snippet}
		</DropdownMenu.Trigger>
		<DropdownMenu.Content align="end">
			{#each tipos as t (t.tipo)}
				<DropdownMenu.Item>
					{#snippet child({ props })}
						<a {...props} href="/documentos/{t.tipo}?dono={dono}:{id}">{t.titulo}</a>
					{/snippet}
				</DropdownMenu.Item>
			{/each}
		</DropdownMenu.Content>
	</DropdownMenu.Root>
{/if}
