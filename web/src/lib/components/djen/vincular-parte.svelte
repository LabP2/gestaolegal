<script lang="ts">
	import { api } from '#lib/api-client.ts';
	import { Badge } from '#lib/components/ui/badge/index.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import { Input } from '#lib/components/ui/input/index.ts';
	import { soConsulta } from '#lib/stores/unidade.ts';
	import { TIPO_PARTE_LABEL, type ParteCandidata, type ParteVinculada } from '#lib/types/index.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { toast } from 'svelte-sonner';

	/** Vincula, troca ou desvincula a parte do nome monitorado (`id_parte` do monitor). */
	let {
		id,
		grafia,
		parte,
		alterada,
		disabled = false
	}: {
		id: number;
		grafia: string;
		parte: ParteVinculada | null | undefined;
		alterada: () => Promise<void>;
		disabled?: boolean;
	} = $props();

	let aberto = $state(false);
	let termo = $state('');
	let candidatas = $state<ParteCandidata[]>([]);
	let gravando = $state(false);
	let espera: ReturnType<typeof setTimeout> | undefined;
	// Cada busca (e fechar) avança a sequência: resposta de busca anterior é descartada.
	let sequencia = 0;

	function aoDigitar() {
		clearTimeout(espera);
		const minha = ++sequencia;
		candidatas = [];
		const q = termo.trim();
		if (q.length < 2) return;
		espera = setTimeout(async () => {
			try {
				const r = await api.get<ParteCandidata[]>(`partes?q=${encodeURIComponent(q)}`);
				if (minha === sequencia && termo.trim() === q) candidatas = r;
			} catch (e) {
				if (minha === sequencia)
					toast.error(mensagemDeErro(e, 'Não foi possível buscar as partes.'));
			}
		}, 300);
	}

	// Nome nulo: parte de atendido de outra unidade (a API não manda o nome).
	const nomeVinculada = $derived(
		parte ? (parte.nome ?? 'parte de outra unidade') + (parte.ativo ? '' : ' (inativa)') : ''
	);

	async function gravar(corpo: { id_parte: number | null } | { id_atendido: number }, ok: string) {
		gravando = true;
		try {
			await api.patch(`djen/monitoramentos/${id}`, corpo);
			toast.success(ok);
			aberto = false;
			sequencia++;
			await alterada();
		} catch (e) {
			toast.error(mensagemDeErro(e, 'Não foi possível alterar o vínculo com a parte.'));
		} finally {
			gravando = false;
		}
	}

	const vincular = (c: ParteCandidata) =>
		// Atendido ainda sem parte: a API cria a parte dele e vincula.
		gravar(
			c.id_parte !== null ? { id_parte: c.id_parte } : { id_atendido: c.id_atendido! },
			`"${grafia}" vinculado a ${c.nome}`
		);
</script>

<Button
	size="sm"
	variant="outline"
	disabled={disabled || gravando}
	{...$soConsulta}
	onclick={() => {
		aberto = !aberto;
		termo = '';
		candidatas = [];
		clearTimeout(espera);
		sequencia++;
	}}
>
	Vincular à parte
</Button>
{#if aberto}
	<div class="w-full space-y-1 rounded-md border p-2">
		{#if parte}<div class="flex flex-wrap items-center gap-2 text-sm">
				<span>
					Vinculado a <strong>{nomeVinculada}</strong>. Escolha outra parte para trocar ou
				</span>
				<Button
					size="sm"
					variant="ghost"
					disabled={gravando}
					onclick={() => gravar({ id_parte: null }, `"${grafia}" desvinculado de ${nomeVinculada}`)}
				>
					Desvincular
				</Button>
			</div>{/if}
		<Input
			placeholder="Buscar parte ou atendido pelo nome"
			aria-label={`Parte para vincular a ${grafia}`}
			bind:value={termo}
			oninput={aoDigitar}
		/>
		{#if termo.trim().length >= 2}
			<ul class="max-h-48 overflow-y-auto">
				{#each candidatas as c (c.id_parte ?? `a${c.id_atendido}`)}
					<li>
						<button
							type="button"
							class="flex w-full flex-wrap items-center gap-2 px-2 py-1.5 text-left text-sm hover:bg-accent disabled:opacity-50"
							disabled={gravando || (parte != null && c.id_parte === parte.id_parte)}
							onclick={() => vincular(c)}
						>
							<span class="font-medium">{c.nome}</span>
							{#if c.id_atendido}<Badge variant="outline">Atendido</Badge>
							{:else}<Badge variant="secondary">{TIPO_PARTE_LABEL[c.tipo]}</Badge>{/if}
							{#if c.unidade}<span class="text-xs text-muted-foreground">{c.unidade}</span>{/if}
						</button>
					</li>
				{:else}
					<li class="px-2 py-1.5 text-sm text-muted-foreground">Nenhuma parte encontrada.</li>
				{/each}
			</ul>
		{/if}
	</div>
{/if}
