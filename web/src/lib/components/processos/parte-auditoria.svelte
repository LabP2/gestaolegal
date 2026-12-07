<script lang="ts">
	import { api } from '#lib/api-client.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { formatDateTime } from '#lib/utils/date.ts';
	import type { AuditoriaParte } from '#lib/types/index.ts';

	// Histórico da parte (§2.4). A API só responde ao admin, com os documentos inteiros.
	let { idParte }: { idParte: number } = $props();

	const ORIGENS: Record<string, string> = {
		tela_partes: 'Tela de partes',
		tela_atendido: 'Ficha do atendido',
		djen: 'DJEN',
		migracao: 'Migração'
	};
	const ACOES: Record<string, string> = {
		criar: 'Criou',
		editar: 'Editou',
		ligar: 'Ligou ao atendido',
		desvincular: 'Desvinculou do atendido',
		definir: 'Definiu as partes do processo',
		classificar: 'Classificou o vínculo',
		remover: 'Removeu'
	};
	const ENTIDADES: Record<string, string> = {
		parte: 'parte',
		atendido: 'cadastro do atendido',
		processo_parte: `processo`,
		parte_nome: 'variação do nome'
	};

	let registros = $state<AuditoriaParte[] | null>(null);
	let erro = $state('');

	$effect(() => {
		registros = null;
		erro = '';
		api
			.get<AuditoriaParte[]>(`partes/${idParte}/auditoria`)
			.then((r) => (registros = r))
			.catch((err) => (erro = mensagemDeErro(err, 'Não foi possível carregar o histórico.')));
	});

	function texto(valor: unknown): string {
		if (valor === null || valor === undefined || valor === '') return '—';
		return typeof valor === 'object' ? JSON.stringify(valor) : String(valor);
	}

	function campos(r: AuditoriaParte): string[] {
		const nomes = new Set([...Object.keys(r.antes ?? {}), ...Object.keys(r.depois ?? {})]);
		return [...nomes].filter((c) => JSON.stringify(r.antes?.[c]) !== JSON.stringify(r.depois?.[c]));
	}
</script>

<section aria-label="Histórico da parte" class="space-y-2">
	<h3 class="text-sm font-semibold">Histórico</h3>
	{#if erro}
		<p class="text-sm text-destructive">{erro}</p>
	{:else if registros === null}
		<p class="text-sm text-muted-foreground">Carregando…</p>
	{:else if registros.length === 0}
		<p class="text-sm text-muted-foreground">Nenhum registro.</p>
	{:else}
		<ol class="space-y-3">
			{#each registros as r (r.id)}
				<li class="rounded-md border p-3 text-sm">
					<p>
						<span class="font-medium">{ACOES[r.acao] ?? r.acao}</span>
						{ENTIDADES[r.entidade] ?? r.entidade}{r.entidade === 'processo_parte'
							? ` #${r.id_entidade}`
							: ''}
					</p>
					<p class="text-xs text-muted-foreground">
						{formatDateTime(r.criado_em)} · {r.autor ?? 'Sistema'} · {ORIGENS[r.origem] ?? r.origem}
					</p>
					{#if campos(r).length}
						<table class="mt-2 w-full text-xs">
							<thead class="text-left text-muted-foreground">
								<tr>
									<th class="pr-2 font-normal">Campo</th><th class="pr-2 font-normal">Antes</th><th
										class="font-normal"
									>
										Depois
									</th>
								</tr>
							</thead>
							<tbody>
								{#each campos(r) as c (c)}
									<tr class="align-top">
										<td class="pr-2 font-medium">{c}</td>
										<td class="pr-2 break-all">{texto(r.antes?.[c])}</td>
										<td class="break-all">{texto(r.depois?.[c])}</td>
									</tr>
								{/each}
							</tbody>
						</table>
					{/if}
				</li>
			{/each}
		</ol>
	{/if}
</section>
