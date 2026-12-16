# Plano: sugestão de relevância no DJEN

Status: **aprovado e implementado** no PR #522 (revisão 2, 15/12/2026, com
as respostas da seção 13). A revisão 2 incorpora as decisões do Roberto sobre a
revisão 1 (N = 100; 30 processos e 10 por classe no teste; descarte do
processo que cita nome monitorado entra como "não interessa") e os ajustes
das duas críticas aprovadas. A seção 12 lista o que mudou; a 13, o que ainda
precisa de decisão.

Substitui o "Acervo para treino (experimental)" e os contextos por um modelo
por unidade, treinado com as decisões que a operação já toma em DJEN ›
Publicações.

## 1. A pergunta e o que o modelo não faz

**Pergunta:** a publicação que chegou à unidade por um **nome monitorado ou
OAB** interessa à unidade (importar) ou não (descartar)?

- Uma sugestão por publicação e unidade; nunca importa, vincula nem
  descarta.
- Sem modelo ativo na unidade, a API não devolve sugestão e a tela não
  mostra nada (nem selo, nem ordenação, nem filtro).
- O número calculado é um **score**, não uma probabilidade calibrada. A tela
  não mostra o score, não usa "%", "chance" nem "provável". Scores de
  modelos diferentes não são comparáveis entre si.

## 2. O que os dados de produção mostram hoje

Contagem feita em 15/12/2026 no dump de produção do mesmo dia, restaurado
num MySQL local descartável, sem rede, apagado em seguida. Só agregados; os
tenants e unidades aparecem como A/B. "Elegível" segue a regra da seção 3.3.

| Unidade | Via | Exata/estimada | Origem do rótulo | Classe | Publicações |
| --- | --- | --- | --- | --- | ---: |
| A1 | só processo, sem citar nome monitorado | – | vínculo automático | interessa | 998 (fora) |
| A2 | nome | exata | descarte | não interessa | 3 |
| A2 | OAB | estimada | vínculo automático | interessa | 12 |
| A2 | OAB | exata | vínculo automático | interessa | 4 |
| A2 | só processo, sem citar nome | – | vínculo automático | interessa | 27 (fora) |
| B1 | nome | estimada | vínculo automático | interessa | 126 |
| B1 | nome | exata | importação | interessa | 4 |
| B1 | nome | exata | descarte | não interessa | 1 |
| B1 | nome | exata | vínculo automático | interessa | 16 |
| B1 | só processo, **citando** nome monitorado | – | vínculo automático | interessa | 50 |
| B1 | só processo, sem citar nome | – | vínculo automático | interessa | 420 (fora) |

Resumo por unidade (elegíveis, com texto):

| Unidade | Exemplos | Interessa | Não interessa | Decisões humanas (int./não int.) | Processos | Maior processo |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A1 | 0 | 0 | 0 | 0 / 0 | 0 | – |
| A2 | 19 | 16 | 3 | 0 / 3 | 6 | 5 (26%) |
| B1 | 197 | 196 | 1 | 4 / 1 | 69 | 32 (16%) |

Fila que receberia sugestão (chegou por nome/OAB, não decidida): A2, 61
(OAB exata: 27 pendentes e 34 sem comunicação); B1, 203 (nome exata, sem
comunicação). Nenhum rótulo com origem `classificacao` (tela antiga) e
nenhuma linha nas cinco tabelas de contextos, modelos e treinos.

**O que isso significa:**

1. **Nenhuma unidade treina tão cedo.** O gargalo é *não interessa*: há 4
   descartes no tenant inteiro, contra 50 exigidos por classe e 10 humanos
   por classe. Depois do deploy, a tela vai mostrar "ainda não há modelo" e
   o que falta, provavelmente por meses no ritmo atual.
2. **Positivos quase todos automáticos:** 208 de 212 (98%). Na unidade A2,
   **100% dos positivos (16 de 16) são vínculo automático por OAB**, acima
   do limite de 80% que as críticas pediram para destacar; em B1, nenhum é
   por OAB, mas 192 de 196 são automáticos (126 por nome estimado). A
   métrica principal (só decisão humana, seção 5) é a resposta a isso; o
   volume pequeno é o limite.
3. **Publicações chegadas por nome e nunca decididas** (203 em B1) são hoje
   o maior conjunto e não têm rótulo. Ver a seção 13, ponto 1.
4. A regra "processo citando nome" pesa: 50 dos 197 exemplos de B1.

## 3. Rótulos

### 3.1 Armazenamento: reaproveitar `djen_classificacoes`

`djen_classificacoes` (uma linha por publicação no tenant) e
`djen_classificacao_historico` já são gravadas pela operação:

| Ação em Publicações | Código atual | `rotulo` / `origem` | Tipo |
| --- | --- | --- | --- |
| Importar (uma ou lote), inclusive o que estava descartado | `importar_busca` | `relevante` / `busca_parte` | humana |
| Vincular à mão | `vincular` → `_vincular(manual=True)` | `relevante` / `vinculo_manual` | humana |
| Descartar (uma ou lote) | `descartar`, `descartar_acervo` | `irrelevante` / `descarte` | humana |
| Vínculo automático na captura | `registrar` → `_vincular(manual=False)` | `relevante` / `vinculo_automatico` | automática |
| Captura | `guardar` | `nao_classificado` / `captura` | – |
| Tela de classificação (sai) | `classificar_acervo` | qualquer / `classificacao` | legado |

As duas tabelas **não mudam**. Precedência, como o código faz hoje
(`_classificar_registro`): a decisão humana mais recente vence; o vínculo
automático só grava sobre `captura`, nunca sobre outra origem; repetição
idêntica não gera histórico nem muda a data.

**Unidade do rótulo:** a da comunicação atual (`djen_comunicacoes`, uma por
publicação no tenant). O histórico não grava unidade; atribuir decisões
antigas à unidade atual é uma aproximação, aceita porque um vínculo só muda
de unidade quando a publicação passa a pertencer ao processo de outra.

**Legado `classificacao`:** não entra no treino. Se for o rótulo atual de
uma publicação, ela fica fora até uma nova decisão operacional (contada em
"excluídos: rótulo da tela antiga"); não se reconstrói decisão pelo
histórico. Em produção não há nenhum. O export JSONL de exemplos continua e
o help diz que ele inclui o legado e não é a base do modelo.

### 3.2 Via de chegada

Por publicação e unidade, a partir de `djen_publicacao_origens` com
`unidade_id = U`:

- **nome**, **OAB** ou **nome+OAB**: há origem `tipo` `nome` e/ou `oab`;
- **exata** quando alguma dessas origens tem `estimada = false`; **estimada**
  quando todas são estimadas. A origem estimada (carga do acervo antigo)
  usou "o nome procurado está contido no destinatário"; ela continua
  valendo como "chegou por", porque é o melhor registro disponível, e a
  tela mostra as métricas das duas à parte;
- **só processo**: todas as origens são `tipo = 'processo'`;
- **sem origem em U**: fora.

### 3.3 Elegibilidade para o treino da unidade U

P entra quando todas valem:

1. A comunicação de P tem `unidade_id = U`.
2. O rótulo atual é `relevante` ou `irrelevante`, com origem `busca_parte`,
   `vinculo_manual`, `vinculo_automatico` ou `descarte`.
3. P tem texto e número de processo; o número é normalizado
   (`normalizar_cnj`) antes de agrupar. Número inválido fica fora
   (contado).
4. Via:
   - **nome/OAB**: entra com o rótulo atual, nas duas classes;
   - **só processo**: entra, **nas duas classes**, apenas se algum
     destinatário é igual, após `normalizar_chave`, a um nome monitorado da
     unidade (`djen_monitoramentos`, `tipo='parte'`, `removido = false`).
     Sem a citação, fica fora nas duas classes;
   - sem origem: fora.
5. **Texto duplicado:** publicações de texto idêntico (hash do texto
   normalizado) em processos diferentes ficam só uma vez (a de decisão
   humana, senão a mais antiga); as demais são contadas em "excluídos".

A comparação do ramo do processo é por igualdade, não "contém": cita
exatamente o nome. Os nomes são os monitorados no início do treino: remover
um monitor tira exemplos do próximo treino (registrado no manifesto, 6.3).

**Limite por processo:** se um processo passar de 10% dos exemplos, os
exemplos **automáticos** dele são amostrados (semente fixa) até 10%; os de
decisão humana ficam todos. A fatia do maior processo antes e depois é
gravada. Hoje: 26% em A2, 16% em B1.

### 3.4 Quem recebe sugestão (inferência)

Publicações acessíveis a U, que **chegaram por nome ou OAB em U**, com
texto, e que **não foram decididas**: sem comunicação em **nenhuma**
unidade, ou comunicação `pendente` em U. Publicação vinculada ou descartada
em outra unidade não recebe selo em U (o Importar seria recusado). Só
processo não recebe sugestão.

## 4. Treino

### 4.1 Algoritmo (reaproveitado de `djen_contexto_service.py`)

`Pipeline(TfidfVectorizer, LogisticRegression)`: unigramas e bigramas,
`strip_accents='unicode'`, `lowercase`, `max_features=20000`,
`sublinear_tf`; `class_weight='balanced'`, `max_iter=1000`,
`random_state=42`. Artefato JSON (vocabulário, idf, coeficientes,
intercepto), sem pickle; teste garante que o score refeito do JSON é igual
ao do estimador, inclusive no limiar. Limiar fixo 0,5, nunca ajustado no
teste. O modelo final aprende com todos os exemplos elegíveis.

### 4.2 Mínimos

Todos obrigatórios; faltando um, o treino termina `insuficiente` com as
contagens:

| Condição | Valor | Por quê |
| --- | --- | --- |
| Exemplos elegíveis | 200 | mantém |
| Por classe | 50 | mantém |
| Processos distintos | 30 | decidido |
| Processos por classe | 5 | cinco dobras precisam das duas classes |
| **Decisões humanas por classe** | 10 | "10 de cada classe no teste": na validação cruzada todo exemplo é testado uma vez, e a métrica principal só usa decisões humanas |

A mensagem lista as contagens atuais e o mínimo de cada item; se as
contagens bastam mas a distribuição entre dobras falha, diz isso, sem
prometer que "faltam X".

## 5. Avaliação

### 5.1 Validação cruzada por processo (principal)

`StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)`, grupos =
CNJ normalizado, e `cross_val_predict` com o `Pipeline` inteiro: o
vocabulário é reaprendido em cada dobra, sem vazamento. Cada exemplo recebe
um score de um modelo que não viu nenhuma publicação do seu processo. Sem
tentar sementes.

**Métrica principal:** precisão, cobertura (revocação) e matriz de
confusão da classe *interessa*, **só sobre exemplos de decisão humana
vindos por nome/OAB** (`busca_parte`, `vinculo_manual`, `descarte`).

**À parte**, cada uma com seus números absolutos:

- vínculo automático por nome/OAB;
- só processo citando nome monitorado;
- por via: nome × OAB × nome+OAB;
- por origem do rótulo;
- exata × estimada;
- prevalência de *interessa* e a referência "sempre interessa" (precisão
  igual à prevalência, cobertura 100%), para mostrar o que o modelo
  acrescenta.

Toda fração aparece como "42 de 50"; com denominador abaixo de 20 a tela
marca "poucos exemplos, só indicativo". Também se grava quantos processos
cada classe tem.

### 5.2 Teste por data (retrospectivo, informativo)

Leitura escolhida: **retrospectiva por data da publicação, com os rótulos,
as origens e os monitores de hoje**. Não reproduz a operação passada e a
tela diz isso.

- Corte por **data inteira**: a data D é a menor tal que as publicações com
  `data_disponibilizacao >= D` somem até 20% dos exemplos; empates de data
  ficam todos no teste.
- Treina com as anteriores a D; do **teste** saem as publicações de
  processos que aparecem no treino (a sugestão é para processo novo).
- Só roda se, depois disso, o treino tiver ≥ 100 exemplos e ≥ 25 por
  classe e o teste ≥ 20 por classe, com vocabulário não vazio. Senão,
  "indisponível" com o motivo: nunca métrica zero, nunca impede o modelo.
- Mostra período, quantidade e quantos foram tirados do teste.

### 5.3 Concordância com a operação

Ao treinar de novo, mostra "das N decisões humanas desde o último modelo
que tinham sugestão, X coincidiram". Exige que a sugestão de publicação
decidida não seja apagada (6.4). É indicador, não métrica de qualidade: a
ordenação pode influenciar a decisão.

## 6. Fila, worker e inferência

### 6.1 Um treino ativo por unidade (no banco)

`djen_sugestao_treinos.ativo`: `1` enquanto `na_fila` ou `executando`,
`NULL` ao terminar, com única `(tenant_id, unidade_id, ativo)`. O pedido
(botão ou worker) é um INSERT: violação da única significa "já há treino",
sem corrida entre conferir e inserir.

- **Claim:** `UPDATE ... SET status='executando', iniciado_em=agora
  WHERE id=? AND status='na_fila'`; segue só com 1 linha afetada.
- **Conclusão:** modelo novo e `status='concluido', ativo=NULL` na mesma
  transação, com `WHERE id=? AND token=? AND status='executando'`; com 0
  linhas (expirou, outro assumiu), descarta o resultado. Preserva a proteção
  de `concluir_treino` atual.
- **Expiração:** `executando` há mais de 15 min vira `erro` (UPDATE
  condicional ao token).
- **Modelo ativo:** o de maior `id` da unidade; o anterior segue ativo
  durante o treino e quando o treino falha. A tela distingue "falhou, o
  modelo anterior continua" de "sem modelo".

### 6.2 Gatilhos

- **Primeiro modelo:** o worker calcula em SQL, por unidade, um limite
  inferior dos mínimos de 4.2 só pelo ramo nome/OAB (o ramo do processo só
  acrescenta). Atingido, enfileira um treino `automatico`. A regra completa
  roda no treino.
- **Retreino: N = 100 decisões humanas novas**, contadas como publicações
  distintas da unidade com evento em `djen_classificacao_historico` de
  origem `busca_parte`, `vinculo_manual` ou `descarte` e `id` maior que o
  **corte da última tentativa em qualquer estado final** (`concluido`,
  `insuficiente`, `erro`). Vínculo automático não conta: ele cresce sozinho
  com a captura. Uma publicação corrigida três vezes conta uma vez.
- **Sem laço:** depois de `insuficiente` ou `erro`, a próxima tentativa
  automática só vem com mais 100 decisões humanas; o primeiro modelo só
  volta a enfileirar se o limite inferior subir desde a última tentativa.
- **Treinar agora:** `admin`, `prof`, `orient` (`PAPEIS_GESTAO`), na unidade
  ativa; funciona a qualquer momento, inclusive após falha.
- **Corte:** o maior `id` do histórico lido no início do treino. Um
  commit tardio com `id` menor pode escapar da contagem do gatilho; o efeito
  é atrasar o próximo retreino em uma decisão. O treino em si sempre lê o
  estado atual inteiro, então nada se perde dele.

### 6.3 Retrato e rastreabilidade

No início, numa só transação de leitura (`REPEATABLE READ`, retrato
consistente), o treino materializa textos, rótulos, origens, unidade,
monitores e o corte; faz commit e só então processa. Os logs de etapa são
gravados depois, sem reler dados.

Cada treino guarda em `djen_sugestao_treinos.manifesto` (JSON, **nunca**
devolvido pela API nem mostrado): por exemplo, `id_publicacao`, rótulo,
origem, via, exata/estimada, grupo (CNJ), dobra e SHA-256 do texto; os
`id` e o hash do valor dos monitores usados; a versão da regra
(`regra_versao`), o corte do histórico e as versões de Python, scikit-learn
e numpy. Basta para reproduzir o recorte e conferir se um texto mudou; o
texto em si não é guardado de novo, então texto alterado depois pode ser
verificado mas não reconstruído.

### 6.4 Inferência

- O worker pontua em lotes de 500 as publicações da seção 3.4 sem linha em
  `djen_sugestoes` com o modelo ativo e o hash do texto atual.
- **Nunca toca em publicação decidida:** não cria, não atualiza, não apaga.
  A linha antiga fica para a concordância (5.3).
- Gravação condicional: não sobrescreve linha de modelo mais novo.
- Sem texto: grava a linha com `score` nulo; aparece como "sem sugestão" e
  não bloqueia o lote.
- `guardar` apaga a sugestão da publicação quando o texto muda (hash); a
  inferência refaz.
- **Leitura:** a API só usa linha cujo `modelo_id` é o ativo, com score não
  nulo, e revalida na mesma consulta que a publicação continua não decidida.
  Com modelo novo, enquanto as linhas são refeitas, a tela mostra
  "Atualizando sugestões (X de Y)" e não mistura scores de dois modelos.
- **Ordem do worker:** primeiro inferência de todas as unidades (até 60 s
  cada), depois no máximo um treino por ciclo (até 10 min). Um treino longo
  atrasa as sugestões das outras unidades em minutos; o help diz "as
  sugestões de publicações novas aparecem em alguns minutos".

### 6.5 Worker

`scripts/processar_djen_modelos.py` e o serviço `djen-ml-worker` do compose
continuam, com subprocesso e prazo. Muda a chave: de contexto para unidade
(`--tenant --unidade [--treino ID]`). Sem mudança em `docker-compose*.yml`.
A latência da fila é variável: "ciclo seguinte" é minutos, não 15 s.

## 7. Banco e migration

Uma migration, `down_revision` = head atual (`d6e7f8a9b0c1`; conferir
`alembic heads` antes de sair de draft). **Nomes novos**, para que repetir
a migration ou rodar código antigo não confunda tabela velha com nova.

**Upgrade (idempotente, cada passo com `has_table`):**

1. Imprime a contagem de linhas, por tenant, de `djen_contextos`,
   `djen_publicacao_contextos`, `djen_contexto_historico`, `djen_modelos` e
   `djen_treinos`.
2. Remove as cinco, nessa ordem: `djen_contexto_historico`,
   `djen_publicacao_contextos`, `djen_treinos`, `djen_modelos`,
   `djen_contextos` (nenhuma outra tabela as referencia).
3. Cria `djen_sugestao_modelos`: `id`, `unidade_id`, `treino_id`,
   `criado_em`, `artefato` JSON, `metricas` JSON, `tenant_id`; índice
   `(tenant_id, unidade_id, id)`.
4. Cria `djen_sugestao_treinos`: `id`, `unidade_id`, `token` (único no
   tenant), `ativo` (anulável; única `(tenant_id, unidade_id, ativo)`),
   `motivo` (`automatico`|`manual`), `id_solicitado_por`, `status`
   (`na_fila`, `executando`, `concluido`, `insuficiente`, `erro`), `etapa`,
   `etapas_concluidas`, `solicitado_em`, `iniciado_em`, `finalizado_em`,
   `corte_historico_id`, `logs` JSON, `metricas` JSON, `manifesto` JSON
   (o JSON do MySQL comporta o manifesto inteiro), `erro`, `tenant_id`.
5. Cria `djen_sugestoes`: `id`, `id_publicacao`, `unidade_id`, `modelo_id`,
   `score` (Float, anulável), `texto_hash`, `calculada_em`, `tenant_id`;
   única `(tenant_id, unidade_id, id_publicacao)`; índice
   `(tenant_id, unidade_id, modelo_id, score)`.

FKs compostas com `tenant_id` (`fk_tenant`); `unidade_id` via
`coluna_unidade()`. A unidade de sugestão e modelo é a mesma por
construção; um teste confere.

**Perde-se no upgrade:** contextos, relações e rótulos por contexto,
histórico contextual (decisões humanas que **não se regeneram**), treinos e
modelos antigos (não reproduzíveis exatamente). Produção, no dump de
15/12: zero linhas nas cinco. QA e local podem ter dados: o roteiro manda
fazer o backup.

**Downgrade:** remove as três tabelas novas (`has_table`) e recria as cinco
antigas **vazias**, com a estrutura exata da head anterior. É reversão de
estrutura, não de dados, e isso está escrito no corpo da migration. Perde
modelos, treinos e sugestões (regeneráveis treinando de novo).
`djen_classificacoes`, histórico, publicações, comunicações, acessos,
origens, processos e eventos não mudam em nenhum sentido.

**Roteiro de deploy (nota do PR e do release):**

1. `mysqldump` das cinco tabelas antigas (com dados), guardado fora do
   volume do banco.
2. **Parar o `djen-ml-worker`** antes do `migrate`: o antigo lê as
   tabelas a cada 15 s e um treino em curso seguraria o DROP em espera de
   *metadata lock*. A API antiga sai junto, como em todo deploy.
3. `migrate`; conferir a contagem impressa.
4. Subir API e worker novos.

**Recuperação:** falha no meio do upgrade → corrigir e rodar de novo (cada
passo pula o que já foi feito). Voltar à versão anterior → imagem anterior,
`alembic downgrade`, restaurar o dump do passo 1 nas tabelas recriadas.

**Teste da migration:** em SQLite, o esquema inspecionado antes do upgrade
é igual ao de depois do downgrade (colunas, índices, únicas, FKs);
repetir o upgrade depois de falha simulada no meio funciona. Uma rodada
upgrade → downgrade → upgrade em MySQL descartável, com dados nas tabelas
antigas e nas preservadas, citada no PR (os testes automáticos são SQLite).

## 8. API

Removidas: `/djen/contextos` (GET/POST), `/djen/contextos/<id>` (PUT/DELETE),
`/djen/contextos/<id>/classificar`, `/desfazer`, `/treinar`, `/previa`,
`/treinos`, `/djen/contextos/previa`, `/djen/acervo/classificar` e
`/djen/busca-parte/nao-pertinentes` (sem uso no front; delegava à anterior).
Teste de contrato: as rotas retiradas respondem 404 e não gravam nada.

Novas (`PAPEIS_GESTAO`, `djen_habilitado`, unidade ativa):

- `GET /djen/sugestao`: modelo ativo (data, motivo, métricas públicas),
  treino em curso (etapa, log), últimos 10 treinos, contagens atuais e o
  que falta, decisões humanas desde a última tentativa e o N, progresso da
  atualização de sugestões. Nunca devolve o manifesto.
- `POST /djen/sugestao/treinar`: enfileira treino manual; 409 com mensagem
  se já houver um ativo.

Alteradas: `GET /djen/acervo` perde `contexto_id`, o `rotulo` por contexto e
o campo `contextos` (o filtro `rotulo` da operação continua); ganha por item
`sugestao` (`"interessa"`/`"nao_interessa"`, sem o score) e aceita
`sugestao=interessa|nao_interessa|sem` e `ordem=sugestao` (score
decrescente, sem sugestão por último, depois data e `id` decrescentes, para
paginação estável). Sem modelo ativo, nada disso aparece e os parâmetros
são ignorados. A seleção de todo o resultado, o export e as ações em lote
usam o mesmo filtro. `GET /djen/acervo/<id>` mostra o histórico operacional
(`djen_classificacao_historico`) como "Histórico de decisões", sem a
consulta ao histórico de contexto nem o rótulo "Legado (sem contexto)".
Tipos em `web/src/lib/types/djen.ts` acompanham.

## 9. Telas e textos

### 9.1 DJEN › Publicações

- Selo discreto só em publicação não decidida: **"Sugestão: interessa"** /
  **"Sugestão: não interessa"** (`outline`, texto além da cor, sem score).
- Seletor "Ordem": "Mais recentes" (padrão) e **"Sugestão de interesse
  primeiro"**.
- Filtro **"Sugestão"**: Todas / Sugestão: interessa / Sugestão: não
  interessa / Sem sugestão. Com filtro ativo, aviso fixo: "Filtrando pela
  sugestão do modelo, que erra" com "remover filtro" a um clique.
- **Descartar em lote com filtro de sugestão ativo:** confirmação com a
  contagem: "Descartar 37 publicações? Você filtrou pela sugestão do modelo,
  que erra: publicações que interessam podem estar entre elas. Cada descarte
  ensina o modelo no próximo treino." Botões "Descartar 37" e "Cancelar".
- Sem modelo ativo: nada disso aparece.
- `/djen/classificacao` redireciona para `/djen/sugestao` com um aviso de
  que a tela foi substituída.

### 9.2 DJEN › Sugestão de relevância (substitui o item de menu)

Item **"Sugestão de relevância"** (`admin`, `prof`, `orient`), rota
`/djen/sugestao`:

1. **Situação:** "Modelo ativo desde 14/12/2026" ou "Ainda não há modelo"
   com a tabela do que falta (atual × mínimo por item de 4.2). Botão
   **Treinar agora**. "Próximo treino automático após 100 decisões novas
   (faltam 41)". "Atualizando sugestões (120 de 264)" quando for o caso.
2. **Treino em curso:** etapas e log.
3. **Resultados do modelo ativo**, com a frase de explicação ao lado de
   cada valor (9.3) e o aviso no topo: "Os números principais valem para
   publicações importadas, vinculadas à mão ou descartadas por pessoas."
4. **Histórico:** últimos treinos com data, motivo, status, precisão e
   cobertura (sem F1).
5. **Ajuda** (`ajuda-botao`, acessível por teclado e toque) com a
   metodologia (9.4).

### 9.3 Explicações por valor (rascunho)

- **Exemplos usados:** "Publicações já importadas, vinculadas ou
  descartadas na unidade: 520 com rótulo *interessa* e 292 com *não
  interessa*."
- **Duas dimensões, sem somar uma com a outra.** *Como o rótulo surgiu:*
  importadas 310, vinculadas à mão 40, vinculadas automaticamente 170,
  descartadas 292. *Como a publicação chegou:* por nome 600 (exata 450,
  estimada 150), por OAB 192, só pelo processo citando nome monitorado 20.
- **Fora do treino:** "48 não entraram: 30 vieram só do processo sem citar
  nome monitorado, 10 sem texto, 5 com texto repetido, 3 com rótulo da tela
  antiga."
- **Como foi avaliado:** "Cada publicação foi avaliada por um modelo que
  não viu nenhuma publicação do mesmo processo (cinco rodadas, cada uma
  deixando de fora um quinto dos processos)."
- **Precisão — 42 de 50:** "Das publicações decididas por pessoas que o
  modelo sugeriu como *interessa*, 42 tinham rótulo *interessa* na
  operação. Precisão baixa: muitas sugestões que não se confirmam."
- **Cobertura (revocação) — 45 de 48:** "Das publicações com rótulo
  *interessa*, o modelo sugeriu 45. É o número mais importante aqui: o que
  ele deixa de achar fica sem destaque e pode ser lido mais tarde."
- **Matriz de confusão:** 2×2 com textos: "*interessa* e sugerida
  *interessa*", "*não interessa* e sugerida *não interessa*", "*não
  interessa* mas sugerida *interessa*" (**falso positivo**: uma leitura a
  mais), "*interessa* mas sugerida *não interessa*" (**falso negativo**).
- **Falso negativo, por que importa:** "Uma publicação que interessa e foi
  sugerida como *não interessa* vai para o fim da fila se você ordenar pela
  sugestão, e some se você filtrar por *Sugestão: interessa*. Por isso a
  ordem padrão continua por data e a sugestão nunca descarta nada."
- **Comparação simples:** "Marcar tudo como *interessa* acertaria 48 de 48
  na cobertura e 48 de 80 na precisão. O modelo vale a pena quando melhora
  a precisão sem perder muita cobertura."
- **Limiar:** "Acima de um ponto fixo, o modelo sugere *interessa*. O
  valor calculado não é chance nem garantia, e não se compara entre
  modelos diferentes."
- **Detalhes por grupo:** tabela com as mesmas medidas para vínculo
  automático, processo citando nome, nome × OAB, exata × estimada; "poucos
  exemplos, só indicativo" abaixo de 20.
- **Teste por data:** "Treinado com publicações anteriores a 01/10/2026 e
  testado nas 180 posteriores de processos que ele não tinha visto. Usa os
  rótulos de hoje: não reproduz o que a equipe sabia na época." Ou:
  "Indisponível: depois de separar os processos, sobraram 12 exemplos de
  *não interessa* no teste (mínimo 20)."
- **Concordância:** "Das 60 decisões desde o modelo anterior que tinham
  sugestão, 51 coincidiram. A sugestão pode influenciar a decisão; isto não
  mede qualidade."

### 9.4 Help (metodologia, rascunho)

> **De onde vêm os exemplos.** O modelo aprende com o que a unidade faz em
> Publicações; não há tela de classificação. Importar (uma ou em lote) ou
> vincular à mão conta como *interessa*. Descartar (uma ou em lote) conta
> como *não interessa*. Publicação que chegou por nome monitorado ou OAB e
> foi vinculada automaticamente a um processo já cadastrado também conta
> como *interessa*. Se a decisão de uma pessoa mudar, vale a mais recente;
> um vínculo automático nunca muda a decisão de uma pessoa.
>
> **A pergunta.** *A publicação que chegou por nome ou OAB interessa à
> unidade?* Publicações trazidas só pelo acompanhamento de um processo
> quase sempre interessam e quase nunca citam o nome monitorado; se
> entrassem todas, o modelo aprenderia o atalho "não cita o nome =
> interessa". Por isso elas só entram quando algum destinatário tem
> exatamente um nome monitorado da unidade, como *interessa* ou como *não
> interessa*, conforme a decisão. Publicações antigas cuja chegada foi
> deduzida (origem "estimada") contam como chegadas por nome ou OAB. Ficam
> fora: sem texto, texto repetido em outro processo e o que foi marcado na
> antiga tela de classificação.
>
> **Como é treinado.** As palavras e pares de palavras do texto viram
> números (TF-IDF) e uma regressão logística aprende o peso de cada uma,
> dando o mesmo peso total às duas classes. É um modelo simples; cada
> unidade tem o seu.
>
> **Como é avaliado.** Os processos são divididos em cinco partes; cada
> parte é testada por um modelo treinado nas outras quatro. Os números
> principais usam só as publicações decididas por pessoas; os vínculos
> automáticos aparecem à parte. O modelo final aprende com todos os
> exemplos; os números são da avaliação, não um teste do modelo final.
>
> **Quando treina.** Sozinho quando houver exemplos suficientes (200, ao
> menos 50 de cada tipo, de 30 processos, e 10 decisões de pessoas de cada
> tipo) e de novo a cada 100 decisões novas de pessoas. "Treinar agora"
> antecipa. As sugestões de publicações novas aparecem em alguns minutos.
>
> **O que a sugestão faz e não faz.** Mostra um selo nas publicações ainda
> não decididas e permite ordenar e filtrar. Nunca importa, vincula nem
> descarta. Ela erra; a decisão é sempre de quem lê.
>
> **Exportação de exemplos.** O arquivo exportado inclui rótulos antigos e
> não é a base de treino do modelo.

Textos sem "DAJ", sem NPJ/faculdade/UFMG; "unidade" é o termo.

## 10. O que é removido

**Banco:** as cinco tabelas da seção 7.

**Back:** `djen_contexto_repository.py` e `djen_contexto_service.py` (o
treino migra para `djen_sugestao_service.py` + `djen_sugestao_repository.py`);
rotas da seção 8; em `djen_service.py` e `djen_acervo_repository.py`:
`preparar_operacao`, `contextos_operacao`, `propagar`,
`sincronizar_publicacao`, filtros e junções de contexto, histórico
contextual em `detalhe`, `classificar_acervo`, `marcar_nao_pertinentes`.

**Front:** rota `/djen/classificacao` (vira redirecionamento);
`contextos.svelte`, `contexto-editor.svelte`, `treino-painel.svelte`,
`classificar-botao.svelte`, `banco-exemplos.svelte` (já sem uso),
`utils/contexto-djen.ts`; o modo `treino` de `acervo.svelte`; item de menu;
tipos de contexto e o comentário de `nao-pertinentes` em `types/djen.ts`.

**Testes removidos com a funcionalidade** (exige o "sim" do revisor):
`test_djen_contextos.py`, `test_djen_contextos_regras.py`,
`test_djen_contextos_criterios.py`, `test_djen_treinos_historico.py`,
`tests/scripts/test_migration_djen_contextos.py` e os ~15 Playwright `DJEN:`
de contexto e classificação rápida. **Portados, não apagados:** as
asserções de `test_djen_contextos_treino.py` que valem para qualquer treino
(vocabulário só do treino, artefato sem pickle, determinismo com a mesma
base) e as de isolamento, precedência humana, atomicidade e *fencing* do
worker; `test_djen_exemplos.py:46` e `test_tenant_vazamento.py:520`, que
usam `/djen/acervo/classificar` para preparar rótulos, passam a prepará-los
com Importar/Descartar **mantendo as asserções**;
`test_djen_modelos_fila.py` é reescrito para a fila por unidade.
`test_tenant_schema.py`, `test_multitenant_mysql.py` e a tabela de rotas de
`test_tenant_vazamento.py` ganham as três tabelas e as duas rotas novas.

**Docs:** referências a contextos em `docs/plano-djen.md`; os relatórios
datados de novembro ficam como registro.

## 11. Testes novos

API (`tests/api/test_djen_sugestao.py`, SQLite):

1. **Rótulos:** cada origem de 3.1 vira a classe certa; `classificacao` e
   `captura` ficam fora; humana mais recente vence; automático não
   sobrescreve humano; `classificacao` cobrindo decisão operacional antiga
   fica fora e é contada.
2. **Elegibilidade:** nome e OAB nas duas classes; só processo nas duas
   classes só citando nome (igualdade após normalização; acento, caixa e
   espaços; nome parcial e homônimo parcial não contam; monitor removido,
   adicionado e renomeado); origem estimada por "contém" conta como chegada;
   processo + nome estimado; várias origens sem duplicar amostra; sem
   origem em U com origem em V; rótulo que muda de unidade com vínculo
   automático; CNJ com e sem máscara no mesmo grupo; texto duplicado entre
   processos.
3. **Mínimos:** cada falta gera `insuficiente` com as contagens; menos de
   10 humanos por classe recusa.
4. **Avaliação:** métrica principal só sobre humanos; métricas por via,
   origem e exata/estimada; palavra que só existe numa dobra não entra no
   vocabulário das outras; score do JSON igual ao do estimador, inclusive
   em 0,5; teste por data com datas empatadas, treino monoclasse ou vazio
   após a purga ("indisponível", não zero); limite por processo preserva
   humanos.
5. **Fila:** dois pedidos simultâneos (manual × manual, manual ×
   automático) resultam em um treino; claim condicional; conclusão tardia
   de treino expirado não publica modelo; `insuficiente` e `erro` não
   reenfileiram no ciclo seguinte; N conta publicações humanas distintas
   desde a última tentativa; worker atende todas as unidades.
6. **Inferência:** nunca cria, altera ou apaga sugestão de publicação
   decidida, nem muda `situacao`, rótulo ou cria comunicação; publicação
   decidida em outra unidade sem selo; sem texto vira "sem sugestão";
   texto alterado invalida; linha de modelo antigo invisível e não
   sobrescreve a nova.
7. **Acervo/API:** sem modelo, nada aparece e parâmetros são ignorados;
   selo só em não decidida; filtros, `ordem=sugestao` com paginação estável
   e seleção global/export/lote coerentes; permissões (`estag_direito`,
   `colab_*` → 403) e isolamento entre unidades e tenants; rotas retiradas
   → 404 sem gravar; manifesto nunca na resposta.

Migration: `tests/scripts/test_migration_djen_sugestao.py` (7, "Teste da
migration") e a rodada em MySQL descartável.

Playwright: com `page.route`, tela nova sem modelo (o que falta, ajuda por
teclado, Treinar agora), com modelo (valores e explicações), selo, filtro,
ordem e confirmação do descarte em lote sob filtro; menu sem o item antigo;
redirecionamento da rota antiga. **Sem simulação**, um fluxo contra a API
real: Publicações sem modelo não mostra selo, e descartar e importar
continuam funcionando. Os testes novos entram em `scripts/verify_modulos.py`
(módulo `djen`).

## 12. O que mudou da revisão 1

- Descarte do processo citando nome entra como *não interessa* (decisão).
- Seção 2: contagem real e suas consequências.
- Métrica principal só sobre decisão humana; demais à parte, por via,
  origem e exata/estimada; referência "sempre interessa".
- Validação cruzada agrupada (5 dobras) no lugar do corte único; teste por
  data retrospectivo, cortando o teste, com salvaguardas.
- Mínimos: 30 processos, 5 por classe, 10 humanos por classe.
- Deduplicação, limite por processo, legado `classificacao` explícito.
- Fila com unicidade no banco, claim e conclusão condicionais, gatilho sem
  laço contando só decisões humanas, retrato consistente, manifesto interno.
- Inferência nunca toca decidida; regra entre unidades; invalidação por
  texto; sem mistura de modelos.
- Migration com nomes novos, idempotente, contagens, backup, worker parado,
  recuperação e ensaio em MySQL.
- Textos: "Sugestão:" no lugar de "provável", cobertura, frações com
  denominador, sem F1 no histórico, sem score na tela; confirmação no
  descarte em lote sob filtro.

**Pedidos das críticas não adotados, e por quê:**

- **Auditoria prospectiva de amostra sem sugestão** (crítica 2): exigiria
  uma fila de revisão, que é a tela de classificação que a decisão 2 tirou.
  Fica como próximo passo; a concordância (5.3) dá um sinal parcial.
- **Dois PRs** (crítica 1, recomendado): os nomes novos já resolvem o risco
  de repetição que motivava a separação; fica um PR em commits separados.
- **Snapshot temporal operacional** (opção b da crítica 2): sem histórico
  de origens e monitores, não há como reconstruir; o manifesto passa a
  coletar o que permitiria isso no futuro.
- **Estimativa de incerteza** (intervalos): as frações com denominador e o
  aviso de poucos exemplos cobrem o essencial nesta etapa.
- **Testes de *locking* em MySQL automáticos:** o CI não tem MySQL; a
  unicidade é garantida por índice único (vale igual em SQLite) e a rodada
  em MySQL descartável fica registrada no PR.

## 13. Decisões da seção 13 (15/12/2026)

1. Publicação sem decisão **não** conta como *não interessa*; só o descarte.
2. O vínculo automático por OAB treina com peso normal e aparece à parte nas
   métricas (a nota principal usa só decisões de pessoas). Sem configuração
   de peso; se a escolha mudar, troca-se no código.
3. PR inteiro agora.

Texto original das perguntas:


1. **Sem negativos, não há modelo.** Hoje há 4 descartes no tenant
   inteiro. Seguir assim (o modelo aparece quando a equipe tiver descartado
   50 publicações por nome/OAB numa unidade) ou contar como *não interessa*
   a publicação chegada por nome/OAB **sem decisão há mais de X dias**
   (203 em B1)? A segunda muda a regra de rótulo e entra no plano só com
   sua decisão. Recomendação: seguir como está; a funcionalidade custa pouco
   para esperar, e "ignorada" não é o mesmo que "não interessa".
2. **Na unidade A2, 100% dos positivos são vínculo automático por OAB**
   (16 de 16). A premissa "o que vem do processo quase nunca cita nome"
   continua valendo (A2 não monitora nomes), mas o modelo de A2, quando
   existir, aprenderá sobretudo "publicação de processo conhecido via OAB".
   A métrica principal só humana expõe isso. Decidir se basta mostrar ou
   se a via OAB automática deve ter peso menor.
3. **Vale implementar agora?** Com os dados de hoje, o que se vê depois do
   deploy é a limpeza dos contextos e uma tela dizendo o que falta; a
   sugestão só aparece quando uma unidade atingir os mínimos.
   Alternativa: só a remoção dos contextos agora e a sugestão num PR
   posterior, quando houver dados. Recomendação: seguir com o PR inteiro,
   para que a contagem e o treino automático já estejam prontos quando os
   descartes chegarem.

## 14. Tamanho e entrega

- Removido: ~3.200 linhas de contexto (código e testes), ~1.000 do modo
  treino de `acervo.svelte`, ~1.000 do `frontend.spec.cjs`.
- Adicionado: ~1.800 a 2.200 (serviço e repositório ~550, migration ~250,
  rotas ~80, tela nova ~450, Publicações ~150, testes ~800).
- Um PR, commits separados: (1) remoção dos contextos e migration;
  (2) rótulos, treino e fila por unidade; (3) inferência, API e
  Publicações; (4) tela de resultados e help; (5) testes e docs.
- Sem `[ci-local]`: migration, contrato, permissões, back e front, testes
  de navegador. Local: `make verify-alterados` (cai no completo) e o
  Playwright inteiro; `alembic heads` com uma head.
