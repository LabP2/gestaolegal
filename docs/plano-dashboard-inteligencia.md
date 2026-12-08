# Plano: dashboard de inteligência (issue #309)

Plano aprovado pelo dono em 07/12/2026 (as dez recomendações do §9 foram
aceitas). Não implementa nada. Decisão do dono: **sem Superset**; tudo no
dashboard existente (SvelteKit + Flask/SQLAlchemy Core), com gráficos em
Apache ECharts. A issue foi renomeada para "Dashboard de inteligência
(ECharts)".

Este plano divide a infraestrutura com o plano do dashboard da PJUFMG
(`docs/plano-dashboard-pjufmg.md`, ainda no checkout `anthias`): os mesmos endpoints
de agregação e os mesmos componentes de gráfico (§4 e §5). Os indicadores de
processo (estoque, polo, êxito, prazos) ficam lá; aqui ficam casos,
orientações, pessoas atendidas, equipe e carga.

## 1. Ponto de partida

A primeira parte da #309 já está em produção (#453, 01/12/2026):

| Peça | Onde |
|---|---|
| Rota | `web/src/routes/(dashboard)/dashboard/` (`+page.ts` carrega, `+page.svelte` desenha). Item na sidebar e atalho na inicial. |
| Papéis | `DASHBOARD_ROLES = ("admin", "orient", "prof")` no controller; `DASHBOARD_PAPEIS` em `web/src/lib/types/dashboard.ts`. |
| Endpoint | `GET /api/relatorio/dashboard?data_inicio&data_final&areas&orientador&estagiario` (`relatorio_controller.py` → `RelatorioService.dashboard` → `RelatorioRepository`). |
| Conteúdo | Totais do período (casos, orientações, usuários ativos na unidade); carga **atual** por estagiário (ativo x aguardando deferimento); casos e orientações por área. |
| Gráfico | `web/src/lib/components/grafico-barras.svelte`: ECharts 6.1.0 por módulo (`echarts/core` + `BarChart` + `SVGRenderer`), barras horizontais empilhadas, paleta clara/escura validada, clique na categoria. Cada gráfico tem `<details>` com tabela equivalente. |
| Filtros | Na URL (`goto(?…, replace)`), período com espera de 600 ms, área, orientador, estagiário. Unidade ativa vem do cabeçalho `X-Unidade-Id` (modo "todas" soma as unidades visíveis). |
| Testes | `tests/api/test_dashboard_api.py` (papéis, NPJ, unidade, filtros); `tests/browser/frontend.spec.cjs` (API interceptada, sem banco). |

Ficou de fora, por decisão registrada em
`docs/superpowers/specs/2026-11-30-dashboard-design.md`: gênero e renda,
comparação entre unidades, carga de orientador e colaborador, série histórica,
exportação. É o que este plano cobre.

## 2. Os dados: o que sustenta cada indicador e filtro

Verificado em `gestaolegal/database/tables.py`, nas migrations, nos inputs
(`gestaolegal/models/*_input.py`) e nos formulários do front, e conferido no
banco local de desenvolvimento com o dump importado (§2.4). Produção e QA
não foram consultados.

### 2.1 Indicadores

| Indicador | Tabela.coluna | Como se calcula | Confiabilidade | Falta |
|---|---|---|---|---|
| Casos (quantidade, série) | `casos.id`, `casos.data_criacao` (DateTime, NOT NULL, UTC desde `7c3e9a1f5b24`), `casos.status` (exclusão lógica), `casos.unidade_id`, `tenant_id` | `count` com `status` verdadeiro, no período por `data_criacao`; série por mês/ano em horário de Brasília | Alta. Data obrigatória. | Nada. |
| Casos por situação | `casos.situacao_deferimento` (String(50), NOT NULL) | `group by` | Média: a API aceita qualquer texto (`docs/known_issues.md`); `deferido` legado ainda entra pela API e já é tratado como "ativo" (`SITUACOES_EM_ANDAMENTO`). | Fechar o conjunto no input (`Literal`) seria o ideal, mas é item conhecido e fora desta issue; o dashboard normaliza `deferido → ativo` e agrupa o desconhecido como "Outra". |
| Data de deferimento/indeferimento | `historicos.data` com `acao in ('deferimento','indeferimento')` | Primeira ocorrência por caso | Só para casos tratados na 3.0: `acao` foi criada por `a1b2c3d4e5f6`. No banco local, 1443 de 1449 linhas de histórico têm `acao` nula e nenhuma é `deferimento`. Arquivamento e solução gravam só `edicao` genérica. | Não há data de encerramento (arquivado/solucionado). Sem dado no histórico importado, "tempo até deferimento" sai do escopo desta issue. |
| Orientações jurídicas | `orientacao_juridica.id`, `.data_criacao` (DateTime, nullable), `.status` (Integer), `.unidade_id` | Igual a casos | Alta. A coluna aceita nulo, mas nenhuma das 2284 orientações do banco local está sem data. | Nada. Linha sem data fica fora do recorte por período, sem contador próprio. |
| Orientações por quem registrou | `orientacao_juridica.id_usuario` (nullable, FK desde `f7a8b9c0d1e2`) | `group by id_usuario` | 329 de 2284 (14%) sem autor no banco local. | Categoria "Autor desconhecido". |
| Usuários (equipe) | `usuarios.urole`, `.status`, `.data_entrada` (NOT NULL), `.data_saida` (nullable), `usuarios_unidades` (vínculo com unidade) | Hoje: ativos e vinculados à unidade, por papel. Histórico: ativos numa data = `data_entrada <= d and (data_saida is null or data_saida > d)` | `status` é confiável; `data_saida` só é preenchida desde a data de desligamento (#462), então a série histórica de equipe é aproximada. | Nada para "hoje". Série histórica: aceitar a aproximação ou não mostrar. |
| Pessoas atendidas | `atendidos` **não tem data de cadastro**. Vínculos: `casos_atendidos` (N:N), `atendido_xOrientacaoJuridica` (N:N), `fila_atendimentos.data_criacao` | "Pessoas atendidas no período" = `count(distinct id_atendido)` entre casos e orientações criados no período (união) | Alta, desde que o recorte seja pela data do caso/orientação. | Não dá para contar "novos cadastros" por período. Não proponho coluna nova: a pergunta útil é "quantas pessoas atendemos", e essa é respondível. |
| Casos atribuídos a cada usuário | `casos.id_orientador`, `.id_estagiario`, `.id_colaborador` (todos nullable), `.id_usuario_responsavel` (NOT NULL) | Carga atual: `count` de casos em andamento por coluna. Por período: casos criados no período por coluna. | Alta. Um caso tem no máximo um de cada papel; o usuário pode estar inativo ou sem vínculo (o dashboard atual já marca com `*`). No banco local, de 945 casos, 295 estão sem orientador, 245 sem estagiário e 921 (97%) sem colaborador. | Hoje só existe a carga do estagiário. Falta generalizar para orientador e colaborador (§4); a carga de colaborador sairá quase vazia, com a barra "sem colaborador" à parte. |

### 2.2 Filtros

| Filtro | Tabela.coluna | Confiabilidade | Falta |
|---|---|---|---|
| Período | `casos.data_criacao`, `orientacao_juridica.data_criacao` | Ver acima. | — |
| Área | `casos.area_direito`, `orientacao_juridica.area_direito` (String(50), NOT NULL) | Vocabulário só no front (`web/src/lib/constants/area_direito.ts`: ambiental, administrativo, cível, empresarial, penal, trabalhista); a API aceita `str`. No banco local, 9 casos têm `todas` (o valor "sem filtro" do seletor gravado como área). | Qualquer valor fora das seis áreas vai para **"Outra"** (§2.4). |
| Subárea | `casos.sub_area`, `orientacao_juridica.sub_area` (nullable) | Só existe para administrativo (administrativo, previdenciário, tributário) e cível (consumidor, contratos, resp. civil, reais, família, sucessões). No banco local há 8 casos com par incoerente (ex.: cível + administrativo). | Mostrar só quando a área escolhida tiver subárea; nula = **"Não informada"**; par incoerente aparece com a subárea gravada, sem correção. |
| Unidade | `*.unidade_id` (NOT NULL) + `RequestContext.get_unidades_visiveis()` | Alta. | Comparação entre unidades = dimensão `unidade` no modo "todas". |
| Pessoa (usuário) | `casos.id_orientador/id_estagiario/id_colaborador`, `orientacao_juridica.id_usuario` | Alta. | Orientação não tem orientador/estagiário, só autor. |
| Sexo ("gênero") | `assistidos.sexo` (String(1), NOT NULL) | **Só existe na ficha socioeconômica**: atendido sem triagem não tem sexo. O formulário oferece `M`, `F`, `O` (`assistido-schema.ts`); a API aceita qualquer `str`. É sexo, não identidade de gênero. No banco local só há `M`, `F` e `O`. | Rótulo "Sexo (ficha socioeconômica)"; pessoa sem ficha = **"Sem ficha"**; valor fora de M/F/O = **"Outra"**. |
| Renda | `assistidos.renda_familiar` (Numeric(10,2), NOT NULL), `.salario`, `.qtd_pessoas_moradia` (Integer, NOT NULL, ≥ 1 no front), `.participacao_renda` | Sem nulos no banco local, mas 167 fichas têm `qtd_pessoas_moradia = 0` (legado; o front exige ≥ 1) e 117 têm renda zero. Pessoa jurídica (`atendidos.cnpj` ou linha em `assistidos_pessoa_juridica`) não tem renda familiar com sentido. | Faixas per capita em SM (§2.4), com **"Não informado"** e **"Sem renda declarada"**. Excluir PJ do recorte de renda. |
| Raça/cor (não pedido, "etc.") | `assistidos.raca` (String(20)) | `indigena`, `preta`, `parda`, `amarela`, `branca`, `nao_declarado` no front; no banco local só esses seis. | Mesmo tratamento de sexo; `nao_declarado` é categoria própria ("Não declarada"), distinta de "Sem ficha". |
| Outros da ficha | `grau_instrucao`, `beneficio`, `tipo_moradia` | Enumerados no front. | Fora da primeira versão. |

### 2.3 Armadilhas de modelagem que afetam a contagem

1. **Ficha duplicada**: `assistidos.id_atendido` não é único; há fichas
   legadas repetidas para a mesma pessoa (teste
   `test_seletor_nao_duplica_pessoa_com_fichas_legadas_repetidas`). Toda
   junção com `assistidos` precisa escolher uma ficha por atendido (a de
   maior `id`), senão a pessoa conta duas vezes. No banco local: 942 fichas
   para 920 pessoas, 12 pessoas com mais de uma; sexo e renda são iguais
   entre as duplicatas, então a escolha não muda o número.
2. **N:N com pessoas**: um caso pode ter vários atendidos. "Casos por sexo"
   soma mais que o total de casos (decisão 4). No banco local, 25 de 945
   casos têm mais de um atendido (21 com dois, 4 com três).
3. **Ficha só para quem tem caso**: no banco local, as 868 pessoas com caso
   têm ficha; das 1815 pessoas com orientação, só 213 têm. O perfil
   socioeconômico, portanto, descreve quem tem caso. A aba de perfil abre
   com `metrica=casos`; com `metrica=orientacoes` a barra "Sem ficha" domina
   (cerca de 88%), e a tela diz isso em texto.
4. **`assistidos` não tem `unidade_id`**: a unidade vem do caso/orientação,
   não da ficha. Correto para o recorte, mas a consulta tem de partir do
   caso/orientação, nunca da ficha.
5. **Fuso**: `data_criacao` está em UTC. Agrupar por mês no SQL exige função
   de data que difere entre MySQL (produção) e SQLite (testes). Proposta: o
   SQL filtra o período (limites já convertidos por `_parse_range`) e devolve
   só `data_criacao`; o agrupamento por mês/ano é feito em Python com
   `utc_para_brasilia`. Volume da DAJ é de milhares de linhas por ano; se
   crescer, trocar por agregação no banco (comentário `shortcut:` no código).

### 2.4 Valores encontrados no banco local (07/12/2026)

Fonte: banco local de desenvolvimento `gestaolegal_fusao_local_20260907`
(volume `gestaolegal_mysql_data` do checkout principal), lido num MySQL
temporário sem rede e parado em seguida. Migration `5a1c7e9d2b40`, um NPJ
(`daj-ufmg`), 945 casos (Belo Horizonte 611, Nova Lima 334) e 2284
orientações, de 05/2023 a 11/2026. Só categorias e contagens; nenhum dado
pessoal. Produção pode ter valores a mais: por isso toda dimensão tem a
categoria de escape.

| Coluna | Valores (casos / orientações) | Fora do vocabulário |
|---|---|---|
| `area_direito` | cível 589 / 1569, administrativo 203 / 309, penal 55 / 138, empresarial 52 / 41, trabalhista 34 / 162, ambiental 3 / 65 | `todas`: 9 casos |
| `sub_area` | família, consumidor, previdenciário, administrativo, reais, contratos, sucessões, resp. civil, tributário; nula em 155 casos e 406 orientações | Nenhum valor desconhecido; 8 casos com par área/subárea incoerente |
| `situacao_deferimento` | ativo 466, indeferido 271, arquivado 129, solucionado 54, aguardando 25 | Nenhum (`deferido` já convertido) |
| `assistidos.sexo` | F 529, M 409, O 4 | Nenhum |
| `assistidos.raca` | parda 379, branca 242, preta 192, não declarado 80, indígena 45, amarela 4 | Nenhum |
| Renda per capita (`renda_familiar / qtd_pessoas_moradia`, SM de R$ 1.621) | até ½ SM 335, ½ a 1 226, 1 a 2 118, 2 a 3 25, acima de 3 26 | `qtd_pessoas_moradia = 0`: 167; renda zero com moradores ≥ 1: 45; 2 fichas acima de R$ 50 mil (provável erro de digitação, mantidas) |
| Pessoa jurídica | 15 atendidos com CNPJ, 10 fichas de PJ | Excluídos do recorte de renda |

Categorias fixadas (constantes no service, testadas):

- **"Outra"**: área, situação, sexo ou raça com valor fora do vocabulário
  (hoje, só os 9 casos com área `todas`).
- **"Não informada"**: subárea nula.
- **"Não informado"** (renda): `qtd_pessoas_moradia` ≤ 0, que impede a
  renda per capita. Tem prioridade sobre as demais faixas.
- **"Sem renda declarada"**: renda familiar zero com moradores ≥ 1. Fica
  separada de "não informado" porque zero pode ser renda real.
- **"Sem ficha"**: pessoa sem linha em `assistidos` (sexo, raça e renda).
- **"Autor desconhecido"**: orientação com `id_usuario` nulo.
- O valor do SM fica numa constante com o ano (`SALARIO_MINIMO = (2026,
  1621)`); conferir o valor oficial ao implementar e atualizar a cada ano.

## 3. Privacidade e regras por papel

- Dados socioeconômicos (sexo, raça, renda) **só agregados**. Nenhum endpoint
  devolve id, nome ou lista de atendidos; nenhum gráfico demográfico tem
  clique que leve a uma lista de pessoas.
- **Supressão de células pequenas**: em dimensões demográficas, contagens de 1
  a 4 voltam como `null` com `suprimido: true` e a tela mostra "< 5". Sem
  isso, "área penal + estagiário X + renda > 3 SM" identifica uma pessoa. O
  total continua exato. Limiar fixo no service (decisão 5).
- Filtros demográficos combinados com filtro de pessoa (usuário) também caem
  na supressão.

| Papel | Volume, área, situação, série | Carga por usuário | Perfil dos atendidos (sexo, raça, renda) | Equipe |
|---|---|---|---|---|
| `admin` | sim | sim | sim | sim |
| `prof` | sim | sim | sim | sim |
| `orient` | sim | sim | sim | sim |
| `colab_proj`, `estag_direito`, `colab_ext` | não | não | não | não |

Mantém `DASHBOARD_ROLES` como está; o perfil dos atendidos ganha uma
constante própria para poder ser restringido sem mexer no resto. Mudança em
regra por `urole` passa por revisão humana (CLAUDE.md).

## 4. Endpoints de agregação (contrato)

Mesmo blueprint (`/api/relatorio`), mesmo padrão controller → service →
repository, todas as consultas com `self.escopo(...)` (NPJ) e
`filtro_unidade(..., RequestContext.get_unidades_visiveis())`.

### 4.1 Parâmetros comuns

Um único parser no service (estende `_params`/`_parse_areas`/`_parse_id`):

| Parâmetro | Formato | Observação |
|---|---|---|
| `data_inicio`, `data_final` | `AAAA-MM-DD` | Obrigatórios, como hoje. |
| `areas`, `sub_areas` | lista separada por vírgula | — |
| `orientador`, `estagiario`, `colaborador` | id | Só para métricas de caso. |
| `sexo`, `raca`, `faixa_renda` | lista separada por vírgula | Só para papéis do perfil (403 caso contrário). |

Parâmetro inválido ou combinação sem sentido (filtro de estagiário em
orientação) → 400 com `ValidationException`, como hoje.

### 4.2 Rotas

**`GET /api/relatorio/indicadores/serie`** — `metrica` ∈ `casos`,
`orientacoes`, `atendidos`; `granularidade` ∈ `mes`, `ano`.

```json
{ "itens": [{ "periodo": "2026-01", "quantidade": 42 }], "total": 410 }
```

Períodos sem registro vêm com zero (eixo contínuo).

**`GET /api/relatorio/indicadores/distribuicao`** — `metrica` como acima, mais
`usuarios`; `dimensao` ∈ `area`, `sub_area`, `situacao`, `unidade`, `sexo`,
`raca`, `faixa_renda`, `urole`, `autor` (só orientações).

```json
{ "itens": [{ "chave": "F", "quantidade": 120, "suprimido": false },
            { "chave": "O", "quantidade": null, "suprimido": true }],
  "total": 230 }
```

Combinações válidas ficam num dicionário fixo `{metrica: {dimensao: expressão
+ junções}}` no repository; fora dele, 400. É esse dicionário que o painel da
PJUFMG estende com `metrica=processos` e `dimensao=especie|polo|etiqueta|ano_distribuicao`,
em vez de criar `/indicadores-processos` (alinhamento com o outro plano, §5
de lá).

**`GET /api/relatorio/indicadores/carga`** — `papel` ∈ `estagiario`,
`orientador`, `colaborador`. Generaliza a carga atual (mesma regra:
casos em andamento, sem período; ativos x aguardando; usuários ativos com
zero; inativos com caso marcados). O `/relatorio/dashboard` atual continua
respondendo e passa a chamar a mesma função com `papel=estagiario`, sem mudar
o contrato consumido pelo front.

Tipos novos em `web/src/lib/types/dashboard.ts` (contrato do front: revisão
humana).

## 5. Front e ECharts

- **Pacote**: `echarts@6.1.0` já instalado; nada novo. Importação por módulo
  (`echarts/core` + só os gráficos usados + `SVGRenderer`), como em
  `grafico-barras.svelte`. A rota já é um chunk próprio no Vite, então o
  ECharts só baixa quem abre o dashboard; não precisa de `import()` dinâmico
  a mais.
- **Componentes** (compartilhados com o painel da PJUFMG):
  - `grafico-barras.svelte` (existente): distribuições e carga.
  - `grafico-serie.svelte` (novo, ~80 linhas): colunas verticais por mês/ano
    (`BarChart`), com a última coluna marcada como parcial quando o período
    termina hoje. Colunas, e não linha: poucos pontos e contagens discretas.
  - Sem pizza nem rosca: comparação de fatias pequenas é ruim e a supressão
    "< 5" não cabe nelas.
- **Tela**: a mesma rota `/dashboard`, com seções (abas na URL,
  `?aba=atendimento|carga|perfil|equipe`), filtros comuns no topo. A aba
  "Perfil dos atendidos" só aparece para os papéis do §3.

      Dashboard                                Unidade: Belo Horizonte
      [Período] [Área] [Subárea] [Orientador] [Estagiário] [Sexo] [Renda]
      [Atendimento] [Carga] [Perfil dos atendidos] [Equipe]

      Casos | Orientações | Pessoas atendidas | Equipe ativa
      Casos e orientações por mês (colunas)
      Casos por área | Casos por situação
      Carga: [Estagiário ▾ Orientador ▾ Colaborador]   (barras empilhadas)
      Perfil: sexo | raça | renda per capita (barras, "< 5" nas suprimidas)

- **Tema**: o componente escolhe a paleta lendo `.dark` em
  `document.documentElement`, mas hoje a aplicação não tem alternância de
  tema (nenhum `ModeWatcher` montado, nada liga `.dark`). Funciona no claro.
  Quando o escuro existir, trocar a leitura por `mode.current` do
  `mode-watcher` (já é dependência) para o `$effect` redesenhar ao trocar.
- **Acessibilidade**: manter o que já existe (`role="img"`, `aria-label`,
  tabela equivalente em `<details>`, foco nos filtros, `aria-busy`). Acrescentar
  uma frase-resumo visível por gráfico ("410 casos; maior área: cível, 180")
  e "< 5" textual na tabela. Paleta: reaproveitar os pares já validados;
  categorias além de duas usam a mesma cor (barras simples), sem depender de
  cor para distinguir.
- **Estados**: carregando (`aria-busy` + "Atualizando..."), vazio ("Nenhum
  registro no período"), erro (página de erro do SvelteKit, como hoje).

## 6. Desempenho

Índices que já existem e servem: `ix_<tabela>_unidade_id` (`b7c1d2e3f4a5`),
`(tenant_id, id)` único, e os das FKs compostas `(tenant_id, coluna)` de
`c2d3e4f5a6b7` (orientador, estagiário, colaborador, `casos_atendidos`,
`atendido_xOrientacaoJuridica`, `assistidos.id_atendido`).

Falta índice por data. Candidatos:

- `casos (tenant_id, unidade_id, data_criacao)`
- `orientacao_juridica (tenant_id, unidade_id, data_criacao)`

Proposta: medir antes com `EXPLAIN` no banco local de desenvolvimento,
semeado com volume parecido com o da DAJ, e só criar a migration se a
consulta do período fizer varredura completa com custo perceptível. Migration
é revisão humana; conferir `alembic -c migrations/alembic.ini heads` (o plano
da PJUFMG também propõe migrations).

Sem cache na primeira versão: cada aba faz 2 a 4 consultas agregadas.

## 7. Testes

**API** (`tests/api/test_dashboard_api.py`, SQLite em memória, `make test`):

- papéis: 200 para `admin/prof/orient`; 403 para os demais; 403 para filtro
  ou dimensão demográfica fora dos papéis do perfil;
- NPJ e unidade isolados em cada rota (e registrar as rotas novas em
  `tests/api/test_tenant_vazamento.py`);
- série: meses vazios com zero, virada de mês em Brasília (caso criado 01/02
  às 01:00 UTC conta em janeiro);
- distribuição: cada dimensão permitida, combinação inválida → 400, área
  `todas` em "Outra", subárea nula em "Não informada", `deferido` contado
  como ativo, orientação sem autor em "Autor desconhecido";
- ficha duplicada conta a pessoa uma vez; PJ fora da renda; pessoa sem ficha
  em "Sem ficha"; moradores 0 em "Não informado" (mesmo com renda zero);
  renda zero com moradores ≥ 1 em "Sem renda declarada"; limites das faixas
  (exatamente ½ SM cai em "até ½");
- supressão: célula com 1 a 4 volta `null`/`suprimido`, total exato;
- carga por orientador e colaborador com as mesmas regras do estagiário; o
  `/relatorio/dashboard` atual continua igual (os testes existentes não mudam).

**Front**: `npm run check && npm run lint`. Playwright em
`tests/browser/frontend.spec.cjs`, com a API interceptada como os testes de
dashboard já fazem: troca de aba e filtro atualizam URL e requisição; gráfico
e tabela equivalente mostram os mesmos números; "< 5" aparece na suprimida;
aba de perfil some para papel sem acesso; estado vazio.

## 8. Fases e estimativa

Estimativa em dias de trabalho de uma pessoa (com agente), incluindo testes.

| Fase | Entrega | Migration | Estimativa |
|---|---|---|---|
| 0 (feita, #453) | Carga por estagiário, totais, casos e orientações por área | não | — |
| 1 | Parser comum, `/indicadores/serie` e `/indicadores/distribuicao` (área, subárea, situação, unidade, urole), `grafico-serie`, abas Atendimento e Equipe, pessoas atendidas | não | 3 a 4 |
| 2 | `/indicadores/carga?papel=`, orientações por autor | não | 1 a 2 |
| 3 | Perfil dos atendidos (sexo, raça, renda) com supressão e papéis próprios | não | 2 a 3 |
| 4 (opcional) | Índices por data, só se o `EXPLAIN` mostrar necessidade | sim (índices) | 0,5 a 1 |

Total: 6,5 a 10 dias. Com o volume do banco local (menos de mil casos e
cerca de 700 orientações por ano), a fase 4 provavelmente não será
necessária. A fase 1 já entrega a infraestrutura que o painel da
PJUFMG usa; pode andar em paralelo com a Fase 1 de lá depois que o contrato
do §4 for aprovado.

## 9. Decisões do dono (07/12/2026)

Todas as recomendações foram aceitas.

1. **"Quantidade de usuários"**: os dois indicadores, separados: "Equipe
   ativa por papel" e "Pessoas atendidas no período".
2. **Gênero**: usar `assistidos.sexo` como está, rotulado "Sexo (ficha
   socioeconômica)", com "Sem ficha" como categoria. Campo de
   gênero/identidade é outra issue.
3. **Renda**: renda familiar per capita em salários mínimos (até ½, ½ a 1,
   1 a 2, 2 a 3, acima de 3), pelo SM vigente, numa constante no código. A
   ficha não tem data, então não há SM por ano.
4. **Caso com vários assistidos**: o perfil conta pessoas. Filtro
   demográfico em casos significa "casos com ao menos um assistido com esse
   perfil", com aviso de que as barras podem somar mais que o total.
5. **Perfil socioeconômico**: visível para `admin`, `prof` e `orient`, com
   supressão de contagens de 1 a 4.
6. **Comparar unidades**: sim, como dimensão `unidade` no modo "Todas as
   unidades", só para quem já vê as duas.
7. **Estagiários e colaboradores**: sem painel próprio nesta issue.
8. **Contrato comum com a PJUFMG**: `/indicadores/serie|distribuicao` com
   `metrica=processos`, no lugar do `/indicadores-processos` do outro plano.
9. **Valores legados**: consultados no banco local (§2.4); categorias
   "Outra", "Não informada", "Não informado", "Sem renda declarada", "Sem
   ficha" e "Autor desconhecido" fixadas.
10. **Issue**: renomeada para "Dashboard de inteligência (ECharts)"; fecha ao
    fim da fase 3.
