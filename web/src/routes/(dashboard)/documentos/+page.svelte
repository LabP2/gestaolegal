<script lang="ts">
	import { goto } from '$app/navigation';
	import { api } from '#lib/api-client.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import * as Card from '#lib/components/ui/card/index.ts';
	import { Input } from '#lib/components/ui/input/index.ts';
	import {
		DONO_DOCUMENTO_LABEL,
		type DonoDocumento,
		type ListAtendido,
		type ListCaso,
		type PaginaProcessos,
		type Paginated,
		type TipoDocumento
	} from '#lib/types/index.ts';
	import { formatarCnj } from '#lib/utils/cnj.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();

	type Resultado = { id: number; rotulo: string };

	let escolhido = $state<{ tipo: TipoDocumento; dono: DonoDocumento } | null>(null);
	let termo = $state('');
	let resultados = $state<Resultado[] | null>(null);
	let erro = $state('');
	let buscando = $state(false);

	const DONO_NOME: Record<DonoDocumento, string> = {
		caso: 'Caso',
		processo: 'Processo',
		atendido: 'Atendido'
	};
	const DICA: Record<DonoDocumento, string> = {
		caso: 'Número do caso ou nome do atendido',
		processo: 'Número do processo ou nome da parte',
		atendido: 'Nome ou CPF do atendido'
	};

	function escolher(tipo: TipoDocumento, dono: DonoDocumento) {
		escolhido = { tipo, dono };
		termo = '';
		resultados = null;
		erro = '';
	}

	async function buscar(evento: SubmitEvent) {
		evento.preventDefault();
		if (!escolhido || !termo.trim()) return;
		const t = termo.trim();
		const numero = /^[\d.\-\s#]+$/.test(t);
		buscando = true;
		erro = '';
		try {
			if (escolhido.dono === 'caso') {
				const q = new URLSearchParams(
					numero ? { numero_caso: t.replace(/\D/g, '') } : { search: t }
				);
				const pagina = await api.get<Paginated<ListCaso>>(`caso/?${q}&per_page=10`);
				resultados = pagina.items.map((c) => ({
					id: c.id,
					rotulo: `Caso #${c.id}${c.clientes?.length ? ` · ${c.clientes.map((a) => a.nome).join(', ')}` : ''}`
				}));
			} else if (escolhido.dono === 'atendido') {
				const q = new URLSearchParams({ search: t });
				const pagina = await api.get<Paginated<ListAtendido>>(`atendido/?${q}&per_page=10`);
				resultados = pagina.items.map((a) => ({
					id: a.id,
					rotulo: `${a.nome}${a.cpf ? ` · ${a.cpf}` : ''}`
				}));
			} else {
				const q = new URLSearchParams(numero ? { numero: t } : { parte: t });
				const pagina = await api.get<PaginaProcessos>(`processos?${q}&per_page=10`);
				resultados = pagina.items.map((p) => ({
					id: p.id,
					rotulo: `${formatarCnj(p.numero) || p.identificacao || `Processo #${p.id}`}${p.partes?.length ? ` · ${p.partes.join(', ')}` : ''}`
				}));
			}
		} catch (err) {
			erro = mensagemDeErro(err, 'Não foi possível buscar.');
			resultados = null;
		} finally {
			buscando = false;
		}
	}
</script>

<div class="space-y-6">
	<div>
		<h1 class="text-3xl font-bold tracking-tight">Documentos</h1>
		<p class="mt-1 text-muted-foreground">
			Gere um documento a partir de um modelo, com os dados do cadastro. O arquivo gerado fica salvo
			em Arquivos do registro de origem.
		</p>
	</div>

	{#if data.documentos.length === 0}
		<Card.Root>
			<Card.Content class="py-8 text-center text-muted-foreground" data-testid="sem-modelos">
				Nenhum modelo de documento configurado.
			</Card.Content>
		</Card.Root>
	{:else}
		<div class="grid gap-4 md:grid-cols-2">
			{#each data.documentos as tipo (tipo.tipo)}
				<Card.Root data-testid="tipo-{tipo.tipo}">
					<Card.Header>
						<Card.Title>{tipo.titulo}</Card.Title>
						<Card.Description>{tipo.descricao}</Card.Description>
					</Card.Header>
					<Card.Content class="flex flex-wrap gap-2">
						{#each tipo.donos as dono (dono)}
							<Button
								variant={escolhido?.tipo.tipo === tipo.tipo && escolhido.dono === dono
									? 'default'
									: 'outline'}
								size="sm"
								onclick={() => escolher(tipo, dono)}
							>
								{DONO_DOCUMENTO_LABEL[dono]}
							</Button>
						{/each}
					</Card.Content>
				</Card.Root>
			{/each}
		</div>
	{/if}

	{#if escolhido}
		<Card.Root>
			<Card.Header>
				<Card.Title>
					{escolhido.tipo.titulo}: escolha o {DONO_NOME[escolhido.dono].toLowerCase()}
				</Card.Title>
			</Card.Header>
			<Card.Content class="space-y-4">
				<form class="flex gap-2" onsubmit={buscar}>
					<Input
						aria-label="Buscar {DONO_NOME[escolhido.dono].toLowerCase()}"
						placeholder={DICA[escolhido.dono]}
						bind:value={termo}
						maxlength={100}
					/>
					<Button type="submit" disabled={buscando}>Buscar</Button>
				</form>
				{#if erro}
					<p class="text-sm text-destructive">{erro}</p>
				{:else if resultados?.length === 0}
					<p class="text-sm text-muted-foreground">Nada encontrado.</p>
				{:else if resultados}
					<ul class="divide-y rounded-md border" data-testid="resultados-origem">
						{#each resultados as r (r.id)}
							<li>
								<button
									type="button"
									class="w-full px-3 py-2 text-left text-sm hover:bg-accent"
									onclick={() =>
										goto(`/documentos/${escolhido?.tipo.tipo}?dono=${escolhido?.dono}:${r.id}`)}
								>
									{r.rotulo}
								</button>
							</li>
						{/each}
					</ul>
				{/if}
			</Card.Content>
		</Card.Root>
	{/if}
</div>
