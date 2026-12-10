# Plano: detalhe da orientação no padrão do caso + Voltar contextual

Tamanho: **médio** (só front; ~40 arquivos, a maioria troca de uma linha;
sem API, migration ou permissão). Testes novos de navegador → commit **sem**
`[ci-local]`.

## 1. Detalhe da orientação jurídica

Extrair da tela do caso (`casos/[id]/+page.svelte`) três peças e usá-las nas
duas telas, em `web/src/lib/components/detalhe/`:

- `cabecalho-detalhe.svelte`: título (número), selos ao lado (snippet),
  atendidos logo abaixo, linha "área · subárea", linha extra (snippet; o caso
  põe a unidade) e botões à direita (snippet).
- `card-descricao.svelte`: card Descrição com o texto ou "Sem descrição
  informada." e um snippet opcional abaixo (o caso põe a justificativa de
  indeferimento).
- `card-definicoes.svelte`: card com lista rótulo/valor, valor opcionalmente
  link (o caso usa em Responsáveis; a orientação em Informações gerais).

Orientação (`plantao/orientacoes-juridicas/[id]/+page.svelte`):

- Cabeçalho `Orientação #<id>` + selo Ativo/Inativo; abaixo os atendidos; abaixo
  área · subárea.
- Grade `md:grid-cols-3`: Descrição em `md:col-span-2`, à direita Informações
  gerais só com Data de criação e Criado por.
- Seguem Partes envolvidas e Assistências judiciárias como hoje.

## 2. Voltar contextual

Helper único `web/src/lib/navegacao.ts`:

- `telaAnterior()`: URL da entrada anterior do histórico desta aba, se for do
  app. Usa a Navigation API (`navigation.entries()` só lista entradas da mesma
  origem). Entrada de outro "lado" (login/recuperação/plataforma vs. sistema)
  não conta. Sem Navigation API ou sem entrada anterior → `null`.
- `voltar(padrao)`: `history.back()` se há tela anterior; senão
  `goto(padrao)` (a listagem correspondente).
- `aposSalvar(destino)`: se a tela anterior é o próprio destino (mesmo
  caminho), `history.back()` e recarrega os dados ao chegar; senão
  `goto(destino, { replace: true })`. Assim o formulário nunca fica no
  histórico e Voltar não o reabre.
- Layout raiz registra `afterNavigate(aoNavegar)` para recarregar os dados
  depois do `history.back()` pós-salvamento.
- Login passa a usar `goto(..., { replace: true })`, para a tela de login não
  virar "tela anterior".

Componente `web/src/lib/components/botao-voltar.svelte`: `Button` com
`href={padrao}` (abrir em nova aba e clique do meio continuam indo à listagem)
e clique simples chamando `voltar(padrao)`. Rótulo padrão "Voltar"; aceita
outro texto (Cancelar) e `onclick` extra (apagar rascunho).

### Telas com Voltar/Cancelar de navegação (trocadas pelo helper)

| Tela | Botão | Padrão (sem tela anterior) |
| --- | --- | --- |
| casos/[id] | Voltar | /casos |
| casos/[id]/editar | Voltar | /casos/[id] (+aba) |
| caso-form (novo/editar) | Cancelar | destino ou /casos |
| casos/[id]/eventos/[eventoId] | Voltar | /casos/[id]?aba=eventos |
| casos/[id]/eventos/[eventoId]/editar | Voltar, Cancelar | detalhe do evento |
| processos/[id] | Voltar (lógica própria removida) | caso do processo ou /processos |
| processos/[id]/editar | Voltar, Cancelar | /processos/[id] |
| processos/novo | Voltar, Cancelar | /processos |
| arquivos/[id] | Voltar | /arquivos |
| arquivos/[id]/editar + arquivo-form | Voltar, Cancelar | /arquivos/[id] |
| arquivos/cadastrar-arquivo | Voltar | /arquivos |
| usuarios/novo-usuario, usuarios/[id]/editar + user-form | Voltar, Cancelar | /usuarios |
| usuarios/eu/alterar-senha, password-form | Cancelar | /usuarios/eu, /usuarios/[id] |
| plantao/atendidos-assistidos/[id] | Voltar | /plantao/atendidos-assistidos |
| atendidos: novo, editar, tornar-assistido + atendido-form/assistido-form | Voltar, Cancelar | /plantao/atendidos-assistidos |
| plantao/orientacoes-juridicas/[id] | Voltar | /plantao/orientacoes-juridicas |
| orientações: nova, editar + orientacao-juridica-form | Voltar, Cancelar | detalhe ou listagem |
| plantao/assistencias-judiciarias/[id], nova, editar + form | Voltar, Cancelar | /plantao/assistencias-judiciarias |
| djen: detalhe-publicacao (publicações e acervo) | Voltar | o `voltar` que a tela já calcula |

Salvamentos que passam a usar `aposSalvar`: caso-form, processo-form,
orientacao-juridica-form, atendido-form, assistido-form,
assistencia-judiciaria-form, user-form, arquivo-form, password-form, edição de
evento.

Não mudam (não são navegação ou o rótulo nomeia o destino): Cancelar de
diálogos (fecham o diálogo), "Cancelar escala", "Voltar ao caso"
(usuarios/[id]), "Voltar às escalas", "Voltar à lista" (plataforma), "Voltar
para o login".

## 3. Cadastrar novo atendido a partir da orientação (acréscimo)

Botão "Cadastrar novo atendido" ao lado de "Adicionar Atendidos" no formulário
de orientação (nova e edição). Leva a
`/plantao/atendidos-assistidos/novo-atendido?retorno=<tela da orientação>`.

- **Rascunho da orientação**: nada novo. O formulário já grava rascunho
  automático (#326, `usarRascunho`, localStorage por usuário, tenant e
  caminho) a cada alteração, inclusive os atendidos escolhidos; ao voltar para a
  mesma tela ele é restaurado. Estado na rota ou store novo seriam uma segunda
  cópia do mesmo dado.
- **Atendido recém-criado**: o cadastro, ao salvar com `retorno`, guarda
  `{id, nome}` em sessionStorage (`lib/utils/atendido-novo.ts`, chave pela
  tela de retorno) e chama `voltar(retorno)` do helper. A orientação, ao
  montar, lê e apaga essa chave e soma o atendido aos já escolhidos (depois do
  rascunho restaurado). sessionStorage porque é por aba e sobrevive a recarregar
  a página no meio do cadastro; um store em memória perderia o atendido.
- **Cancelar** no cadastro usa o mesmo `voltar` (padrão: a tela de retorno):
  volta para a orientação, que restaura o rascunho.
- `retorno` passa por `destinoInterno` (só caminho deste site).
- **Modal descartado**: `atendido-form` tem ~500 linhas (endereço, PJ,
  validações de CPF legado, rascunho próprio); dentro de um diálogo ficaria
  longo, com rolagem dupla, e exigiria mexer no form para rodar fora de página.
  Navegar reaproveita a tela de cadastro inteira sem mudança, e o rascunho já
  garante que nada se perde.
- Sem mudança de API ou de permissões (usa `POST /atendido` como a tela atual).

## 4. Texto do botão no modal de fila (acréscimo)

`senha-modal.svelte`: "Cadastrar e Incluir na Fila" → "Incluir na fila". O
modal é usado na fila de atendimento (atendido escolhido na busca) e no
detalhe do atendido; nos dois o atendido já existe e não há cadastro, então o
texto muda em ambos (não há uso em fluxo de novo atendido).

## Testes

- Unitário do helper (Node, esbuild como no teste do cliente HTTP): sem
  Navigation API, sem entrada anterior, anterior do app, anterior de rota
  pública, `aposSalvar` com e sem destino anterior.
- Navegador (`tests/browser/frontend.spec.cjs`): lista → detalhe da orientação →
  Editar → Cancelar volta ao detalhe; Editar → Salvar volta ao detalhe e o
  Voltar seguinte vai à lista (formulário fora do histórico); detalhe da
  orientação → Ver detalhes do atendido → Voltar volta à orientação; link
  aberto direto cai na listagem; nova orientação → Cadastrar novo atendido →
  salvar volta com descrição preservada e o atendido associado; Cancelar volta
  sem perder a descrição; modal de fila mostra "Incluir na fila".
- Verificação: `make verify`, `npm run check`, `npm run lint`, `npm test`.
