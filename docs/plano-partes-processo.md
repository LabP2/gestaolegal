# Partes do processo: cadastro único, com atendido como fonte

Estado: **fases 0 a 3 implementadas** (migration `b8c4d2e6f1a3`, `ParteService`,
rotas `/api/partes`, telas). Fases 4 a 6 pendentes. Substitui a versão
anterior deste arquivo (que propunha copiar nome e documento do atendido,
coluna `papel` e polo `terceiro`; nada disso vale mais).

Base: decisões do dono (Roberto, 2026-12-07) e parecer técnico que embasa a
fonte única. A importação da PJ-UFMG espera esta reestruturação.

> **Revisão humana obrigatória** (CLAUDE.md, "Revisar antes do merge"): as
> migrations (§6), as regras de permissão por `urole` (§3.3), o filtro por
> unidade (§3.3, §4) e o contrato da API consumido pelo front (§7). Também
> toca dados pessoais de atendidos (nome, CPF, CNPJ). Cada item marcado com
> **[revisão humana]** abaixo.

## 1. Decisões que este plano segue

1. Catálogo de partes **do tenant inteiro**, não por unidade.
2. Tabela `partes`; `processo_partes` aponta para `id_parte`. **Adversário nunca vira atendido.**
3. **Fonte única**: quando a parte é atendido, nome e documentos vêm do atendido pela FK; `partes` não copia. Editar pela tela de partes grava no atendido.
4. Atendido só vira parte quando entra num processo (criação sob demanda). Atendimento sem processo não gera parte.
5. `processo_partes` ganha `lado` (`representado` | `adversario` | `interessado`), obrigatório em vínculo novo. `polo` (`ativo` | `passivo` | `outro`) continua sendo o polo processual. São informações diferentes. Acento só na tela ("adversário").
6. Todo processo, com ou sem caso, guarda partes em `processo_partes`. `casos_atendidos` continua dizendo quem são os atendidos do caso; ao criar processo num caso, eles são sugeridos como representados.
7. Edição do atendido pela tela de partes: qualquer usuário do tenant com permissão de editar processos, mesmo fora da unidade do atendido, **com auditoria**.
8. Parte sem atendido: CPF/CNPJ único por tenant e sugestão de parte existente pelo nome ao cadastrar.
9. CPF/CNPJ digitado que já é de um atendido: a parte é ligada a esse atendido e o usuário é avisado (primeiro alerta de conflito).
10. Nomes para pesquisa (DJEN e filtros) num cadastro único, `parte_nomes`, que substitui `atendido_nomes`; transparente na tela do atendido e na de partes.
11. Migração (§6) com revisão manual; nada é apagado automaticamente.
12. Advogados das partes e alerta de conflito completo: depois.
13. No tenant `pj-ufmg`, a UFMG (órgão público) é parte `representado` em cada processo, inclusive nos importados pelo script (§8).
14. A auditoria guarda CPF e CNPJ inteiros, visíveis só para `admin` (§2.4).
15. Só `admin` desvincula uma parte de um atendido (§3.6).

## 2. Modelo

Banco: MySQL **8.0.42** (`docker-compose.yml`, `docker-compose.dev.yml`).
CHECK é aplicado desde o 8.0.16, e o esquema já usa CHECK
(`ck_djen_monitor_tipo`, `ck_djen_ctx_rotulo`). Duas restrições do MySQL a
respeitar:

- CHECK **não pode** citar coluna usada em FK com ação referencial
  (`ON DELETE/UPDATE CASCADE | SET NULL`), erro 3823. As FKs abaixo ficam sem
  `ondelete` (RESTRICT), como o `fk_tenant` padrão.
- CHECK não pode usar subconsulta nem outra tabela: a unicidade de documento
  entre `partes` e `atendidos` fica no serviço (§3.4).

Os testes da API usam SQLite em memória, que também aplica CHECK; os testes
de `tests/database/test_multitenant_mysql.py` cobrem o MySQL real.

### 2.1 `partes`

| Coluna | Tipo | Regra |
|---|---|---|
| `id` | int PK | |
| `tenant_id` | int | `coluna_tenant()`; `unica_tenant_id("partes")` |
| `tipo` | String(15) NOT NULL | `fisica` \| `juridica` \| `orgao_publico` |
| `id_atendido` | int NULL | FK composta `(tenant_id, id_atendido) → atendidos(tenant_id, id)` |
| `nome` | String(150) NULL | só na parte sem atendido |
| `cpf` | String(11) NULL | só dígitos; só na parte sem atendido |
| `cnpj` | String(14) NULL | só dígitos; só na parte sem atendido |
| `obs` | Text NULL | |
| `criado_em`, `id_criado_por` | | FK composta para `usuarios` |

Constraints:

- `UNIQUE (tenant_id, id_atendido)`: um atendido é no máximo uma parte. Vários NULL são permitidos.
- `UNIQUE (tenant_id, cpf)` e `UNIQUE (tenant_id, cnpj)`: documento único entre partes sem atendido (NULL não colide).
- `ck_partes_origem`:
  ```sql
  (id_atendido IS NOT NULL AND nome IS NULL AND cpf IS NULL AND cnpj IS NULL)
  OR (id_atendido IS NULL AND nome IS NOT NULL AND TRIM(nome) <> '')
  ```
  Só exigir "FK xor nome" deixaria documento duplicado entrar na parte ligada; por isso a regra também zera os documentos locais.
- `ck_partes_tipo`: `tipo IN ('fisica','juridica','orgao_publico')`.
- `ck_partes_documento`: `cpf IS NULL OR cnpj IS NULL`.

**Tipo da parte ligada**: `atendidos` não tem o discriminador física/jurídica/órgão.
`tipo` fica em `partes` para todas as linhas. Na criação sob demanda, o valor
padrão vem do atendido (`cnpj` preenchido ou `pj_constituida = 'sim'` → `juridica`;
senão `fisica`), editável depois. É o único atributo de identidade guardado em
`partes` para a parte ligada.

### 2.2 `processo_partes` (evolui a tabela atual)

| Coluna | Regra |
|---|---|
| `id`, `tenant_id`, `id_processo` | como hoje; FK composta para `processos` |
| `id_parte` | int; FK composta `(tenant_id, id_parte) → partes`. NULL só durante a transição (§6) |
| `polo` | `ativo` \| `passivo` \| `outro` \| NULL (como hoje) |
| `lado` | `representado` \| `adversario` \| `interessado` \| NULL |
| `id_atendido` | **legado**, passa a NULL permitido; removido na fase 5 |

Constraints:

- `UNIQUE (tenant_id, id_processo, id_parte)`.
- `ck_processo_partes_polo`: `polo IS NULL OR polo IN ('ativo','passivo','outro')`.
- `ck_processo_partes_lado`: `lado IS NULL OR lado IN ('representado','adversario','interessado')`.
- `lado` aceita NULL só enquanto houver vínculos migrados pendentes de revisão (§6). O serviço exige `lado` em todo vínculo novo ou editado. Na fase 5, depois da revisão, a coluna vira NOT NULL.
- Sem `unidade_id`: a visibilidade vem do processo (`ProcessoService._visivel`).

### 2.3 `parte_nomes` (substitui `atendido_nomes`)

| Coluna | Regra |
|---|---|
| `id`, `tenant_id` | padrão |
| `id_parte` | FK composta para `partes` |
| `nome` | String(150) NOT NULL |
| `nome_normalizado` | String(150) NOT NULL (`normalizar_chave`) |

`UNIQUE (tenant_id, id_parte, nome_normalizado)` e índice
`(tenant_id, nome_normalizado)` para a busca.

### 2.4 `auditoria_cadastro` (nova)

Os logs da aplicação e `historicos` (obrigatório por caso) não servem de
histórico de edição de identidade. Tabela própria, gravada na **mesma
transação** da alteração:

`id`, `tenant_id`, `unidade_id` (unidade ativa de quem alterou),
`id_usuario`, `entidade` (`atendido` | `parte` | `parte_nome` | `processo_parte`),
`id_entidade`, `id_parte`, `origem` (`tela_partes` | `tela_atendido` | `djen` |
`importacao` | `migracao`), `acao`, `antes` (JSON), `depois` (JSON), `criado_em`.

`antes`/`depois` guardam CPF e CNPJ **inteiros**, sem máscara (decisão 14).
Leitura só para `admin`, na API e na tela; demais papéis não recebem esses
campos. Sem rota de listagem geral nesta fase. **[revisão humana: dados pessoais]**

### 2.5 Leitura da parte (projeção, sem cópia)

`PartesRepository` resolve os campos com `LEFT JOIN atendidos` (tenant nas
duas pontas):

```
nome = COALESCE(atendidos.nome, partes.nome)
cpf  = CASE WHEN partes.id_atendido IS NULL THEN partes.cpf  ELSE dígitos(atendidos.cpf)  END
cnpj = CASE WHEN partes.id_atendido IS NULL THEN partes.cnpj ELSE dígitos(atendidos.cnpj) END
```

Um lugar só monta essa projeção; `ProcessoRepository.partes` e
`nomes_das_partes` passam a usá-la. Uma view `partes_v` pode existir para
consulta manual, mas não recebe escrita nem substitui a autorização. Sem
trigger e sem coluna gerada: seriam outro caminho para divergir.

## 3. Regras de serviço (`ParteService`)

### 3.1 Criação sob demanda

- Selecionar um atendido como parte (editor de partes, criação de processo em caso, DJEN, variação de nome) chama `parte_do_atendido(id_atendido)`: devolve a parte existente ou cria uma (`tipo` padrão, §2.1). Dentro da transação da operação que a usou.
- Cadastrar variação de nome na tela do atendido que ainda não é parte cria a parte por baixo (decisão 10). É o único caso em que um atendido vira parte sem estar num processo.

### 3.2 Edição transparente

- `PUT /api/partes/<id>` com parte ligada: o `ParteService` delega nome/CPF/CNPJ ao `AtendidoService` (validações atuais, incluindo o CPF legado), na mesma transação; `tipo` e `obs` são gravados em `partes`.
- Semântica de limpeza: o update atual de atendido usa `model_dump(exclude_none=True)`, então `null` não apaga. A rota de partes usa `exclude_unset=True`: campo ausente fica como está; `null` explícito limpa (exceto `nome`).
- Renomear: o nome antigo vira variação em `parte_nomes` quando a parte tem publicações do DJEN ou já tinha variações (o DJEN continua casando o nome antigo).
- Toda alteração grava `auditoria_cadastro`.

### 3.3 Autorização **[revisão humana: urole e unidade]**

Decisão 7: editar a identidade de uma parte (inclusive a de um atendido de
outra unidade) é permitido a quem tem permissão de editar processos no
tenant. Proposta de regra concreta:

| Papel | Pode editar identidade de parte |
|---|---|
| `admin`, `prof`, `orient`, `colab_proj` (`PAPEIS_SEM_CASO`) | qualquer parte do tenant |
| `estag_direito`, `colab_ext` (`PAPEIS_PARTICIPANTE`) | só partes de processos que podem editar (casos de que participam) |

- A regra fica no serviço, não só na rota. O `PUT /api/atendidos/<id>` atual tem só `@authenticated` e restringe à unidade ativa; essa rota não muda. A exceção entre unidades existe **apenas** pelo caminho de partes, e sempre auditada.
- A API devolve `pode_editar` em cada parte. Documentos (CPF/CNPJ) aparecem para quem pode editar; os demais veem nome e tipo.
- A ficha do atendido (`/plantao/atendidos-assistidos/<id>`), triagem e dados socioeconômicos continuam restritos à unidade do atendido.
- O parecer técnico recomendava restringir à unidade dona do atendido. A decisão do dono foi pelo tenant inteiro com auditoria; o revisor deve confirmar que a auditoria (§2.4) cobre esse risco.

### 3.4 Documento único e ligação automática

Ao cadastrar parte sem atendido, ou ao editar o documento:

1. Normaliza para dígitos e valida (CPF/CNPJ).
2. Procura **atendido do tenant inteiro** com o mesmo documento (hoje `AtendidoRepository.id_por_cpf` procura só na unidade; ganha variante por tenant).
   - Um atendido: a parte é ligada a ele (criada sob demanda ou reaproveitada) e a resposta traz o aviso `documento_de_atendido` com nome e unidade do atendido. É o primeiro alerta de conflito (decisão 9). Se o vínculo pedido era `adversario`, o aviso diz que um atendido está sendo posto como adversário.
   - Mais de um atendido (há CPF repetido entre unidades no legado): não liga sozinho; responde 409 com os candidatos para o usuário escolher.
3. Procura parte sem atendido com o mesmo documento: reaproveita (a UNIQUE impede duplicar).
4. Concorrência: a UNIQUE cobre duas partes sem atendido. Entre `partes` e `atendidos` não há constraint possível; a checagem roda na transação com `SELECT ... FOR UPDATE` nas linhas candidatas. Resta a corrida "atendido novo com o mesmo CPF criado ao mesmo tempo", aceita e detectável pelo relatório da fase 4.

Não se promete deduplicação global de identidade: atendidos com CPF repetido entre unidades continuam existindo até alguém tratar esse legado.

### 3.5 Sugestão por nome

Ao cadastrar parte sem documento, `GET /api/partes?q=` devolve candidatas
antes de criar:

- busca em `UNION ALL` de dois ramos, filtrando na origem e paginando depois: (a) partes ligadas + atendidos do tenant ainda sem parte, pelo nome do atendido; (b) partes sem atendido, pelo nome local; mais `EXISTS` em `parte_nomes` para variações, sem multiplicar linhas;
- deduplicação pela identidade (`id_parte` ou `id_atendido`), nunca pelo nome;
- escolher um atendido sem parte cria a parte sob demanda (§3.1), sem recadastro;
- só partes sem atendido ou com atendido das unidades visíveis (unidade ativa; em
  "Todas", as do usuário). A mesma regra vale para a sugestão de parte do DJEN
  (acervo, Monitorados) e para o `id_parte` da importação, que recusa parte com
  atendido de outra unidade. O catálogo continua único no tenant;
- **exceção, o documento:** a busca por CPF/CNPJ (`GET /api/partes?documento=`) e a
  conferência (`POST /api/partes/conferir`, §3.4) continuam achando a parte ou o
  atendido em qualquer unidade do tenant, com nome e unidade, para evitar parte
  duplicada (decisão do Roberto na reauditoria do PR #514). Quem digita o documento
  já conhece a pessoa; a busca por nome não a revela;
- `POST /api/partes/<id>/nomes` segue a decisão 7 (edição de identidade no tenant
  inteiro, com auditoria): a variação gravada não faz a parte aparecer na busca nem
  na sugestão de outra unidade.

A busca "contém" (`ilike %x%`) não usa índice comum; com o volume atual
basta. Se ficar lento, prefixo ou índice FULLTEXT depois.

### 3.6 Transições

- **Adversário que procura a DAJ**: no fluxo normal de atendido, ao cadastrar com o mesmo CPF/CNPJ, o serviço encontra a parte sem atendido e oferece ligar. Ao ligar: `partes.id_atendido` é preenchido e nome/cpf/cnpj locais viram NULL (CHECK), variações preservadas, tudo numa transação auditada. **O `lado` dos processos anteriores não muda**: `id_atendido` é vínculo cadastral, não representação.
- **Atendido que vira adversário em outro processo**: novo vínculo com `lado = adversario`; a FK não muda.
- **Desvincular** (cadastro indevido, como os sem triagem adversários da migração): materializa nome e documentos do atendido em `partes` na mesma transação, limpa `id_atendido`, preserva variações e auditoria. Só depois, e só se o atendido não tiver casos, orientações, fila nem ficha de assistido, ele pode ser inativado. Operação de correção, **só `admin`** (decisão 15), na API e no serviço; os demais papéis recebem 403.

## 4. Processo de caso e sem caso unificados

- Leitura de partes de **qualquer** processo passa a ser só `processo_partes` (fim da origem `caso` em `ParteProcesso`).
- `casos_atendidos` continua a lista de atendidos do caso (cliente, permissões de participante, busca de caso por nome do cliente).
- Criar processo num caso: o front pré-preenche os atendidos do caso como `representado`, com o polo vindo de `posicao_assistido` quando houver; o usuário pode tirar, mudar e acrescentar adversários.
- Incluir atendido no caso **não** cria vínculo automático em processos já existentes; a tela do processo mostra "atendidos do caso fora das partes" com ação de incluir.
- Permissão para editar partes de processo de caso: a régua atual do caso (quem vê, edita). Sem caso: `PAPEIS_SEM_CASO`. **[revisão humana: urole]**
- Filtro por unidade continua no processo; as partes não carregam unidade. **[revisão humana: unidade]**

## 5. DJEN e filtros

| Lugar | Hoje | Depois |
|---|---|---|
| Filtro `parte` da lista de processos (`ProcessoRepository`) | nome do atendido, `atendido_nomes`, atendidos do caso | nome projetado da parte + `parte_nomes`, só via `processo_partes`; deduplica por processo |
| Sugestões em publicações (`AtendidoRepository.sugerir_por_nomes`, acervo) | sugere atendidos | sugere **partes** (projeção + `parte_nomes`); indica quando a parte é atendido, sem tratar parte sem atendido como cliente |
| Importar publicação (`DJENService`, `id_atendido`, `sem_parte`) | processo novo com atendido como parte | aceita `id_parte` ou `id_atendido` (cria parte sob demanda) e `lado` obrigatório; pode criar parte sem atendido a partir do destinatário, com o polo do DJEN |
| Variações na ficha do atendido (`nomes-djen.svelte`, `/api/atendidos/<id>/nomes`) | `atendido_nomes` | mesma tela e mesma rota, gravando em `parte_nomes` da parte do atendido (criada sob demanda) |
| Monitoramento por parte (`djen_monitoramentos`) | texto livre | sem mudança |

## 6. Migração **[revisão humana: migration]**

Duas ou mais migrations, com `alembic -c migrations/alembic.ini heads`
conferido antes de cada PR. Nada é apagado automaticamente; cada etapa
registra em `auditoria_cadastro` com `origem = 'migracao'`.

### 6.1 Etapa aditiva (fase 1)

1. Cria `partes`, `parte_nomes`, `auditoria_cadastro`; acrescenta `id_parte` e `lado` em `processo_partes`; `processo_partes.id_atendido` passa a NULL permitido; CHECKs e UNIQUEs de §2.
2. **Uma parte por tenant + atendido** para todo atendido que aparece em `processo_partes`, em `casos_atendidos` de casos com processo, ou em `atendido_nomes`. Preenche `processo_partes.id_parte`.
3. **Processos de caso**: para cada processo com `id_caso`, cada atendido de `casos_atendidos` vira vínculo `lado = representado`, `polo` derivado de `posicao_assistido` (`Autor` → `ativo`, `Réu` → `passivo`, `Interessado`/`Terceiro` → `outro`, vazio → NULL).
4. **Processos sem caso** (linhas atuais de `processo_partes`): compara o polo da linha com o polo derivado de `posicao_assistido`:
   - mesmo polo → `representado`;
   - polo oposto (ativo × passivo) → `adversario`;
   - qualquer lado indeterminado (polo NULL ou `outro`, ou `posicao_assistido` vazia/`Interessado`/`Terceiro`) → `lado` NULL, **revisão manual**.
5. Copia `atendido_nomes` para `parte_nomes`. `atendido_nomes` fica intacta, sem uso pela aplicação, até a fase 5.
6. Validação na própria migration (aborta com erro se falhar): número de linhas de `processo_partes` igual antes e depois; nenhuma linha com `id_parte` NULL; nenhum `id_parte` de outro tenant; contagem de `parte_nomes` igual à de `atendido_nomes`; nenhuma parte duplicada por `(tenant_id, id_atendido)`.

"Todos eram atendidos" não prova que eram representados: a regra de 6.1.4
é só uma classificação inicial, e as classificadas automaticamente também
aparecem no relatório.

### 6.2 Revisão manual (fase 4)

Relatório e tela para `admin`:

- vínculos com `lado` NULL, para escolher o lado;
- atendidos `sem_triagem` com vínculo `adversario` (classificado ou revisado), candidatos a **parte sem atendido**: a ação "desvincular" (§3.6) materializa os dados em `partes` e só então permite inativar o atendido, se ele não tiver caso, orientação, fila nem ficha;
- CPF/CNPJ repetido entre atendidos de unidades diferentes (§3.4).

### 6.3 Limpeza (fase 5, migration separada)

Só depois de o relatório zerar os pendentes: `lado` NOT NULL,
`id_parte` NOT NULL, remoção de `processo_partes.id_atendido` e de
`atendido_nomes`. Antes de rodar: dump do banco e a mesma validação de 6.1.6.

### 6.4 Antes de produção

Medir (consulta de leitura em produção, **com autorização explícita**):
linhas de `processo_partes`, processos de caso com atendidos,
`atendido_nomes`, atendidos `sem_triagem`, CPFs repetidos entre unidades.
Ensaio da migration num restore local de produção
(`scripts/producao_para_local.sh`), conferindo também `alembic upgrade` no
MySQL real; os testes em SQLite não rodam Alembic.

### 6.5 Fase 0: medição e ensaio (2026-12-07)

Medição em produção só com `SELECT`, numa transação `READ ONLY`, alembic
`a7e3c1d9f042`. Só contagens:

| Item | Produção |
|---|---|
| Processos (tenant `daj-ufmg` / `pj-ufmg`) | 91 (todos de caso) / 5 (1 de caso, 4 sem caso) |
| Linhas em `processo_partes` | 3 (2 em processo sem caso, 1 em processo de caso) |
| Pares processo × atendido via `casos_atendidos` | 101 (92 processos, 94 atendidos) |
| Processos de caso sem atendido no caso | 0 |
| Linhas duplicadas em `casos_atendidos` | 0 |
| Atendidos `sem_triagem` | 1 (está nas 3 linhas de `processo_partes`) |
| `atendido_nomes` | 0 |
| Partes a criar (atendidos distintos) | 94 |
| CPFs repetidos no tenant `daj-ufmg` | 285 grupos, 713 atendidos; 5 grupos entre unidades; maior grupo 23; 1 grupo de dígito repetido |
| CNPJs repetidos | 0 |
| CPF repetido entre atendidos que viram parte | 0 |
| `posicao_assistido` | `autor` 72, `Autor` 2, `reu` 14, `Réu` 3, vazio 5 (1 de caso, 4 sem caso) |
| Linhas sem lado decidível pela regra 6.1.4 | 2 (polo NULL, processo sem `posicao_assistido`) |
| Processos sem nenhuma parte depois da migração | 2 (sem caso, importados do DJEN "sem parte") |

`posicao_assistido` tem caixa e acento variados: a migração compara sem caixa
e sem acento. A linha antiga cujo atendido também é cliente do caso segue a
regra do caso (6.1.3), não a de 6.1.4.

Ensaio num restore local do dump de produção (MySQL 8.0.42, container
descartável): `upgrade` de `a7e3c1d9f042` para `b8c4d2e6f1a3` cria 94 partes
(92 físicas, 2 jurídicas), 100 vínculos novos de processo de caso, classifica
101 representados e deixa 2 pendentes (lado NULL), 103 linhas em
`processo_partes`, 197 registros em `auditoria_cadastro`; validação interna
passou. `downgrade` e novo `upgrade` funcionaram e deram o mesmo resultado.
O dump foi apagado ao fim.

## 7. API e front **[revisão humana: contrato da API]**

### 7.1 API

| Rota | Mudança |
|---|---|
| `GET /api/partes?q=&documento=` | nova: candidatas (partes + atendidos sem parte), §3.5 |
| `POST /api/partes/conferir` | só consulta (substitui o `POST /api/partes`, removido): `{candidata, aviso}`; `candidata` é a parte ou o atendido dono do CPF/CNPJ (aviso `parte_existente` ou `documento_de_atendido`, §3.4) ou nula se o documento está livre; 409 com candidatos se houver mais de um atendido |
| `GET/PUT /api/partes/<id>` | nova: projeção e edição transparente; `pode_editar` |
| `GET/POST/DELETE /api/partes/<id>/nomes` | nova: variações em `parte_nomes` |
| `GET/POST/DELETE /api/atendidos/<id>/nomes` | mesma URL; passa a ler e gravar `parte_nomes` |
| `POST /api/processos`, `PUT /api/processos/<id>`, rotas de processo de caso | `partes: [{id_parte?, id_atendido?, nova?, polo, lado}]`; exige `lado` e exatamente um de `id_parte`, `id_atendido` (cria parte sob demanda) ou `nova` (`{tipo, nome, cpf?, cnpj?, obs?}`: parte sem atendido criada na mesma transação do processo). Documento de `nova` que ganhou dono depois da consulta: 409 com `details.field` |
| `GET /api/processos`, `GET /api/processos/<id>` | `partes[]` com `id` (vínculo), `id_parte`, `id_atendido` (nullable), `nome`, `tipo`, `polo`, `lado`, `sem_triagem`, `pode_editar`; `origem` mantida e sempre `processo` na transição, removida na fase 5 |
| `POST /api/djen/busca-parte/importar` | `id_parte` ou `id_atendido`, mais `lado` |
| `POST /api/atendidos/simplificado` | continua (cliente sem triagem); o editor de partes deixa de usá-lo para adversário |

Tipos em `web/src/lib/types/processo.ts` (`ParteProcesso`, `PoloParte`,
novo `LadoParte`, `POLO_PARTE_LABEL`, `LADO_PARTE_LABEL`), novo
`web/src/lib/types/parte.ts`, e chamadas em `api-client.ts`.

### 7.2 Front

- `partes-editor.svelte`: busca em `/api/partes` (atendidos marcados como tal), cadastro rápido de parte sem atendido (tipo, nome, CPF/CNPJ), aviso quando o documento é de atendido, seleção de `lado` (obrigatória) e `polo`.
- Tela do processo: selo de lado e de polo; link para a ficha só quando há `id_atendido` **e** o usuário vê a unidade do atendido; edição da parte num diálogo.
- Processo de caso: formulário com os atendidos do caso pré-preenchidos como representados (§4).
- Ficha do atendido: "Nomes para o DJEN" sem mudança visual.
- Lista Atendidos/Assistidos: sem mudança; deixa de receber adversários novos.

## 8. Script da PJ-UFMG nesse modelo

`scripts/importar_processos_planilha.py` (branch atual, não executado) muda para:

1. Para cada "Nome" da planilha de Planos: procurar parte **sem atendido** do tenant `pj-ufmg` com o mesmo `nome_normalizado`; se houver uma, reaproveitar; se não, criar `partes(tipo='fisica', nome=..., id_atendido=NULL)`. Não procura atendidos e **não grava em `atendidos`**.
2. Vincular com `processo_partes(id_parte, lado='adversario', polo='ativo')`.
3. Registrar `auditoria_cadastro` com `origem = 'importacao'` e o autor (`--autor`).
4. Relatório: partes adversárias criadas e reaproveitadas, vínculos, processos marcados para o DJEN.
5. A UFMG entra como parte representada em todos os processos (decisão 13): o script garante uma única parte `orgao_publico` sem atendido no tenant `pj-ufmg` (nome "Universidade Federal de Minas Gerais", CNPJ 17.217.985/0001-04, a conferir antes da execução; reaproveitada pelo CNPJ se já existir) e a vincula a cada processo com `lado='representado'`, polo `passivo`. O relatório conta esses vínculos.

O script continua escrevendo direto no banco (como hoje), então replica as
regras do `ParteService` que lhe dizem respeito (CHECK garante a forma;
nome normalizado e auditoria ficam no script) e ganha testes próprios.
Roda só depois da fase 5 em produção, com autorização.

## 9. Fases

| Fase | Entrega | Revisão humana |
|---|---|---|
| 0 | Medições em produção (§6.4, com autorização); ensaio de migração num restore local | acesso a produção |
| 1 | Migration aditiva + backfill + validação (§6.1); `PartesRepository` com a projeção; `ProcessoRepository` lendo partes só de `processo_partes` | migration |
| 2 | `ParteService` (sob demanda, edição transparente, documento único, ligação com aviso, sugestão, transições), `auditoria_cadastro`, rotas `/api/partes`, compatibilidade de `id_atendido` nas rotas de processo, DJEN e filtros em `parte_nomes` | urole, unidade, contrato |
| 3 | Front: editor de partes, tela do processo, processo de caso, tipos e `api-client.ts` | contrato |
| 4 | Relatório e tela de revisão manual (§6.2); classificação dos pendentes e desvinculação dos adversários sem triagem | dados pessoais |
| 5 | Migration de limpeza (§6.3); remoção da compatibilidade da API | migration, contrato |
| 6 | Script da PJ-UFMG (§8); simulação local; execução com autorização | produção |
| depois | Advogados das partes; alerta de conflito completo | |

## 10. Testes

- **Esquema** (`tests/database/`): CHECKs de `partes` e `processo_partes` (ligada com nome local recusa; sem atendido sem nome recusa; lado/polo inválidos recusam), UNIQUEs, FKs compostas impedindo parte de outro tenant; mesmos casos em `test_multitenant_mysql.py` no MySQL 8.0.42.
- **Migração**: banco montado com processos de caso e sem caso, `posicao_assistido` em cada valor, polos NULL/`outro`, `atendido_nomes`, CPFs repetidos; confere lados, pendentes, contagens e que nada foi apagado; segunda execução não duplica.
- **Serviço**: criação sob demanda idempotente; edição pela parte grava no atendido e audita; `null` explícito limpa, ausência não; documento de atendido liga com aviso; dois atendidos com o mesmo CPF dão 409; documento repetido entre partes sem atendido recusado; transições de §3.6 sem alterar `lado` anterior.
- **Autorização e isolamento**: `PAPEIS_SEM_CASO` edita parte de atendido de outra unidade (auditado); estagiário só nas partes dos seus casos; ficha do atendido continua restrita à unidade; nenhuma rota vê parte de outro tenant.
- **DJEN e filtros**: filtro `parte` por variação em `parte_nomes`; sugestão retorna parte sem atendido sem marcá-la como cliente; importar publicação com `id_parte` e com `id_atendido`.
- **API de compatibilidade**: rotas de processo aceitando `id_atendido` durante a transição.
- **Script PJ-UFMG**: nenhum `INSERT` em `atendidos`; reaproveitamento por nome normalizado; uma só parte UFMG, vinculada como representada a todo processo importado; reexecução sem duplicar.
- **Auditoria e desvinculação**: CPF/CNPJ de `antes`/`depois` aparecem só para `admin`; desvincular por papel diferente de `admin` dá 403.
- Front: `npm run check && npm run lint`.
