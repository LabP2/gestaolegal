# Plano: sugestão de relevância no DJEN

Status: **rascunho para aprovação** (15/12/2026). Nada implementado ainda.

Substitui o "Acervo para treino (experimental)" e os contextos por um modelo
por unidade, treinado com as decisões que a operação já toma em DJEN ›
Publicações. Decisões de produto já fechadas; este documento detalha a
execução e marca com **(decidir)** os poucos pontos que pedem confirmação.

## 1. A pergunta e o que o modelo não faz

**Pergunta:** a publicação que chegou à unidade por um **nome monitorado ou
OAB** interessa à unidade (importar) ou não (descartar)?

- Uma sugestão por publicação e unidade; nunca importa, vincula nem descarta.
- Sem modelo ativo na unidade, a API não devolve sugestão e a tela não mostra
  nada (nem selo, nem ordenação, nem filtro).
- O número exibido é um **score** de 0 a 1, não uma probabilidade calibrada.
  A tela não usa "%" nem "chance".

## 2. Rótulos: de onde vêm

### 2.1 Armazenamento: reaproveitar `djen_classificacoes`

`djen_classificacoes` (uma linha por publicação no tenant, com `rotulo`,
`origem`, `id_rotulado_por`, `rotulado_em`) e `djen_classificacao_historico`
**já são alimentadas pela operação** e já seguem "o mais recente vence":

| Ação em Publicações | Código atual | `rotulo` / `origem` |
| --- | --- | --- |
| Importar (uma ou lote) | `importar_busca` → `classificar_lote` | `relevante` / `busca_parte` |
| Vincular à mão | `vincular` → `_vincular(manual=True)` | `relevante` / `vinculo_manual` |
| Importar o que estava descartado | `importar_busca` (vincula e reclassifica) | `relevante` / `busca_parte` |
| Descartar (uma ou lote) | `descartar`, `descartar_acervo` | `irrelevante` / `descarte` |
| Vínculo automático na captura | `registrar` → `_vincular(manual=False)` | `relevante` / `vinculo_automatico` (não sobrescreve decisão humana) |
| Captura | `guardar` | `nao_classificado` / `captura` |
| Tela de classificação (sai) | `classificar_acervo` | qualquer / `classificacao` |

Proposta: **manter as duas tabelas como estão** (sem migration nelas) e ler a
unidade pela operação: `djen_comunicacoes` tem uma linha por publicação no
tenant, com `unidade_id`. Todo rótulo de operação nasce junto de uma
comunicação, então o rótulo pertence à unidade da comunicação. Se um vínculo
automático levar a comunicação para o processo de outra unidade, o rótulo vai
junto (a publicação interessou a essa outra unidade).

Por que não uma tabela nova: duplicaria a gravação em cada operação, e o
histórico atual já registra cada mudança com autor e data. O custo é a junção
com `djen_comunicacoes` no treino, barata no volume atual (dezenas de milhares
de linhas por tenant).

Rótulos com `origem = 'classificacao'` (tela antiga) ficam no banco e no
histórico, mas **não entram no treino**: não há mais tela de classificação e a
regra é "rótulo vem da operação". O export JSONL de exemplos
(`/djen/exemplos/exportar`) continua igual.

### 2.2 Regra exata de elegibilidade (por unidade U)

Uma publicação P entra no treino da unidade U quando **todas** valem:

1. Existe `djen_comunicacoes` de P com `unidade_id = U`.
2. O rótulo atual de P em `djen_classificacoes` é `relevante` ou
   `irrelevante`, com `origem` em `busca_parte`, `vinculo_manual`,
   `vinculo_automatico`, `descarte`.
3. P tem texto (`texto_plano` não vazio) e número de processo.
4. Pelas origens em `djen_publicacao_origens` com `unidade_id = U`:
   - **chegou por nome ou OAB** (alguma origem `tipo IN ('nome','oab')`,
     estimada ou não): entra com o rótulo atual, qualquer classe;
   - **chegou só pelo processo** (todas as origens são `tipo = 'processo'`):
     entra **apenas se** o rótulo é `relevante` **e** algum destinatário de
     P (`djen_publicacoes.destinatarios[].nome`) é igual, após
     `normalizar_chave` (sem acento, sem caixa, espaços colapsados), a um nome
     monitorado da unidade (`djen_monitoramentos`, `tipo='parte'`,
     `unidade_id = U`, `removido = false`). As demais ficam fora, inclusive as
     descartadas;
   - **sem origem registrada em U**: fica fora.

A comparação é por igualdade, não por "contém": é a leitura conservadora de
"cita o nome monitorado" (menos positivos, nenhum por coincidência parcial).
Os nomes considerados são os monitorados no momento do treino.

A regra do processo existe para não ensinar o atalho "não cita o nome =
interessa": publicações do processo vinculadas automaticamente quase sempre
interessam e quase nunca citam o nome; se entrassem, o modelo aprenderia
justamente a dar "interessa" ao que não cita ninguém da unidade.

### 2.3 Quem recebe sugestão (inferência)

Publicações acessíveis à unidade U que **chegaram por nome ou OAB** em U e
ainda **não foram decididas** (sem comunicação, ou comunicação `pendente`).
Publicação só de processo não recebe sugestão (a pergunta não é sobre ela).
Ao ser decidida, a sugestão deixa de aparecer (o registro fica até o próximo
modelo).

## 3. Treino

### 3.1 Algoritmo (reaproveitado de `djen_contexto_service.py`)

TF-IDF de unigramas e bigramas (`strip_accents`, `lowercase`,
`max_features=20000`, `sublinear_tf`) + regressão logística com
`class_weight='balanced'`, `max_iter=1000`, `random_state=42`. Artefato JSON
(vocabulário, idf, coeficientes, intercepto), sem pickle. Limiar fixo 0,5:
score ≥ 0,5 → "provável: interessa". O limiar não é ajustado no teste.

### 3.2 Mínimos (reavaliados)

| Condição | Antes | Proposta | Motivo |
| --- | --- | --- | --- |
| Exemplos utilizáveis | 200 | 200 | mantém |
| Por classe | 50 | 50 | mantém |
| Processos distintos | 10 | **30** | com 25% dos processos no teste, 10 processos deixam 2 ou 3 no teste; métrica instável demais |
| Teste por classe | só "as duas classes" | **≥ 10 de cada** | abaixo disso precisão e revocação variam aos saltos |

Faltando qualquer um, o treino termina com status `insuficiente` e a tela
diz exatamente o que falta ("faltam 12 exemplos de *não interessa*").

### 3.3 Avaliação

1. **Por processo (principal):** `GroupShuffleSplit` 75/25 por número de
   processo normalizado, semente 42; vocabulário aprendido só na parte de
   treino. Precisão, revocação, F1 e matriz de confusão da classe *interessa*.
2. **Temporal (quando houver dados):** ordenar por `data_disponibilizacao`;
   o teste são os 20% mais recentes, o treino são os anteriores **cujo
   processo não aparece no teste**. Só roda com ≥ 400 exemplos e ≥ 20 de cada
   classe no teste; senão a tela diz "ainda sem dados para o teste temporal".
3. O modelo final é ajustado com **todos** os exemplos; as métricas são das
   avaliações acima, e a tela diz isso.

Gravado em `metricas`: exemplos por classe e por origem (incluindo quantos
vieram "do processo, citando nome"), excluídos por motivo, divisão
treino/teste (exemplos, processos, por classe), métricas das duas avaliações,
matriz de confusão, limiar, parâmetros, avisos de convergência. **Não** grava
listas de IDs (hoje `ids_teste`/`ids_treino`/`amostra` incham o JSON; o
número basta para a tela).

### 3.4 Gatilhos

- **Automático, primeiro modelo:** o worker confere a cada ciclo (15 s) as
  unidades sem modelo; quando os mínimos de 3.2 forem atingidos (contagem
  barata, sem treinar), enfileira um treino `automatico`.
- **Automático, novos:** com modelo ativo, enfileira quando houver **N = 100**
  decisões elegíveis com `rotulado_em` posterior ao início do último treino
  concluído. 100 é metade do mínimo: o modelo se renova algumas vezes por
  semana no volume atual, sem treinar a cada lote pequeno **(decidir N)**.
- **Treinar agora:** botão para `admin`, `prof` e `orient` (`PAPEIS_GESTAO`),
  na unidade ativa. Recusa se já houver treino na fila ou executando.
- Treino `insuficiente` ou com erro não reenfileira sozinho até chegarem N
  novas decisões (evita laço).

### 3.5 Worker (`djen-ml-worker`, reaproveitado)

`scripts/processar_djen_modelos.py` continua com o mesmo serviço do compose,
fila no banco e subprocesso com prazo (treino 10 min, inferência 60 s;
execução presa há mais de 15 min vira erro). Muda a chave: de contexto para
unidade (`--tenant --unidade [--treino ID]`). Inferência em lotes de 500
publicações sem sugestão do modelo ativo; novas capturas recebem sugestão no
ciclo seguinte. Sem mudança no `docker-compose*.yml`.

### 3.6 Modelo ativo

O último treino concluído com sucesso vira o modelo ativo da unidade; os
anteriores ficam para consulta na tela (histórico). Sem botão de desativar
nesta etapa (fora do escopo; ver 9).

## 4. Banco e migration

Uma migration, `down_revision` = head atual (`d6e7f8a9b0c1`; conferir
`alembic heads` antes do PR).

**Upgrade:**

1. Remove, nesta ordem: `djen_contexto_historico`,
   `djen_publicacao_contextos`, `djen_treinos`, `djen_modelos`,
   `djen_contextos`. Perde-se: o contexto criado em produção (sem rótulos),
   relações e rótulos por contexto (vazios em produção), treinos e modelos
   (nenhum em produção). Em outros ambientes (QA, local) perde-se o que houver
   de contextos; não há como migrar, pois o conceito some.
2. Cria `djen_modelos` (novo formato): `id`, `unidade_id`, `criado_em`,
   `artefato` JSON, `metricas` JSON, `tenant_id`; índice
   `(tenant_id, unidade_id, id)`.
3. Cria `djen_treinos` (novo formato; a fila): `id`, `unidade_id`, `token`
   (único no tenant), `motivo` (`automatico`|`manual`), `id_solicitado_por`
   (nulo no automático), `status` (`na_fila`, `executando`, `concluido`,
   `insuficiente`, `erro`), `etapa`, `etapas_concluidas`, `solicitado_em`,
   `iniciado_em`, `finalizado_em`, `logs` JSON, `metricas` JSON,
   `modelo_id`, `erro`, `tenant_id`. O estado do treino sai de
   `djen_contextos` e passa a viver só aqui.
4. Cria `djen_sugestoes`: `id`, `id_publicacao`, `unidade_id`, `modelo_id`,
   `score` (Float), `tenant_id`; único `(tenant_id, unidade_id,
   id_publicacao)`; índice `(tenant_id, unidade_id, modelo_id, score)` para
   ordenar e filtrar. Um novo modelo sobrescreve a linha.

FKs compostas com `tenant_id` (`fk_tenant`) como no resto do esquema;
`unidade_id` via `coluna_unidade()` (sem default).

**Downgrade:** remove as três tabelas novas e recria as cinco antigas
**vazias**, com a estrutura da head anterior. Perde-se: modelos, treinos e
sugestões (regeneráveis treinando de novo). `djen_classificacoes` e
`djen_classificacao_historico` não mudam em nenhum dos sentidos, então
nenhum rótulo da operação se perde.

## 5. API

Removidas: `/djen/contextos` (GET/POST), `/djen/contextos/<id>` (PUT/DELETE),
`/djen/contextos/<id>/classificar`, `/desfazer`, `/treinar`, `/previa`,
`/treinos`, `/djen/contextos/previa`, `/djen/acervo/classificar` (backend da
tela de classificação) e `/djen/busca-parte/nao-pertinentes` (sem uso no
front; gravava `origem='classificacao'`).

Novas (todas `PAPEIS_GESTAO`, `djen_habilitado`, unidade ativa):

- `GET /djen/sugestao` → modelo ativo (data, motivo, métricas), treino em
  curso (etapa, log), últimos 10 treinos, contagem atual de exemplos por
  classe e origem e o que falta para os mínimos, decisões novas desde o
  último treino e o N.
- `POST /djen/sugestao/treinar` → enfileira treino manual; 409/422 com
  mensagem se já houver um na fila.

Alteradas: `GET /djen/acervo` perde `contexto_id`, o `rotulo` por contexto
e o campo `contextos` dos itens (o filtro `rotulo` da operação continua); ganha por item `sugestao`
(`{score, interessa}` ou ausente) e aceita `sugestao=interessa|nao_interessa|sem`
e `ordem=sugestao` (score decrescente, sem sugestão por último, depois data).
Sem modelo ativo, nenhum desses campos aparece e os parâmetros são ignorados.
Tipos em `web/src/lib/types/djen.ts` acompanham.

## 6. Telas e textos

### 6.1 DJEN › Publicações

- Selo discreto ao lado da situação, só em publicação não decidida com
  sugestão: **"provável: interessa"** / **"provável: não interessa"**
  (variante `outline`, texto além da cor; `title` com "Sugestão do modelo,
  não é decisão. Score 0,82.").
- Ordenação: seletor novo "Ordem" com "Mais recentes" (padrão) e
  **"Mais provável primeiro"**.
- Filtro **"Sugestão"**: Todas / Provável: interessa / Provável: não
  interessa / Sem sugestão.
- Sem modelo ativo: nada disso aparece.

### 6.2 DJEN › Sugestão de relevância (nova, substitui o item de menu)

Item de menu **"Sugestão de relevância"** (`admin`, `prof`, `orient`), rota
`/djen/sugestao`. Conteúdo, de cima para baixo:

1. **Situação:** "Modelo ativo desde 14/12/2026, treinado com 812 exemplos"
   ou "Ainda não há modelo. Faltam 37 exemplos de *não interessa* e 8
   processos." Botão **Treinar agora** (desabilitado com motivo se já houver
   treino na fila). Linha: "Próximo treino automático após 100 decisões novas
   (faltam 41)."
2. **Treino em curso:** etapas e log (reaproveita a ideia do
   `treino-painel`, reescrito enxuto).
3. **Resultados do modelo ativo**, cada valor com uma frase de explicação ao
   lado (rascunho em 6.3).
4. **Histórico:** últimos treinos com data, motivo, status e F1.
5. Botão de ajuda (`ajuda-botao`) com a metodologia (rascunho em 6.4).

### 6.3 Rascunho das explicações por valor

- **Exemplos usados:** "Publicações que a unidade já decidiu em
  Publicações: 520 *interessa* e 292 *não interessa*."
- **Por origem:** "Importadas: 310. Vinculadas à mão: 40. Vinculadas
  automaticamente (chegaram por nome ou OAB): 150. Do processo, citando nome
  monitorado: 20. Descartadas: 292."
- **Fora do treino:** "48 publicações decididas não entraram: 30 vieram só
  do monitoramento do processo sem citar nome monitorado, 18 sem texto."
- **Divisão treino/teste:** "O modelo foi avaliado em publicações de
  processos que ele não viu no treino: 610 exemplos de 95 processos para
  aprender, 202 de 31 processos para testar. Separar por processo evita que
  ele acerte só por reconhecer o mesmo processo."
- **Precisão (0,84):** "Das publicações que o modelo marcou como *interessa*
  no teste, 84% de fato interessavam. Precisão baixa = muitos alarmes falsos."
- **Revocação (0,91):** "Das publicações que de fato interessavam, o modelo
  encontrou 91%. É o número mais importante aqui: o que ele deixa de achar
  pode ser um prazo perdido."
- **F1 (0,87):** "Resumo de precisão e revocação num número só; útil para
  comparar treinos, não para decidir sozinho."
- **Matriz de confusão:** tabela 2×2 com rótulos em texto: "interessava e o
  modelo disse interessa" (acerto), "não interessava e disse não interessa"
  (acerto), "não interessava e disse interessa" (**falso positivo**: custa
  uma leitura a mais), "interessava e disse não interessa" (**falso
  negativo**: a publicação importante iria para o fim da fila).
- **Falso negativo, por que importa:** "Uma publicação que interessa e foi
  sugerida como *não interessa* pode ser lida tarde. Por isso a sugestão
  nunca descarta nada: ela só ordena e destaca. Leia sempre a fila inteira."
- **Limiar (0,5):** "Score a partir de 0,5 vira *provável: interessa*. O
  score não é probabilidade: 0,8 não quer dizer 80% de chance; quer dizer
  apenas 'mais parecido com o que vocês importam do que 0,6'."
- **Teste temporal:** "Treinado com as publicações mais antigas e testado
  nas 20% mais recentes: mostra se o modelo continua bom para o que está
  chegando agora." Ou: "Ainda sem dados suficientes (precisa de 400 exemplos
  e 20 de cada tipo entre as recentes)."

### 6.4 Rascunho do help (metodologia)

> **De onde vêm os exemplos.** O modelo aprende com o que a unidade já faz
> em Publicações; não há tela de classificação. Importar uma publicação (uma
> ou em lote) ou vinculá-la à mão a um processo conta como *interessa*.
> Descartar (uma ou em lote) conta como *não interessa*. Publicação que
> chegou por nome monitorado ou OAB e foi vinculada automaticamente a um
> processo já cadastrado também conta como *interessa*. Se a decisão mudar
> (importar depois de descartar), vale a mais recente.
>
> **Por que algumas publicações ficam de fora.** O modelo responde a uma
> pergunta só: *a publicação que chegou por nome ou OAB interessa?*
> Publicações trazidas apenas pelo acompanhamento de um processo quase sempre
> interessam e quase nunca citam o nome monitorado. Se entrassem todas, o
> modelo aprenderia o atalho errado "não cita o nome = interessa". Por isso
> elas só entram quando algum destinatário tem exatamente um nome monitorado
> da unidade, e só como *interessa*. Publicações sem texto também ficam de
> fora.
>
> **Como é treinado.** As palavras e pares de palavras do texto viram
> números (TF-IDF) e uma regressão logística aprende o peso de cada uma,
> dando o mesmo peso às duas classes mesmo quando uma é mais comum. É um
> modelo simples e explicável; cada unidade tem o seu.
>
> **Como é avaliado.** Antes do modelo final, um modelo de teste aprende com
> 75% dos processos e é medido nos outros 25%, que ele não viu. Quando há
> dados, também é medido nas publicações mais recentes. O modelo final
> aprende com todos os exemplos; os números da tela vêm dessas avaliações.
>
> **Quando treina.** Sozinho quando houver exemplos suficientes (200, ao
> menos 50 de cada tipo, de 30 processos) e de novo a cada 100 decisões
> novas. "Treinar agora" antecipa.
>
> **O que a sugestão faz e não faz.** Mostra um selo, permite ordenar "mais
> provável primeiro" e filtrar. Nunca importa, vincula nem descarta. Erros
> acontecem; a decisão é sempre de quem lê.

Textos sem "DAJ", sem NPJ/faculdade/UFMG; "unidade" é o termo.

## 7. O que é removido

**Banco:** `djen_contextos`, `djen_publicacao_contextos`,
`djen_contexto_historico`, `djen_treinos` e `djen_modelos` no formato atual
(as duas últimas recriadas no formato novo).

**Back:** `gestaolegal/repositories/djen_contexto_repository.py`,
`gestaolegal/services/djen_contexto_service.py` (o treino migra para
`djen_sugestao_service.py` + `djen_sugestao_repository.py`); rotas de
contexto, `/djen/acervo/classificar`, `/djen/busca-parte/nao-pertinentes`;
em `djen_service.py` e `djen_acervo_repository.py`: `preparar_operacao`,
`contextos_operacao`, `propagar`, `sincronizar_publicacao`, filtros
`contexto_id`/`rotulo` de contexto e a junção de previsões por contexto;
`classificar_acervo`, `marcar_nao_pertinentes`; tabelas na lista de tabelas
com tenant (`tests/database/test_tenant_schema.py` e afins).

**Front:** rota `/djen/classificacao`; componentes `contextos.svelte`,
`contexto-editor.svelte`, `treino-painel.svelte`, `classificar-botao.svelte`,
`banco-exemplos.svelte` (já sem uso), `utils/contexto-djen.ts`; o modo
`treino` de `acervo.svelte` (criação de contexto, classificação rápida,
desfazer, texto integral para treino); item de menu "Acervo para treino
(experimental)"; tipos de contexto em `types/djen.ts`.

**Testes removidos junto com a funcionalidade** (revisão humana, pois tira
verificação de `tests/`): `tests/api/test_djen_contextos.py`,
`test_djen_contextos_regras.py`, `test_djen_contextos_criterios.py`,
`test_djen_contextos_treino.py`, `test_djen_treinos_historico.py`,
`tests/scripts/test_migration_djen_contextos.py`; os trechos de contexto em
`test_djen_exemplos.py`, `test_djen_sugestoes_partes.py`,
`test_tenant_vazamento.py`; e os ~15 testes Playwright `DJEN:` de contexto,
treino e classificação rápida em `tests/browser/frontend.spec.cjs` (linhas
846, 2586, 2626, 2877, 3459-3784). Nenhum teste de Publicações, importação,
descarte ou vínculo é removido. `test_djen_modelos_fila.py` é reescrito para
a fila por unidade.

**Docs:** referências a contextos em `docs/plano-djen.md`; os relatórios
datados de novembro ficam como registro histórico.

## 8. Testes novos

API (`tests/api/test_djen_sugestao.py`, SQLite):

- Rótulos: cada origem da tabela 2.1 vira a classe certa; `classificacao`
  e `captura` não entram; o mais recente vence (descartar e depois importar).
- Elegibilidade: nome/OAB entra nas duas classes; só processo entra só como
  *interessa* e só citando nome monitorado (igual após normalização; não
  por "contém"; monitor removido não conta); só processo descartado fica
  fora; sem origem fica fora; rótulo segue a unidade da comunicação.
- Mínimos: mensagens de `insuficiente` para cada falta; teste com menos de
  10 por classe recusa.
- Treino com dados sintéticos: métricas gravadas, sem IDs, artefato sem
  pickle; temporal só acima do limiar de dados.
- Gatilhos: primeiro modelo ao atingir mínimos; novo após N decisões; nada
  com treino em curso; `insuficiente` não reenfileira sem N novas.
- Permissões e isolamento: `estag_direito`/`colab_*` recebem 403; treino e
  sugestões de outra unidade e de outro tenant invisíveis.
- Acervo: sem modelo, nenhum campo/filtro/ordem; com modelo, selo só em
  pendente, filtro e `ordem=sugestao` corretos; decidida some do filtro.
- Worker: fila por unidade, prazo, execução presa vira erro (reescrita de
  `test_djen_modelos_fila.py`).

Migration: `tests/scripts/test_migration_djen_sugestao.py` sobe e desce
(SQLite) conferindo tabelas criadas/removidas e `djen_classificacoes`
intacta.

Playwright (com a API simulada por `page.route`, como os testes DJEN atuais):
tela nova sem modelo (o que falta, ajuda abre, Treinar agora); tela com
modelo (valores e explicações visíveis); Publicações com selo, filtro e
ordenação; sem modelo nada aparece; menu sem o item antigo.

## 9. Riscos e limites

- **Rótulo operacional não é verdade semântica.** Importar pode ser por
  cautela; descartar pode ser engano. Mitigação: a tela mostra a origem dos
  exemplos; a sugestão só ordena.
- **Assimetria do processo:** só positivos do processo entram; isso puxa
  levemente para *interessa* em textos que citam nome monitorado. Aceito por
  decisão (2); a tela mostra quantos são.
- **Falso negativo** é o erro caro: por isso não há ação automática e a
  revocação é destacada.
- **Retroalimentação:** a ordenação pode fazer a equipe decidir primeiro o
  que o modelo já acha que interessa, e o treino seguinte aprende mais disso.
  Mitigação parcial: o teste temporal mostra degradação; o padrão da lista
  continua por data.
- **Vazamento entre processos** por textos quase idênticos (mesma parte em
  processos diferentes) ainda pode inflar métricas; separar por processo
  reduz, não elimina.
- **Score não calibrado:** a tela nunca o chama de probabilidade.
- **Concorrência:** decisões durante o treino entram no próximo; o treino
  lê um retrato no início.
- **Remoção de testes** (seção 7) exige o "sim" do revisor.
- Fora do escopo: desativar o modelo, ajuste de limiar, aprendizado ativo,
  explicação por palavra.

## 10. Tamanho e entrega

- Removido: ~3.200 linhas de código e testes de contexto, ~1.000 do modo
  treino de `acervo.svelte` e ~1.000 do `frontend.spec.cjs`.
- Adicionado: ~1.300 a 1.600 (serviço/repositório ~400, migration ~150,
  rotas ~60, tela nova ~400, selo/filtro ~100, testes ~600).
- Um PR, em commits separados: (1) remoção de contextos + migration;
  (2) rótulos/treino/worker por unidade; (3) API e Publicações; (4) tela de
  resultados e help; (5) testes e docs.
- Sem `[ci-local]`: tem migration, contrato da API, permissões, back e
  front e testes de navegador. Verificação local: `make verify-alterados`
  (cai no completo por tocar migrations/tables) e o Playwright inteiro.
- Antes do PR sair de draft: `alembic -c migrations/alembic.ini heads` com
  uma única head.

## 11. Pontos para confirmar

1. **N = 100** decisões novas para retreinar (ou outro valor).
2. **Mínimo de 30 processos** e **≥ 10 por classe no teste** (antes 10 e
   "as duas classes").
3. Publicação só do processo **descartada** fica fora (leitura literal da
   decisão 2), mesmo citando nome monitorado.
4. Remover também `/djen/acervo/classificar` e
   `/djen/busca-parte/nao-pertinentes` (sem uso depois da mudança).
5. Selo **só em publicação não decidida** (nas decididas a sugestão some).
