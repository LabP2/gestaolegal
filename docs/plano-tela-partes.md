# Tela "Partes" no menu de Processos

Estado: **implementado**; as sete recomendações de §10 foram aceitas pelo dono
(2026-12-07) sem mudança. Base: `origin/master` em `99055eef`
(#467 e #470). Continua `docs/plano-partes-processo.md` (§3, §7): nada aqui
muda as regras de serviço de lá; só expõe o catálogo numa lista e numa página.

> **Revisão humana** (CLAUDE.md): permissão por `urole` (§2), filtro por
> unidade (§5), contrato da API (§6) e dados pessoais (CPF/CNPJ de atendidos).

## 1. O que já existe e o que falta

- API: `GET /api/partes?q=|documento=` (candidatas para sugestão, limite 20,
  mistura atendidos sem parte), `GET/PUT /api/partes/<id>` (`pode_editar`,
  `ficha_visivel`, documentos nulos para quem não edita), nomes, `ligar`,
  `desvincular` (admin), `auditoria` (admin). Tudo em `ParteService`.
- Front: `parte-dialog.svelte` (edição, variações, histórico e desvincular
  para admin), `parte-auditoria.svelte`, tipos em `web/src/lib/types/parte.ts`.
- Falta: rota de **lista paginada** do catálogo, rota de **processos de uma
  parte**, item de menu e duas páginas.

## 2. Menu e papéis

- `app-sidebar.svelte`, grupo **Processos**, terceiro item, depois de
  "Novo processo sem caso": **"Partes"** → `/processos/partes`.
- Papéis: os mesmos que leem processos (`PAPEIS_LEITURA` do
  `parte_controller` = `PAPEIS_SEM_CASO + PAPEIS_PARTICIPANTE`). Para
  `estag_direito` e `colab_ext` a lista é restrita (§5); ver pergunta P1.
- Tenant: a parte é do NPJ inteiro; todas as consultas filtram `tenant_id`
  como hoje (`PartesRepository.no_tenant`).
- "Todas as unidades": a lista e o detalhe funcionam (só leitura, como a lista
  de processos). Editar, ligar, desvincular e variações já recusam nesse modo
  (`_exigir_edicao` chama `get_unidade_ativa()`); a tela esconde os botões
  quando o seletor está em "Todas" (o botão "Editar parte" da ficha some, não
  fica desativado).

## 3. Lista (`/processos/partes`)

Mesmo padrão de `/processos` e `/casos`: `+page.ts` repassa
`url.searchParams` para a API; `+page.svelte` usa `usePaginatedFilters`,
tabela com paginação do componente já usado lá. Nada de componente novo de
tabela.

**Colunas**

| Coluna | Origem | Nota |
|---|---|---|
| Nome | projeção (`COALESCE(atendidos.nome, partes.nome)`) | link para `/processos/partes/<id>` |
| Tipo | `partes.tipo` | `TIPO_PARTE_LABEL` |
| Documento | projeção | mascarado sempre na lista (`***.456.789-**`, `**.345.678/0001-**`); inteiro só no detalhe e só para quem `pode_editar` (P2) |
| Atendido | `id_atendido` | selo "Atendido" (+ "sem triagem"); "Avulsa" quando nulo |
| Processos | `COUNT(processo_partes)` | só processos que o usuário vê (§5) |
| Lados | `GROUP_CONCAT(DISTINCT lado)` | selos com `LADO_PARTE_LABEL`; alerta visual quando a mesma parte é `representado` e `adversario` (embrião do alerta de conflito) |

**Busca** (`q`, um campo só): nome projetado, variações em `parte_nomes`
(`EXISTS` pelo `nome_normalizado`) e, se o termo tiver 11 ou 14 dígitos,
documento exato (parte avulsa por `partes.cpf/cnpj`, ligada pelos dígitos do
atendido). Reaproveita a lógica de `PartesRepository.buscar`/
`processos_com_nome`, mas **sem** o ramo de atendidos sem parte: a tela lista
o catálogo, não candidatas.

**Filtros**: `tipo`; `lado` (aparece ao menos uma vez nesse lado);
`vinculo=atendido|avulsa`; `sem_processo=1` (órfãs: hoje só surgem por
variação de nome cadastrada na ficha do atendido, §3.1 do plano de origem).
Filtro por unidade **não** é coluna da parte: a unidade vem do seletor global,
que restringe a contagem e (P3) quais partes aparecem.

**Ordenação**: `nome` (padrão) e `processos` (desc); `ordem=nome|processos`.
**Paginação**: `page`, `per_page` (20, máx. 100), `PaginatedResult` como em
`GET /api/processos`.

## 4. Detalhe (`/processos/partes/<id>`)

Página própria, não só diálogo: precisa de URL para ser linkada do processo e
do DJEN, e a lista de processos não cabe no diálogo. O `parte-dialog.svelte`
continua sendo o editor: a página abre o mesmo diálogo no botão "Editar" e o
`onSalvo` recarrega a página (`invalidateAll`). Nada de segundo formulário.

Blocos:

1. **Dados**: nome, tipo, documento (regra de `GET /api/partes/<id>`), obs,
   atendido (link para a ficha só com `ficha_visivel`, como na tela do
   processo).
2. **Processos em que aparece**: número CNJ, polo, lado, unidade, status, link
   `/processos/<id>`. Só os processos visíveis ao usuário (§5), mais a linha
   "e N processo(s) em outras unidades" (P3).
3. **Variações de nome**: lista de `nomes` (já vem no detalhe); adicionar e
   remover continuam no diálogo.
4. **Histórico**: `parte-auditoria.svelte`, só para `admin` (a API já recusa
   os demais).

## 5. Privacidade: parte do tenant, processo da unidade

Hoje `GET /api/partes/<id>` devolve nome e tipo de qualquer parte do tenant a
qualquer papel de leitura, sem olhar processos. A lista amplia isso (vira
catálogo navegável), então:

- **Processos**: o usuário só vê os processos que `GET /api/processos` lhe
  mostraria: unidades visíveis (`get_unidades_visiveis()`) e, para
  participante, só casos de que participa (`_casos_do_participante`). De
  processos fora disso, só a **contagem** (proposta; P3). Nada de número CNJ,
  polo ou lado de processo de outra unidade.
- **Lista**: proposta (P3) é listar as partes que têm ao menos um processo
  visível ao usuário, mais as órfãs para `PAPEIS_SEM_CASO`. Assim um
  estagiário de Nova Lima não navega pelas partes de Belo Horizonte.
- **Acesso direto** (decisão do dono depois do teste no navegador, F1 do
  PR #472, substitui a recomendação P7): `estag_direito` e `colab_ext` só abrem
  parte que está em processo de caso de que participam. Fora disso,
  `GET /api/partes/<id>`, `/processos` e `/nomes` respondem **403** (a parte de
  outro NPJ continua 404) e a ficha mostra "Acesso negado". Os demais papéis
  continuam abrindo qualquer parte do tenant.
- **Documento**: mascarado na lista para todos; inteiro só no detalhe e só
  com `pode_editar` (regra atual). CPF/CNPJ completos na auditoria: só admin
  (decisão 14, já vale).
- **Ficha do atendido**: continua restrita à unidade do atendido
  (`ficha_visivel`).

## 6. API

Nova, em `parte_controller` / `ParteService` / `PartesRepository`:

| Rota | Contrato |
|---|---|
| `GET /api/partes/lista?q=&tipo=&lado=&vinculo=&sem_processo=&ordem=&page=&per_page=` | `PaginatedResult` de `{id, nome, tipo, id_atendido, sem_triagem, documento_mascarado, total_processos, total_processos_outras, lados[]}` |
| `GET /api/partes/<id>/processos` | `[{id_processo, numero, unidade, status, polo, lado}]` visíveis + `{outras: N}` |

- `GET /api/partes` **não** muda de semântica (continua a busca de
  candidatas do editor). A lista ganha rota própria para não quebrar o
  contrato usado por `partes-editor` e `busca-parte` (alternativa: `GET
  /api/partes?page=` mudar a forma da resposta conforme o parâmetro; rejeitada
  por ser ambígua).
- Uma consulta com subconsulta agregada em `processo_partes` (contagem, lados)
  filtrada pelos processos visíveis, juntada à projeção existente
  (`_projecao`); sem N+1.
- Tipos novos em `web/src/lib/types/parte.ts` (`ParteListaItem`,
  `PaginaPartes`, `ProcessoDaParte`), chamadas via `api.get` como nas outras
  páginas.

**Índices**: nenhum agora. `processo_partes` já tem índice pelas FKs
compostas (`tenant_id, id_parte`) e `(tenant_id, id_processo, …)`;
`parte_nomes` tem `(tenant_id, nome_normalizado)`. A busca "contém" não usa
índice, como já aceito no §3.5 do plano de origem; o catálogo é pequeno
(milhares). A busca por documento de parte avulsa já usa as UNIQUEs `(tenant_id, cpf)` e
`(tenant_id, cnpj)`; a de parte ligada compara dígitos do atendido (sem índice,
como `atendidos_por_documento` hoje). FULLTEXT no nome só se medir lento. Sem
migration nesta entrega.

## 7. Ações

- **Editar**: pelo `parte-dialog` (regras do #467: ligada grava no atendido,
  inclusive de outra unidade, auditado; participante só nas partes dos seus
  casos). Botão só com `pode_editar` e unidade ativa.
- **Cadastrar parte avulsa pela tela**: **não** (decisão do #470: só junto
  com o processo). A tela não tem botão "Nova parte".
- **Ligar a atendido**: no diálogo, para `PAPEIS_SEM_CASO`, em parte avulsa que
  o usuário pode editar. Busca por `GET /api/partes?q=` mostrando só atendidos
  ainda sem parte; confirmação antes de `POST /ligar` (que já audita).
- **Desvincular**: só admin, já no diálogo; nada novo.
- **Mesclar duplicadas**: fase posterior (P4). Exige mover vínculos de
  `processo_partes` (com a UNIQUE `id_processo, id_parte`), juntar variações,
  trocar `id_parte` na `auditoria_cadastro` (ou manter a origem) e auditar; é a mesma ferramenta da
  fase 4 do plano de origem (revisão manual). Nesta tela, no máximo o filtro
  que ajuda a achar duplicatas (mesmo nome normalizado).

## 8. Fases

1. API de lista e de processos da parte + testes pytest.
2. Front: item de menu, lista, página de detalhe usando `parte-dialog`;
   `npm run check && npm run lint`; Playwright.
3. (depois, se aprovado) ligar pelo diálogo; mesclar duplicadas junto com a
   fase 4 do plano de origem.

## 9. Testes

**pytest** (`tests/api/test_partes_lista.py`, fixtures de
`test_partes_processo.py`, sempre com `unidade_id` explícito):

- paginação, ordenação por nome e por nº de processos;
- busca por nome, por variação, por CPF/CNPJ de avulsa e de ligada;
- filtros `tipo`, `lado`, `vinculo`, `sem_processo`;
- documento sempre mascarado na lista;
- isolamento: parte de outro tenant nunca aparece; processo de outra unidade
  só conta em `total_processos_outras` e não aparece em `/processos`;
  participante vê só processos dos seus casos; modo "todas" soma as unidades
  do usuário;
- papéis fora de `PAPEIS_LEITURA` → 403.

**Playwright** (`tests/browser/`, mesmo estilo de `frontend.spec.cjs`):
menu mostra "Partes"; lista filtra e pagina; clicar abre o detalhe; link para
o processo funciona; editar pelo diálogo atualiza a página; admin vê
histórico e desvincular, estagiário não; em "Todas as unidades" não há botão
de editar.

## 10. Perguntas para o dono

| # | Pergunta | Recomendação |
|---|---|---|
| P1 | Estagiário e colaborador externo veem a tela? | Sim, restrita às partes dos processos dos seus casos (mesma régua da lista de processos). |
| P2 | Documento na lista: mascarado para todos, ou inteiro para quem pode editar? | Mascarado para todos na lista; inteiro só no detalhe com `pode_editar`. Menos CPF exposto em tela compartilhada. |
| P3 | Usuário de uma unidade vê partes que só aparecem em processos de outra unidade? E o que vê desses processos? | Lista mostra só partes com processo visível (mais órfãs para `PAPEIS_SEM_CASO`); do resto, só a contagem "N em outras unidades", sem número nem lado. |
| P4 | Mesclar duplicadas entra agora? | Não; fase posterior, junto com a revisão manual (fase 4 do plano de origem). |
| P5 | O diálogo passa a oferecer "Ligar a atendido"? | Sim, numa fase 2 da tela, para `PAPEIS_SEM_CASO`; a API já existe e audita. |
| P6 | Destacar parte que aparece como representada e como adversária? | Sim, só como selo visual na lista; o alerta de conflito completo segue "depois" (decisão 12). |
| P7 | `GET /api/partes/<id>` direto continua aberto a qualquer papel de leitura para qualquer parte do tenant? | ~~Manter nesta entrega~~. **Decidido depois do teste no navegador: fechar** para `estag_direito` e `colab_ext` fora dos seus casos (403), incluindo `/processos` e `/nomes`; ver §5. |
