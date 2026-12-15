<script lang="ts">
	import { api } from '#lib/api-client.ts';
	import { Badge } from '#lib/components/ui/badge/index.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import { Input } from '#lib/components/ui/input/index.ts';
	import { soConsulta } from '#lib/stores/unidade.ts';
	import { TIPO_PARTE_LABEL, type ParteCandidata } from '#lib/types/index.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { toast } from 'svelte-sonner';

	/** Grava a grafia monitorada como variação de uma parte, pela mesma rota da tela da parte. */
	let {
		grafia,
		associada,
		disabled = false
	}: { grafia: string; associada: () => Promise<void>; disabled?: boolean } = $props();

	let aberto = $state(false);
	let termo = $state('');
	let candidatas = $state<ParteCandidata[]>([]);
	let gravando = $state(false);
	let espera: ReturnType<typeof setTimeout> | undefined;
	// Cada busca (e fechar) avança a sequência: resposta de busca anterior é descartada.
	let sequencia = 0;

	/** Como `normalizar_chave` da API: sem acento, sem caixa, espaços colapsados. */
	const chave = (s: string) =>
		s.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase().split(/\s+/).filter(Boolean).join(' ');
	// A API recusa variação igual ao nome principal: essa candidata não é oferecida.
	const mesmoNome = (c: ParteCandidata) => chave(c.nome) === chave(grafia);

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

	async function associar(c: ParteCandidata) {
		gravando = true;
		try {
			// Atendido ainda sem parte: a rota do atendido cria a parte e grava a variação.
			await api.post(
				c.id_parte !== null ? `partes/${c.id_parte}/nomes` : `atendido/${c.id_atendido}/nomes`,
				{ nome: grafia }
			);
			toast.success(`"${grafia}" agora é variação de ${c.nome}`);
			aberto = false;
			sequencia++;
			await associada();
		} catch (e) {
			toast.error(mensagemDeErro(e, 'Não foi possível associar o nome à parte.'));
		} finally {
			gravando = false;
		}
	}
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
	Associar a uma parte
</Button>
{#if aberto}
	<div class="w-full space-y-1 rounded-md border p-2">
		<Input
			placeholder="Buscar parte ou atendido pelo nome"
			aria-label={`Parte para associar a ${grafia}`}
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
							disabled={gravando || mesmoNome(c)}
							onclick={() => associar(c)}
						>
							<span class="font-medium">{c.nome}</span>
							{#if mesmoNome(c)}<span class="text-xs text-muted-foreground">
									mesmo nome do cadastro; não precisa de variação
								</span>{/if}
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
