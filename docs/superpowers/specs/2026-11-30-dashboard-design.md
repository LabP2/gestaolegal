# Dashboard de carga por estagiário (issue #309)

## Para quê

Professores e orientadores acompanham a carga de casos por estagiário, na
unidade ativa. As demais quantidades da issue entram como contexto. Os gráficos
usam Apache ECharts, e não Superset.

## Decidido na conversa

- Gráficos básicos da #309, com ECharts.
- Público: professores e orientadores; objetivo: carga por estagiário.
- O orientador vê toda a unidade ativa, com filtro por orientador.
- Página própria (a resposta foi "A", entendida como o caminho 1).

## Propostas (corrigir se preciso)

- Acesso: `prof`, `orient` e `admin`, na API e no menu.
- Carga: casos com `status` verdadeiro e situação `ativo` ou
  `aguardando_deferimento`, contados por `id_estagiario`, separados por situação.
  É a carga atual, sem período. `deferido` conta como `ativo`: a
  migration `9b4a1c7e30df` converteu o legado, mas a API ainda aceita gravar
  esse valor. (Ajuste feito ao planejar, depois da aprovação.)
- Aparecem os estagiários ativos vinculados à unidade, mesmo com zero, e quem
  tiver caso em andamento ali como estagiário, ainda que inativo ou sem vínculo.
  Caso assim precisa ser redistribuído, e omiti-lo esconderia carga.
- Casos em andamento sem estagiário têm contagem própria.
- Totais: casos cadastrados e orientações jurídicas no período, e usuários
  ativos vinculados à unidade (hoje). Casos e orientações também por área.
- Período inicial: do início do ano corrente até hoje.

| Filtro | Efeito |
|---|---|
| Período | Só casos e orientações cadastrados |
| Área | Corta carga, casos e orientações; a tela avisa que a carga é parcial |
| Orientador | Escolhe os estagiários com caso em andamento dele; a barra mantém a carga total |
| Estagiário | Mostra só aquele estagiário |

Os filtros de pessoa agem só na carga, inclusive ocultando "sem estagiário".

## Tela

    Dashboard                       Unidade: Belo Horizonte
    [Período] [Área] [Orientador] [Estagiário]

    Casos no período | Orientações no período | Usuários ativos

    Carga por estagiário (hoje)      sem estagiário: 4
    Ana    ██████████▒▒▒  13
    Bruno  █████▒          6
    Caio                   0         █ Ativo  ▒ Aguardando

    Casos por área             Orientações por área

Cada gráfico tem tabela equivalente, para leitor de tela. Estados de
carregamento, vazio e erro são explícitos. Claro e escuro seguem o tema.

## Como

- API: `GET /api/relatorio/dashboard` no controller, service e repository de
  relatório, com papéis próprios. Todas as consultas usam `escopo()` (NPJ) e
  `unidade_id`. Só agregados e nomes de usuários; nenhum dado de atendido.
- Front: rota `(dashboard)/dashboard`, item na sidebar e atalho na inicial.
  `echarts` importado por módulo, só nessa rota, sem wrapper para Svelte.
- Sem migration.
- Testes: papéis (200/403), unidade e NPJ isolados, situações contadas, zero
  casos, estagiário inativo com caso, sem estagiário, cada filtro, datas
  inválidas. No front, `npm run check` e `npm run lint`.

## Caminhos considerados

1. **Página própria (escolhido):** permissão simples, nada existente muda.
   Custa uma tela e um item de menu.
2. **Aba em `/relatorios`:** aproveita a tela, mas os papéis divergem
   (`colab_ext` entra, `prof` não) e ela exige período e botão "Gerar".
3. **Painel na inicial:** mais visível, mas exige conteúdo por papel e consulta
   a cada entrada.

## Fora

Filtros por gênero e renda (não ajudam a ver carga e expõem dado
socioeconômico), comparação entre unidades, exportação, histórico da carga,
carga de orientador e colaborador. Com isso, a #309 fica atendida em parte.

Anti-objetivo: alguém sobrecarregado parecer livre.

## Por conta de quem implementa

Paleta validada em claro e escuro, altura dos gráficos conforme o número de
estagiários, formato interno da resposta e organização das consultas.
