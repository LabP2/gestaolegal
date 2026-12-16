<script lang="ts">
	import { invalidateAll } from '$app/navigation';
	import { page } from '$app/state';
	import { api } from '#lib/api-client.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import { Badge } from '#lib/components/ui/badge/index.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { formatDateOnly, formatInstanteBrasilia } from '#lib/utils/date.ts';
	import { toast } from 'svelte-sonner';
	import type { MedidasSugestao, TreinoSugestao } from '#lib/types/djen.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const s = $derived(data.situacao);
	const m = $derived(s.modelo?.metricas);
	const principal = $derived(m?.avaliacao.principal);
	const atualizando = $derived(!!s.atualizacao && s.atualizacao.feitas < s.atualizacao.total);
	let pedindo = $state(false);

	// Enquanto o worker trabalha, a tela se atualiza sozinha.
	$effect(() => {
		if (!s.treino_ativo && !atualizando) return;
		const relogio = setInterval(() => invalidateAll(), 5000);
		return () => clearInterval(relogio);
	});

	async function treinar() {
		pedindo = true;
		try {
			await api.post('djen/sugestao/treinar', {});
			toast.success('Treino na fila. Esta tela acompanha o andamento.');
			await invalidateAll();
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Não foi possível pedir o treino.'));
		} finally {
			pedindo = false;
		}
	}

	const fracao = (f?: { acertos: number; de: number }) => (f ? `${f.acertos} de ${f.de}` : '—');
	const statusTreino: Record<TreinoSugestao['status'], string> = {
		na_fila: 'Na fila',
		executando: 'Em execução',
		concluido: 'Concluído',
		insuficiente: 'Exemplos insuficientes',
		erro: 'Falhou'
	};
	const motivos = { manual: 'Treinar agora', automatico: 'Automático' };
	const origens: Record<string, string> = {
		busca_parte: 'importadas',
		vinculo_manual: 'vinculadas à mão',
		vinculo_automatico: 'vinculadas automaticamente',
		descarte: 'descartadas'
	};
	const vias: Record<string, string> = {
		nome: 'por nome',
		oab: 'por OAB',
		'nome+oab': 'por nome e OAB',
		processo_cita_nome: 'só pelo processo, citando nome monitorado'
	};
	const excluidos: Record<string, string> = {
		processo_sem_nome_monitorado: 'vieram só do processo sem citar nome monitorado',
		sem_texto: 'sem texto',
		texto_repetido: 'com texto repetido em outro processo',
		rotulo_tela_antiga: 'com rótulo da tela antiga',
		sem_origem: 'sem registro de como chegaram',
		processo_invalido: 'com número de processo inválido',
		limite_por_processo: 'acima do limite de um processo (vínculos automáticos)'
	};
	const porcento = (v: number) => `${Math.round(v * 1000) / 10}%`.replace('.', ',');
	const lista = (valores: Record<string, number> | undefined, nomes: Record<string, string>) =>
		Object.entries(valores ?? {})
			.filter(([, n]) => n)
			.map(([k, n]) => `${nomes[k] ?? k} ${n}`)
			.join(', ');
	const grupos = $derived(
		m
			? ([
					['Importadas por pessoas', m.avaliacao.por_origem?.busca_parte],
					['Vinculadas à mão', m.avaliacao.por_origem?.vinculo_manual],
					['Descartadas por pessoas', m.avaliacao.por_origem?.descarte],
					['Vínculo automático', m.avaliacao.automatico],
					['Só pelo processo, citando nome', m.avaliacao.processo_cita_nome],
					['Chegou por nome', m.avaliacao.por_via.nome],
					['Chegou por OAB', m.avaliacao.por_via.oab],
					['Chegou por nome e OAB', m.avaliacao.por_via['nome+oab']],
					['Origem exata', m.avaliacao.por_exatidao.exata],
					['Origem estimada', m.avaliacao.por_exatidao.estimada]
				] as [string, MedidasSugestao][])
			: []
	);
</script>

<svelte:head>
	<title>Sugestão de relevância - Gestão Legal</title>
</svelte:head>

<div class="space-y-6">
	<header class="space-y-2">
		<h1 class="text-3xl font-bold">Sugestão de relevância</h1>
		<p class="max-w-3xl text-muted-foreground">
			O modelo da unidade sugere se uma publicação que chegou por nome ou OAB interessa. Ele aprende
			com o que a unidade importa, vincula e descarta em Publicações, e nunca importa nem descarta
			sozinho.
		</p>
	</header>

	{#if page.url.searchParams.has('substituida')}
		<p
			role="status"
			class="rounded-lg border border-amber-300 bg-amber-50 px-4 py-2 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100"
		>
			A tela “Acervo para treino” foi substituída por esta. Não há mais classificação à parte: o
			modelo aprende com as decisões tomadas em Publicações.
		</p>
	{/if}

	<section class="space-y-4 rounded-lg border bg-card p-6" aria-labelledby="sugestao-situacao">
		<h2 id="sugestao-situacao" class="text-xl font-semibold">Situação</h2>
		<p class="font-medium">
			{s.modelo
				? `Modelo ativo desde ${formatInstanteBrasilia(s.modelo.criado_em)}.`
				: 'Ainda não há modelo nesta unidade.'}
		</p>
		{#if s.faltam.length}
			<div class="space-y-2">
				<p class="text-sm">Para treinar, ainda faltam exemplos:</p>
				<div class="relative overflow-x-auto [contain:inline-size]">
					<table class="w-full max-w-xl text-sm">
						<thead>
							<tr class="border-b text-left">
								<th class="py-1 font-medium">Item</th>
								<th class="py-1 text-right font-medium">Hoje</th>
								<th class="py-1 text-right font-medium">Mínimo</th>
							</tr>
						</thead>
						<tbody>
							{#each s.faltam as f}<tr class="border-b">
									<td class="py-1">{f.descricao}</td>
									<td class="py-1 text-right">{f.atual}</td>
									<td class="py-1 text-right">{f.minimo}</td>
								</tr>{/each}
						</tbody>
					</table>
				</div>
				<p class="text-xs text-muted-foreground">
					Contagem aproximada por nome e OAB; o treino confere a regra completa.
				</p>
			</div>
		{/if}
		<p class="text-sm text-muted-foreground">
			{#if s.decisoes_novas === null}
				O primeiro treino automático acontece quando houver exemplos suficientes.
			{:else}
				Próximo treino automático após {s.n_retreino} decisões novas de pessoas (faltam {Math.max(
					0,
					s.n_retreino - s.decisoes_novas
				)}).
			{/if}
		</p>
		{#if atualizando && s.atualizacao}
			<p role="status" class="text-sm">
				Atualizando sugestões ({s.atualizacao.feitas} de {s.atualizacao.total}).
			</p>
		{/if}
		<Button onclick={treinar} disabled={pedindo || !!s.treino_ativo}>
			{s.treino_ativo ? 'Treino em andamento' : pedindo ? 'Pedindo…' : 'Treinar agora'}
		</Button>
	</section>

	{#if s.treino_ativo}
		<section
			class="space-y-3 rounded-lg border bg-card p-6"
			aria-labelledby="sugestao-andamento"
			aria-live="polite"
		>
			<h2 id="sugestao-andamento" class="text-xl font-semibold">Treino em curso</h2>
			<p>
				{statusTreino[s.treino_ativo.status]}: {s.treino_ativo.etapa} ({s.treino_ativo
					.etapas_concluidas} de 6 etapas)
			</p>
			<ol class="space-y-1 text-sm text-muted-foreground">
				{#each s.treino_ativo.logs as log}<li>
						{formatInstanteBrasilia(log.horario)} · {log.etapa}: {log.mensagem}
					</li>{/each}
			</ol>
		</section>
	{/if}

	{#if m && principal}
		<section class="space-y-5 rounded-lg border bg-card p-6" aria-labelledby="sugestao-resultados">
			<h2 id="sugestao-resultados" class="text-xl font-semibold">Resultados do modelo ativo</h2>
			<p
				class="rounded-md border border-blue-200 bg-blue-50 px-3 py-2 text-sm text-blue-900 dark:border-blue-800 dark:bg-blue-950 dark:text-blue-100"
			>
				Os números principais valem para publicações importadas, vinculadas à mão ou descartadas por
				pessoas.
			</p>

			<dl class="grid gap-4 md:grid-cols-2">
				<div>
					<dt class="font-medium">Exemplos usados: {m.contagens.exemplos}</dt>
					<dd class="text-sm text-muted-foreground">
						Publicações já decididas na unidade: {m.contagens.interessa} com rótulo
						<em>interessa</em> e {m.contagens.nao_interessa} com <em>não interessa</em>, de {m
							.contagens.processos} processos ({m.contagens.processos_interessa} com
						<em>interessa</em>
						e {m.contagens.processos_nao_interessa} com <em>não interessa</em>).
					</dd>
				</div>
				<div>
					<dt class="font-medium">Concentração por processo</dt>
					<dd class="text-sm text-muted-foreground">
						O processo com mais exemplos tinha {porcento(m.fatias.maior_processo_antes)} da base; depois
						do limite de 10% por processo, {porcento(
							m.fatias.maior_processo_depois
						)}.{' '}{#if m.fatias.acima_do_teto_por_humanos}
							{m.fatias.acima_do_teto_por_humanos === 1
								? '1 processo continua acima do limite'
								: `${m.fatias.acima_do_teto_por_humanos} processos continuam acima do limite`} só com
							decisões de pessoas, que nunca são cortadas.{/if}
					</dd>
				</div>
				<div>
					<dt class="font-medium">De onde vieram</dt>
					<dd class="text-sm text-muted-foreground">
						Como o rótulo surgiu: {lista(m.origens, origens)}. Como a publicação chegou: {lista(
							m.vias,
							vias
						)}{' '}{#if m.exatidao.estimada}
							(origem estimada em {m.exatidao.estimada}){/if}. As duas contagens descrevem os mesmos
						exemplos; não se somam.
					</dd>
				</div>
				{#if Object.keys(m.excluidos).length}
					<div>
						<dt class="font-medium">
							Fora do treino: {Object.values(m.excluidos).reduce((a, b) => a + b, 0)}
						</dt>
						<dd class="text-sm text-muted-foreground">{lista(m.excluidos, excluidos)}.</dd>
					</div>
				{/if}
				<div>
					<dt class="font-medium">Como foi avaliado</dt>
					<dd class="text-sm text-muted-foreground">
						Cada publicação foi avaliada por um modelo que não viu nenhuma publicação do mesmo
						processo (cinco rodadas, cada uma deixando de fora um quinto dos processos).
					</dd>
				</div>
				<div>
					<dt class="font-medium">Precisão: {fracao(principal.precisao)}</dt>
					<dd class="text-sm text-muted-foreground">
						Das publicações decididas por pessoas que o modelo sugeriu como <em>interessa</em>,
						{principal.precisao.acertos} tinham rótulo <em>interessa</em> na operação. Precisão baixa
						quer dizer muitas sugestões que não se confirmam.
					</dd>
				</div>
				<div>
					<dt class="font-medium">Cobertura (revocação): {fracao(principal.cobertura)}</dt>
					<dd class="text-sm text-muted-foreground">
						Das publicações com rótulo <em>interessa</em>, o modelo sugeriu
						{principal.cobertura.acertos}. É o número mais importante aqui: o que ele deixa de achar
						fica sem destaque e pode ser lido mais tarde.
					</dd>
				</div>
			</dl>
			{#if principal.poucos}
				<p class="text-sm text-amber-700 dark:text-amber-300">
					Poucos exemplos decididos por pessoas ({principal.n}): números só indicativos.
				</p>
			{/if}

			<div class="space-y-2">
				<h3 class="font-medium">Acertos e erros</h3>
				<div class="relative overflow-x-auto [contain:inline-size]">
					<table class="w-full max-w-2xl text-sm">
						<thead>
							<tr class="border-b text-left">
								<th class="py-1 font-medium">Rótulo na operação</th>
								<th class="py-1 font-medium">Sugerida <em>interessa</em></th>
								<th class="py-1 font-medium">Sugerida <em>não interessa</em></th>
							</tr>
						</thead>
						<tbody>
							<tr class="border-b">
								<th scope="row" class="py-1 text-left font-normal"><em>interessa</em></th>
								<td class="py-1">{principal.vp} acertos</td>
								<td class="py-1">{principal.fn} falsos negativos</td>
							</tr>
							<tr class="border-b">
								<th scope="row" class="py-1 text-left font-normal"><em>não interessa</em></th>
								<td class="py-1">{principal.fp} falsos positivos (uma leitura a mais)</td>
								<td class="py-1">{principal.vn} acertos</td>
							</tr>
						</tbody>
					</table>
				</div>
				<p class="text-sm text-muted-foreground">
					Uma publicação que interessa e foi sugerida como <em>não interessa</em> vai para o fim da
					fila se você ordenar pela sugestão, e some se você filtrar por
					<em>Sugestão: interessa</em>. Por isso a ordem padrão continua por data e a sugestão nunca
					descarta nada.
				</p>
			</div>

			<p class="text-sm text-muted-foreground">
				<span class="font-medium text-foreground">Comparação simples:</span> marcar tudo como
				<em>interessa</em> acertaria {fracao(m.avaliacao.referencia_sempre_interessa.cobertura)} na cobertura
				e {fracao(m.avaliacao.referencia_sempre_interessa.precisao)} na precisão. O modelo vale a pena
				quando melhora a precisão sem perder muita cobertura.
			</p>
			<p class="text-sm text-muted-foreground">
				<span class="font-medium text-foreground">Limiar:</span> acima de um ponto fixo, o modelo
				sugere <em>interessa</em>. O valor calculado não é chance nem garantia, e não se compara
				entre modelos diferentes.
			</p>

			<div class="space-y-2">
				<h3 class="font-medium">Detalhes por grupo</h3>
				<div class="relative overflow-x-auto [contain:inline-size]">
					<table class="w-full max-w-3xl text-sm">
						<thead>
							<tr class="border-b text-left">
								<th class="py-1 pr-2 font-medium">Grupo</th>
								<th class="py-1 pl-4 text-right font-medium whitespace-nowrap">Exemplos</th>
								<th class="py-1 pl-4 text-right font-medium whitespace-nowrap">Precisão</th>
								<th class="py-1 pl-4 text-right font-medium whitespace-nowrap">Cobertura</th>
								<th class="py-1 pl-4 font-medium"><span class="sr-only">Observação</span></th>
							</tr>
						</thead>
						<tbody>
							{#each grupos.filter(([, g]) => g?.n) as [nome, g]}<tr class="border-b">
									<td class="py-1 pr-2">{nome}</td>
									<td class="py-1 pl-4 text-right whitespace-nowrap">{g.n}</td>
									<td class="py-1 pl-4 text-right whitespace-nowrap">{fracao(g.precisao)}</td>
									<td class="py-1 pl-4 text-right whitespace-nowrap">{fracao(g.cobertura)}</td>
									<td class="py-1 pl-4 text-xs text-muted-foreground">
										{g.poucos ? 'poucos exemplos, só indicativo' : ''}
									</td>
								</tr>{/each}
						</tbody>
					</table>
				</div>
				<p class="text-xs text-muted-foreground">
					Vínculos automáticos treinam com o mesmo peso, mas ficam fora dos números principais.
				</p>
			</div>

			<div class="space-y-1">
				<h3 class="font-medium">Teste por data</h3>
				{#if m.por_data.disponivel && m.por_data.todos}
					<p class="text-sm text-muted-foreground">
						Treinado com publicações anteriores a {formatDateOnly(m.por_data.corte)} e testado nas
						{m.por_data.teste} posteriores de processos que ele não tinha visto: precisão {fracao(
							m.por_data.todos.precisao
						)}, cobertura {fracao(m.por_data.todos.cobertura)}. Usa os rótulos de hoje: não reproduz
						o que a equipe sabia na época.
					</p>
				{:else}
					<p class="text-sm text-muted-foreground">Indisponível: {m.por_data.motivo}</p>
				{/if}
			</div>

			{#if m.concordancia.decisoes}
				<p class="text-sm text-muted-foreground">
					<span class="font-medium text-foreground">Concordância:</span> das {m.concordancia
						.decisoes} decisões desde o modelo anterior que tinham sugestão,
					{m.concordancia.coincidiram} coincidiram. A sugestão pode influenciar a decisão; isto não mede
					qualidade.
				</p>
			{/if}
			{#each m.avisos as aviso}<p class="text-xs text-muted-foreground">
					Aviso técnico: {aviso}
				</p>{/each}
		</section>
	{/if}

	<section class="space-y-3 rounded-lg border bg-card p-6" aria-labelledby="sugestao-historico">
		<h2 id="sugestao-historico" class="text-xl font-semibold">Histórico</h2>
		{#if s.treinos.length}
			<div class="relative overflow-x-auto [contain:inline-size]">
				<table class="w-full text-sm">
					<thead>
						<tr class="border-b text-left">
							<th class="py-1 pr-3 font-medium">Pedido em</th>
							<th class="py-1 pr-3 font-medium">Motivo</th>
							<th class="py-1 pr-3 font-medium">Situação</th>
							<th class="py-1 pr-3 text-right font-medium">Precisão</th>
							<th class="py-1 pr-3 text-right font-medium">Cobertura</th>
							<th class="py-1 font-medium">Detalhe</th>
						</tr>
					</thead>
					<tbody>
						{#each s.treinos as t (t.id)}<tr class="border-b align-top">
								<td class="py-1 pr-3 whitespace-nowrap">
									{formatInstanteBrasilia(t.solicitado_em)}
								</td>
								<td class="py-1 pr-3">{motivos[t.motivo] ?? t.motivo}</td>
								<td class="py-1 pr-3">
									<Badge variant="outline" class="font-normal">
										{statusTreino[t.status] ?? t.status}
									</Badge>
								</td>
								<td class="py-1 pr-3 text-right">
									{fracao(t.metricas?.avaliacao?.principal.precisao)}
								</td>
								<td class="py-1 pr-3 text-right">
									{fracao(t.metricas?.avaliacao?.principal.cobertura)}
								</td>
								<td class="py-1 text-muted-foreground">
									{#if t.status === 'insuficiente' && t.metricas?.insuficiente?.faltam}
										Faltaram: {t.metricas.insuficiente.faltam
											.map((f) => `${f.descricao} (${f.atual} de ${f.minimo})`)
											.join('; ')}.
									{:else if t.status === 'erro' || t.status === 'insuficiente'}
										{t.logs.at(-1)?.mensagem ?? t.erro}
									{/if}
								</td>
							</tr>{/each}
					</tbody>
				</table>
			</div>
		{:else}
			<p class="text-sm text-muted-foreground">Nenhum treino nesta unidade ainda.</p>
		{/if}
	</section>

	<details class="rounded-lg border bg-card p-6">
		<summary class="cursor-pointer text-xl font-semibold">Como a sugestão funciona</summary>
		<div class="mt-4 max-w-3xl space-y-3 text-sm">
			<p>
				<strong>De onde vêm os exemplos.</strong> O modelo aprende com o que a unidade faz em
				Publicações; não há tela de classificação. Importar (uma ou em lote) ou vincular à mão conta
				como
				<em>interessa</em>. Descartar (uma ou em lote) conta como <em>não interessa</em>. Publicação
				que chegou por nome monitorado ou OAB e foi vinculada automaticamente a um processo já
				cadastrado também conta como <em>interessa</em>. Se a decisão de uma pessoa mudar, vale a
				mais recente; um vínculo automático nunca muda a decisão de uma pessoa.
			</p>
			<p>
				<strong>A pergunta.</strong>
				<em>A publicação que chegou por nome ou OAB interessa à unidade?</em>
				Publicações trazidas só pelo acompanhamento de um processo quase sempre interessam e quase nunca
				citam o nome monitorado; se entrassem todas, o modelo aprenderia o atalho “não cita o nome = interessa”.
				Por isso elas só entram quando algum destinatário tem exatamente um nome monitorado da unidade,
				como <em>interessa</em> ou como <em>não interessa</em>, conforme a decisão. Publicações
				antigas cuja chegada foi deduzida (origem “estimada”) contam como chegadas por nome ou OAB.
				Ficam fora: sem texto, texto repetido em outro processo e o que foi marcado na antiga tela
				de classificação.
			</p>
			<p>
				<strong>Como é treinado.</strong> As palavras e pares de palavras do texto viram números (TF-IDF)
				e uma regressão logística aprende o peso de cada uma, dando o mesmo peso total às duas classes.
				É um modelo simples; cada unidade tem o seu.
			</p>
			<p>
				<strong>Como é avaliado.</strong> Os processos são divididos em cinco partes; cada parte é testada
				por um modelo treinado nas outras quatro. Os números principais usam só as publicações decididas
				por pessoas; os vínculos automáticos aparecem à parte. O modelo final aprende com todos os exemplos;
				os números são da avaliação, não um teste do modelo final.
			</p>
			<p>
				<strong>Quando treina.</strong> Sozinho quando houver exemplos suficientes (200, ao menos 50 de
				cada tipo, de 30 processos, e 10 decisões de pessoas de cada tipo) e de novo a cada 100 decisões
				novas de pessoas. “Treinar agora” antecipa. As sugestões de publicações novas aparecem em alguns
				minutos.
			</p>
			<p>
				<strong>O que a sugestão faz e não faz.</strong> Mostra um selo nas publicações ainda não decididas
				e permite ordenar e filtrar. Nunca importa, vincula nem descarta. Ela erra; a decisão é sempre
				de quem lê.
			</p>
			<p>
				<strong>Exportação de exemplos.</strong> O arquivo exportado inclui rótulos antigos e não é a
				base de treino do modelo.
			</p>
		</div>
	</details>
</div>
