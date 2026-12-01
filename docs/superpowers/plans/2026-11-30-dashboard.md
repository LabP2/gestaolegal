# Dashboard de carga por estagiário Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tela `/dashboard` em que professores e orientadores veem a carga de casos por estagiário na unidade ativa (#309).

**Architecture:** Um endpoint agregado no módulo de relatórios. A carga vem de uma consulta agrupada, e o service aplica em Python os filtros de área e de pessoa. A rota SvelteKit guarda os filtros na URL e desenha com ECharts.

**Tech Stack:** Flask, SQLAlchemy Core, pytest; SvelteKit/Svelte 5, `echarts` 6.1.0, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-30-dashboard-design.md`

## Global Constraints

- Papéis: `prof`, `orient`, `admin`, na API e no front.
- Toda consulta usa `self.escopo(...)` com todas as tabelas do JOIN interno e filtra `unidade_id`.
- Nenhum dado de atendido na resposta. Sem migration. Não afrouxar asserção existente.
- Única dependência nova: `echarts` 6.1.0, importada por módulo (`echarts/core`), só em `/dashboard`.
- Textos em português. Não tocar em `.github/workflows/` nem `.env*`.
- Antes dos commits: confirmar com o usuário que eles estão autorizados.

## Review Focus

- Dois estagiários com o mesmo nome: duas linhas, sem somar (teste na Task 1).
- `estagiario=abc`: 400, em vez de ignorar o filtro (Task 1).
- Caso de hoje à noite em Brasília, já amanhã em UTC: entra no período que termina hoje (Task 1).
- Unidade sem casos nem orientações: gráficos dão lugar a texto de vazio, sem erro (Task 2).
- Trocar filtro com a tela aberta: gráfico e tabela mudam juntos (Task 2).

---

### Task 1: Endpoint agregado

**Files:**
- Modify: `gestaolegal/controllers/relatorio_controller.py`, `gestaolegal/services/relatorio_service.py`, `gestaolegal/repositories/relatorio_repository.py`
- Test: `tests/api/test_dashboard_api.py` (criar)

**Interfaces:**
- Consumes: `RelatorioService._parse_range/_parse_areas/_unidade`; `RelatorioRepository.casos_cadastrados_por_area` e `orientacoes_por_area` (existentes).
- Produces: `GET /api/relatorio/dashboard?data_inicio&data_final[&areas][&orientador][&estagiario]`, com `data`:

```
{ "totais": {"casos": int, "orientacoes": int, "usuarios_ativos": int},
  "carga": [{"id_usuario": int, "nome": str, "ativos": int, "aguardando": int,
             "total": int, "disponivel": bool}],   # total desc, nome asc, id asc
  "sem_estagiario": int | None,                    # None com filtro de pessoa
  "casos_por_area": [{"area_direito", "quantidade"}],
  "orientacoes_por_area": [{"area_direito", "quantidade"}],
  "opcoes": {"orientadores": [{"id", "nome"}], "estagiarios": [{"id", "nome"}]} }
```

`disponivel` = `usuarios.status` verdadeiro e vínculo com a unidade. `opcoes` ignora os filtros: orientadores dos casos em andamento e todos os estagiários da carga, por nome.

- [ ] **Step 1: Escrever os testes que falham**

Fixture autouse limpa `casos_atendidos`, `casos`, `atendido_xOrientacaoJuridica`, `orientacao_juridica` (como `test_relatorio_api.py`). Helpers: `_caso(app, *, estagiario=None, orientador=None, situacao="ativo", area="penal", status=True, unidade_id=1, tenant_id=1, data_criacao=...)`, por `insert(casos)` dentro de `sem_tenant(...)`; `_usuario(app, email, urole, nome, status=True)` sobre `criar_usuario`; `_dashboard(client, headers, **params)`, com período padrão `2020-01-01` a `2099-12-31`. Outros testes deixam usuários no banco da sessão, então procurar linhas por `id_usuario`, sem comparar a lista inteira.

| Teste | Asserção |
|---|---|
| `test_papeis` | admin, `prof_auth_headers`, `non_admin_auth_headers`: 200; `estag_direito`, `colab_ext`, `colab_proj`: 403 |
| `test_conta_so_casos_em_andamento` | 2 `ativo`, 1 `deferido`, 1 `aguardando_deferimento`, 1 de cada `arquivado`/`solucionado`/`indeferido` e 1 `ativo` com `status=False` → `ativos == 3`, `aguardando == 1`, `total == 4` |
| `test_estagiario_sem_caso_aparece_com_zero` | `total == 0`, `disponivel is True` |
| `test_estagiario_inativo_com_caso_aparece` | `total == 1`, `disponivel is False`; sem caso, não aparece |
| `test_estagiario_sem_vinculo_com_caso_aparece` | estagiário de BH com caso em NL: na resposta de NL, `disponivel is False` |
| `test_sem_estagiario` | 2 casos `ativo` sem estagiário → `sem_estagiario == 2` |
| `test_filtro_orientador_mantem_carga_total` | E1: 1 caso com O1 e 2 com O2; E2: 1 com O2; `orientador=O1` → só E1, `total == 3`, `sem_estagiario is None` |
| `test_filtro_orientador_independe_da_area` | E1: 1 penal com O1 e 1 cível com O2; `orientador=O1&areas=civel` → E1 com `total == 1` |
| `test_filtro_estagiario` | só a linha de E1; `sem_estagiario is None` |
| `test_filtro_area_corta_carga_e_totais` | E1 com 1 penal e 1 cível; `areas=penal` → `total == 1`, `totais.casos == 1`, `casos_por_area` só penal |
| `test_filtro_de_pessoa_nao_muda_totais` | `totais` e listas por área iguais com e sem `estagiario` |
| `test_periodo_nao_corta_carga` | caso de 2024 com período 2025 → `total == 1`, `totais.casos == 0` |
| `test_ultimo_dia_em_brasilia` | `data_criacao=brasilia_para_utc(datetime(2024, 3, 30, 22))`, `data_final=2024-03-30` → `totais.casos == 1` |
| `test_opcoes_ignoram_filtros` | com `estagiario=E1`, `opcoes` ainda traz E2 e O2 |
| `test_homonimos_nao_se_somam` | dois ids com o mesmo nome → duas linhas com `total == 1` |
| `test_unidade_isolada` | caso em NL não altera carga, `sem_estagiario` nem totais de BH |
| `test_npj_isolado` | caso e estagiário do tenant 2 (`tenant_id=TENANT_OUTRO`, unidade `UNIDADE_OUTRO`) não aparecem para a DAJ, e vice-versa |
| `test_usuarios_ativos_da_unidade` | criar um ativo em BH soma 1 em `totais.usuarios_ativos` de BH e 0 em NL; um inativo soma 0 |
| `test_parametros_invalidos` | sem datas, data malformada, final < inicial, `estagiario=abc`, `orientador=abc` → 400 |

- [ ] **Step 2: Rodar e ver falhar.** `uv run pytest tests/api/test_dashboard_api.py -q` → falha com 404.

- [ ] **Step 3: Repository**

- `casos_em_andamento(self, unidade_id: int) -> list[dict]`: `casos` com `status` verdadeiro e situação em `("ativo", "deferido", "aguardando_deferimento")`, agrupados por `id_estagiario, id_orientador, area_direito, situacao_deferimento`, com `quantidade`.
- `usuarios_do_dashboard(self, unidade_id: int, ids: set[int]) -> list[dict]`: `id, nome, urole, status, vinculado`; usuários vinculados à unidade ou com id em `ids`. `vinculado` por OUTER JOIN em `usuarios_unidades`, com `unidade_id` e `no_tenant(usuarios_unidades)` no ON; `escopo` só em `usuarios`.

- [ ] **Step 4: Service** `dashboard(self, data_inicio: str, data_final: str, areas: str | None, orientador: str | None, estagiario: str | None) -> dict`

Linhas da carga: ids de estagiário dos casos, mais `estag_direito` com `status` e `vinculado`. A área corta a contagem; `orientador` seleciona quem tem caso dele em qualquer área; `estagiario` seleciona pelo id; os dois juntos, a interseção. `_parse_id(valor: str | None, campo: str) -> int | None` levanta `ValidationException(field=campo)`.

- [ ] **Step 5: Controller** `/dashboard` com `DASHBOARD_ROLES = ("admin", "orient", "prof")`; `ALLOWED_ROLES` não muda.

- [ ] **Step 6: Rodar e ver passar.** O mesmo comando, e depois `make test`, sem falhas.

- [ ] **Step 7: Commit** `feat: endpoint do dashboard de carga por estagiário (#309)`

### Task 2: Tela, gráficos e menu

**Files:**
- Create: `web/src/lib/types/dashboard.ts`, `web/src/lib/components/grafico-barras.svelte`, `web/src/routes/(dashboard)/dashboard/+page.ts`, `web/src/routes/(dashboard)/dashboard/+page.svelte`
- Modify: `web/src/lib/types/index.ts`, `web/src/lib/components/app-sidebar.svelte` (antes de Relatórios), `web/src/routes/(dashboard)/+page.svelte` (atalho), `web/package.json`, `web/package-lock.json`
- Test: `tests/browser/frontend.spec.cjs`

**Interfaces:**
- Consumes: a resposta da Task 1.
- Produces: `type Dashboard` e `DASHBOARD_PAPEIS = ['admin', 'prof', 'orient']` em `types/dashboard.ts`; `grafico-barras.svelte` com props `{ rotulo: string; categorias: string[]; series: { nome: string; valores: number[] }[] }`.

- [ ] **Step 1: Escrever os testes de navegador que falham**, interceptando `**/api/relatorio/dashboard**` depois de `setup`:
  - `dashboard: mostra carga, sem estagiário e tabela equivalente`: "Ana" com 13 na tabela, "sem estagiário: 4", "(inativo ou sem vínculo)" na linha com `disponivel: false`, um `svg` por gráfico, `errors` vazio.
  - `dashboard: filtro de estagiário atualiza URL, requisição e tabela`: a URL e a requisição levam `estagiario=2`; a tabela mostra só a nova resposta.
  - `dashboard: filtro de área avisa que a carga é parcial`.
  - `dashboard: sem dados mostra vazio`: listas vazias → "Nenhum estagiário encontrado." e "Nenhum registro no período.", sem `svg` de gráfico.
  - `dashboard: erro da API mostra a tela de erro`: 500 → tela de erro do app.
  - `dashboard: papel sem acesso não vê menu e recebe 403`: `urole: 'estag_direito'`.

- [ ] **Step 2: Rodar e ver falhar.** `cd web && npm ci && npx playwright test -g "dashboard:"`

- [ ] **Step 3: Instalar.** `npm install -D --save-exact echarts@6.1.0`. Todas as dependências do front já são `devDependencies`, e o build é estático.

- [ ] **Step 4: `+page.ts`**: 403 fora de `DASHBOARD_PAPEIS`, como em `djen/monitoramento/+page.ts`. Lê `data_inicio`, `data_final`, `areas`, `orientador`, `estagiario` de `url.searchParams`; padrão de `${ano}-01-01` até hoje, em `America/Sao_Paulo`. Devolve `{ dashboard, filtros }`. A troca de unidade já chama `refreshAll()`.

- [ ] **Step 5: `grafico-barras.svelte`**: `BarChart`, `GridComponent`, `TooltipComponent`, `LegendComponent`, `SVGRenderer`. `init` em `onMount`, `setOption(..., { notMerge: true })` em `$effect`, `ResizeObserver` para `resize()`, `dispose()` ao desmontar. Barras horizontais empilhadas, maior em cima (`yAxis.inverse`), eixo x inteiro (`minInterval: 1`), `barMaxWidth: 24`, canto de 4px só na ponta, 2px entre segmentos na cor da superfície, total na ponta, altura `max(160, 40 × n + 60)`. Legenda só com duas séries. `role="img"` e `aria-label={rotulo}`.

  Cores: claro `#257de0`, `#f47230`; escuro `#338ced`, `#e76624`, escolhidas por `.dark` no `documentElement` ao montar. Já validadas; a laranja clara tem contraste 2,88:1, e por isso a tabela e o total na ponta são obrigatórios. Texto: claro `#191919`/`#666666`, escuro `#efefef`/`#9c9c9c`. Não há hoje seletor de tema montado no app, então não há troca ao vivo a tratar.

- [ ] **Step 6: `+page.svelte`**: conforme o esboço da spec. Filtros em uma linha, com `goto(url, { keepFocus: true, noScroll: true })`; `navigating` mostra "Atualizando...". Data inicial depois da final: `toast.error`, sem navegar. Área única em `Select` com "Todas" (parâmetro `areas`). Cada gráfico tem `<details><summary>Ver tabela</summary>` com `ui/table`. Áreas rotuladas por `AREA_DIREITO_OPTIONS`.

- [ ] **Step 7: Menu e atalho** "Dashboard" → `/dashboard`, `roles: DASHBOARD_PAPEIS`.

- [ ] **Step 8: Verificar.** `npm run check && npm run lint && npm run build`; `npx playwright test`; depois abrir a tela em largura de celular e de mesa e conferir rótulos cortados e sobreposição. Sem falhas.

- [ ] **Step 9: Commit** `feat: dashboard de carga por estagiário com ECharts (#309)`
