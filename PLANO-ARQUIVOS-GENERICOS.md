# Plano: arquivos genéricos (caso, orientação, processo, evento e atendido)

Só planejamento: nada foi implementado. Tamanhos: pequeno, médio, grande.
Revisado em 09/12/2026 com as decisões de Roberto. Substitui a versão anterior
por inteiro: o evento entra como dono desde o início, as pastas passam a ser
aninhadas, o atendido vira o quinto dono, a aba do caso ganha a pasta virtual
Processos e a pergunta sobre o nome das tabelas está respondida.

## Decisões já tomadas (Roberto)

| Tema | Decisão |
|---|---|
| Tabelas | `arquivosCaso` vira `anexos` e `pastasCaso` vira `pastas_anexos`. As duas são alteradas no lugar: nenhuma linha copiada, nada se move no volume |
| Donos | Cinco: caso, orientação jurídica, processo, evento e atendido. Exatamente um por arquivo e por pasta |
| Pasta x arquivo | FK composta: o banco garante que a pasta é do mesmo dono do arquivo |
| Eventos | `arquivosEvento` migra para `anexos` já no começo da série. Nome derivado da referência, tamanho lido do volume, data do evento, autor nulo, bytes onde estão. O formulário do evento passa a usar o service genérico |
| Pastas | Aninhadas (pasta dentro de pasta) |
| Atendido | Aba Arquivos com árvore virtual montada pelas ligações, sem copiar arquivos |
| Escrita pela árvore | Numa pasta virtual de um dono, quem tem permissão naquele dono envia, e o arquivo vai para aquele dono. Cada arquivo segue a visibilidade do seu dono, inclusive a regra de participante do processo |
| Aba do caso | Ganha a pasta virtual Processos, ao lado de Eventos (reverte a decisão anterior) |
| Abas Arquivos | Orientação, processo e atendido ganham a aba; a tela atual de cada um vira a aba principal |
| Papéis | Orientação e processo: os do caso. No processo, `colab_proj` só lê. Atendido e evento: proposta abaixo, marcada como pergunta |
| Histórico | Só o caso registra. Orientação, processo, evento e atendido ficam sem histórico por enquanto |
| Limite | 10 MB em toda a série. 100 MB num PR separado, depois dela |

## O que existe hoje

| Peça | Onde |
|---|---|
| `arquivosCaso`: `id_caso` anulável, FK com CASCADE, sem `unidade_id` | `gestaolegal/database/tables.py:488-514` |
| `pastasCaso`: um nível, nome único por caso, FK com CASCADE | `gestaolegal/database/tables.py:467-486` (UNIQUE em `:483`) |
| `arquivosEvento`: só `link_arquivo`, `id_evento`, `id_caso`, `indisponivel_origem` | `gestaolegal/database/tables.py:445-462` |
| `eventos.arquivo` (coluna legada, ainda consultada) | `gestaolegal/database/tables.py:419`, `gestaolegal/repositories/evento_repository.py:50-54` |
| `arquivos` (acervo geral, outra tela; nome ocupado) | `gestaolegal/database/tables.py:516` |
| Precedente de CHECK sobre coluna de FK sem ação referencial | `gestaolegal/database/tables.py:1015-1027` (`partes`) |
| Repositório dos anexos do caso | `gestaolegal/repositories/arquivo_caso_repository.py:14-112` |
| Arquivos e pastas dentro do `CasoService` (cerca de 600 linhas) | `gestaolegal/services/caso_service.py:470-1097` |
| Papéis de anexo do caso | `gestaolegal/services/caso_service.py:73-74` |
| Nome reservado "Eventos" e limite de 100 caracteres no nome de pasta | `gestaolegal/services/caso_service.py:93-94`, `:886-888` |
| Excluir pasta só vazia | `gestaolegal/services/caso_service.py:924-940` |
| Anexos de evento: gravar, excluir, baixar | `gestaolegal/services/evento_service.py:198-209`, `:294-357` |
| Quem exclui anexo de evento: admin ou quem criou o evento | `gestaolegal/services/evento_service.py:294-300` |
| Rotas de arquivos e pastas do caso, e de anexos de evento | `gestaolegal/controllers/caso_controller.py:395-566` |
| Prefixos dos blueprints | `gestaolegal/controllers/__init__.py:29-46` |
| Volume: `<raiz>/<tenant_id>/<categoria>/<ref>`; categorias; limite | `gestaolegal/services/private_file_storage.py:65-80`, `gestaolegal/config.py:123-125` |
| Nome a partir da referência (`<uuid32>_<nome>`) | `gestaolegal/services/private_file_storage.py:128-141` |
| Visibilidade do processo (unidade + participante) | `gestaolegal/services/processo_service.py:257-263`, `:305-322`; `gestaolegal/repositories/processo_repository.py:162-177` |
| Papéis do processo | `gestaolegal/services/parte_service.py:41-42`, `gestaolegal/controllers/processo_controller.py:32` |
| Visibilidade do caso, da orientação e do atendido (unidades visíveis) | `caso_service.py:162-166`, `orientacao_juridica_service.py:45-48`, `atendido_service.py:39-43` |
| Navegador de arquivos (1304 linhas) | `web/src/lib/components/casos/arquivos/navegador-arquivos.svelte` |
| Estado de pasta de um nível só: `'caso' \| 'eventos' \| number` | `navegador-arquivos.svelte:106-107` |
| Fila de envio, sempre para `caso/${casoId}/arquivos` | `navegador-arquivos.svelte:372-431` (URL em `:406`) |
| Abas do caso | `web/src/lib/constants/caso-abas.ts`, `web/src/routes/(dashboard)/casos/[id]/+page.svelte:373-400`, navegador montado fora das abas em `:731-737` |
| Formulário e lista de anexos do evento | `web/src/lib/components/evento-dialog.svelte`, `web/src/lib/components/anexos-evento.svelte`, `web/src/routes/(dashboard)/casos/[id]/eventos/[eventoId]/editar/+page.svelte:71-95` |
| Telas sem abas | `plantao/orientacoes-juridicas/[id]/+page.svelte` (202 linhas), `processos/[id]/+page.svelte` (312), `plantao/atendidos-assistidos/[id]/+page.svelte` (718) |
| O serviço `migrate` não monta o volume de uploads | `docker-compose.yml:13-28` (a API monta em `:36-37`) |

Fatos que pesam:

- **Todos os donos têm exclusão lógica** (`caso_service.py:429`, `processo_service.py:563-568`, `orientacao_juridica_repository.py:150-155`, `evento_service.py:308-319`). O CASCADE das FKs atuais nunca dispara no uso normal.
- **A visibilidade não é a mesma.** Caso, orientação, evento e atendido: basta a unidade estar visível. Processo: também a regra de participante. `estag_direito` e `colab_ext` só veem processos de casos de que participam e **nunca** veem processo sem caso (`processo_service.py:317-321`).
- **Envio e gestão usam unidades diferentes.** O envio exige a unidade ativa (`caso_service.py:602-604`); renomear, mover e excluir aceitam as unidades visíveis (`caso_service.py:1091-1097`). O refactor preserva isso.
- **`_completar` busca o autor um a um** (`caso_service.py:478-492`), com cache por id. Na árvore isso vira N+1 e precisa de um IN único.

## Contagem local (sem produção)

Feita no banco local de diagnóstico (`gl-sculpin-diag-db-1`, revisão Alembic
`b8c4d2e6f1a3`, anterior às pastas). As contagens de `arquivosCaso` (250, todas
com `id_caso`) e `arquivosEvento` (465) batem com as de produção que Roberto
informou; o resto deve ser próximo, mas precisa ser confirmado lá.

| Dado | Local | O que falta para a árvore |
|---|---|---|
| `arquivosEvento` | 465 linhas em 341 eventos | nome, tamanho, data e autor |
| … sem prefixo `<uuid32>_` (herdadas da 2.0) | 8 | o nome vira a própria referência |
| … `indisponivel_origem = 1` | 8 | sem bytes; migram com a marca |
| … de evento inativo | 33 | migram, mas não aparecem (evento com `status = 0`) |
| … com `id_caso` diferente do caso do evento | 0 | — |
| … referência repetida | 0 | — |
| Referência igual em `arquivosCaso` e `arquivosEvento` | 2 | são arquivos diferentes, em categorias diferentes; a categoria sai do dono |
| `eventos.arquivo` preenchido | 0 de 1254 | a coluna legada pode deixar de ser consultada |
| Orientações sem atendido | 210 de 2423 | não aparecem em nenhuma árvore; continuam na própria aba |
| Casos sem atendido | 0 de 988 | — |
| Casos com mais de um atendido | 28 | aparecem na árvore de cada um |
| Caso de unidade diferente da do atendido | 2 | aparecem só para quem vê a unidade do caso |
| Processos sem caso | 209 de 301 | ligam ao atendido só por `processo_partes` |
| … sem nenhuma parte `representado` | 4 | não aparecem em nenhuma árvore |
| … com vínculo de `lado` nulo (migrado, sem revisão) | 2 | idem, até alguém revisar o lado |
| … com representado sem atendido | 0 | — |
| … alcançáveis por algum atendido | 205 | — |
| `processo_partes` cuja parte não tem `id_atendido` | 449 de 757, todas `adversario` | esperado: parte contrária não é atendido |
| `processo_partes.id_atendido` (legado) divergente de `partes.id_atendido` | 0 | a árvore usa só `partes.id_atendido` |
| Maior número de casos de um atendido | 15 | — |
| Maior número de orientações de um atendido | 9 | — |
| Maior número de processos em que um atendido é representado | **206** | exige paginação no nó "Processos sem caso" |
| Maior número de eventos de um caso | 26 | — |
| Maior número de processos de um caso | 2 | — |

O tamanho dos anexos de evento não pôde ser contado: o volume não está nesta
máquina.

### Consultas de leitura para produção

Só `SELECT`. Rodar por quem tem acesso, à noite ou numa réplica.

```sql
-- 1. Processos sem caso: total, sem representado e com lado pendente.
SELECT COUNT(*) AS avulsos,
       SUM(NOT EXISTS (SELECT 1 FROM processo_partes pp
                       WHERE pp.id_processo = p.id AND pp.lado = 'representado')) AS sem_representado,
       SUM(EXISTS (SELECT 1 FROM processo_partes pp
                   WHERE pp.id_processo = p.id AND pp.lado IS NULL)) AS com_lado_nulo
FROM processos p WHERE p.id_caso IS NULL;

-- 2. Partes sem id_atendido, por lado (só "representado" importa para a árvore).
SELECT pp.lado, COUNT(*) FROM processo_partes pp
JOIN partes pa ON pa.id = pp.id_parte AND pa.tenant_id = pp.tenant_id
WHERE pa.id_atendido IS NULL GROUP BY pp.lado;

-- 3. Vínculo legado que discorda da parte (deve dar 0).
SELECT COUNT(*) FROM processo_partes pp
JOIN partes pa ON pa.id = pp.id_parte AND pa.tenant_id = pp.tenant_id
WHERE pp.id_atendido IS NOT NULL AND NOT (pa.id_atendido <=> pp.id_atendido);

-- 4. Maior número de processos representados por atendido (dimensiona a paginação).
SELECT pa.id_atendido, COUNT(DISTINCT pp.id_processo) n FROM processo_partes pp
JOIN partes pa ON pa.id = pp.id_parte AND pa.tenant_id = pp.tenant_id
WHERE pp.lado = 'representado' AND pa.id_atendido IS NOT NULL
GROUP BY pa.id_atendido ORDER BY n DESC LIMIT 5;

-- 5. Anexos de evento: herdados, indisponíveis, de evento inativo, nome longo.
SELECT COUNT(*),
       SUM(a.link_arquivo NOT REGEXP '^[0-9a-f]{32}_'),
       SUM(a.indisponivel_origem),
       SUM(e.status = 0),
       SUM(CHAR_LENGTH(a.link_arquivo) > 255 + 33)
FROM arquivosEvento a JOIN eventos e ON e.id = a.id_evento AND e.tenant_id = a.tenant_id;

-- 6. Referência legada no próprio evento (deve dar 0).
SELECT COUNT(*) FROM eventos WHERE arquivo IS NOT NULL AND arquivo <> '';

-- 7. Orientações sem atendido.
SELECT COUNT(*) FROM orientacao_juridica o WHERE NOT EXISTS
  (SELECT 1 FROM atendido_xOrientacaoJuridica x
   WHERE x.id_orientacaoJuridica = o.id AND x.tenant_id = o.tenant_id);

-- 8. Pastas com nome que vai ficar reservado (deve dar 0; hoje a tabela está vazia).
SELECT COUNT(*) FROM pastasCaso WHERE nome IN ('Eventos', 'Processos');
```

## 1. Modelo de dados final

### `anexos` (hoje `arquivosCaso`)

| Coluna | Tipo | Observação |
|---|---|---|
| `id` | INT PK | ids atuais preservados |
| `link_arquivo`, `nome`, `tamanho`, `criado_em`, `id_criado_por`, `indisponivel_origem` | como hoje | |
| `id_pasta` | INT NULL | nulo = raiz do dono |
| `id_caso` | INT NULL | já existe; deixa de ser o único dono |
| `id_orientacao`, `id_processo`, `id_evento`, `id_atendido` | INT NULL | novas |
| `tenant_id` | INT NOT NULL | |

Restrições:

- `ck_anexos_um_dono`: `(id_caso IS NOT NULL) + (id_orientacao IS NOT NULL) + (id_processo IS NOT NULL) + (id_evento IS NOT NULL) + (id_atendido IS NOT NULL) = 1`. Vale no MySQL e no SQLite.
- Dono: `fk_tenant` para cada uma das cinco colunas, **sem `ondelete`**. O MySQL recusa CHECK sobre coluna de FK com ação referencial (erro 3823). É o mesmo arranjo de `partes` (`tables.py:1026`), que já roda em produção.
- **Pasta do mesmo dono:** cinco FKs compostas, uma por dono, `(tenant_id, id_<dono>, id_pasta) → pastas_anexos(tenant_id, id_<dono>, id)`. Funciona porque FK composta com alguma coluna nula não é conferida (MATCH SIMPLE, no MySQL e no SQLite): com o CHECK, exatamente uma das cinco tem o dono preenchido, e essa é conferida sempre que `id_pasta` não for nulo. A FK simples atual para `pastasCaso` sai, porque fica redundante.
- Índices: cada FK de pasta cria `(tenant_id, id_<dono>, id_pasta)`, que também serve à FK do dono (prefixo) e à listagem "arquivos do dono nesta pasta". Não há índice extra. São cinco índices numa tabela de centenas de linhas.
- Sem `unidade_id`: a unidade vem do dono. O processo troca de unidade ao trocar de caso (`processo_service.py:223-230`), e uma cópia ficaria desatualizada.

### `pastas_anexos` (hoje `pastasCaso`)

| Coluna | Tipo | Observação |
|---|---|---|
| `id`, `nome`, `criado_em`, `id_criado_por`, `tenant_id` | como hoje | `nome` até 100 caracteres no service |
| cinco colunas de dono | INT NULL | `id_caso` passa a aceitar nulo |
| `id_pasta_pai` | INT NULL | lista de adjacência; nulo = raiz do dono |
| `id_pai_chave` | INT, gerada e armazenada: `COALESCE(id_pasta_pai, 0)` | só para a unicidade na raiz |

Restrições:

- `ck_pastas_anexos_um_dono`: o mesmo CHECK de cinco termos.
- Pai diferente da própria pasta: validado no service junto dos ciclos. Decisão aprovada em 09/12/2026: sem CHECK e sem triggers, pois MySQL 8.0.42 recusa referência à coluna AUTO_INCREMENT em CHECK (erro 3818), reproduzido em contêiner isolado. Testar autorreferência e ciclos com mais de uma pasta.
- Alvo das FKs: cinco `UNIQUE (tenant_id, id_<dono>, id)`. Também servem de índice para listar as pastas de um dono.
- **Pai do mesmo dono:** cinco FKs autorreferentes `(tenant_id, id_<dono>, id_pasta_pai) → pastas_anexos(tenant_id, id_<dono>, id)`, sem ação. Excluir uma pasta com subpasta é recusado pelo banco.
- **Nome único por pai:** cinco `UNIQUE (tenant_id, id_<dono>, id_pai_chave, nome)`. Sem a coluna gerada, as pastas da raiz (`id_pasta_pai` nulo) escapariam da unicidade, porque o MySQL não iguala NULLs. A collation `utf8mb4_0900_ai_ci` continua ignorando caixa e acento. O SQLite dos testes (3.53) e o SQLAlchemy 2.0 (`Computed`) suportam coluna gerada.
- O nome é conferido também no service, com `normalizar_chave`, como hoje (`caso_service.py:870-893`). O UNIQUE é a rede de segurança.

### Pastas aninhadas: regras

| Tema | Regra proposta |
|---|---|
| Profundidade | No máximo 5 níveis abaixo da raiz do dono. O service confere ao criar e ao mover: `nível(destino) + altura(subárvore movida) ≤ 5` |
| Nomes reservados | "Eventos" e "Processos", só na raiz de um caso (são as pastas virtuais). Nas demais pastas e donos, livres |
| Mover pasta | `PATCH .../pastas/<id>` com `id_pasta_pai`. Só dentro do mesmo dono, garantido pela FK |
| Ciclos | Antes de mover, o service sobe os ancestrais do destino (no máximo 5 passos, ou um `WITH RECURSIVE`, que MySQL 8 e SQLite aceitam) e recusa se encontrar a pasta movida. A transação trava as pastas do dono com `SELECT ... FOR UPDATE` para que dois movimentos simultâneos não fechem um ciclo |
| Excluir | Recusa se houver arquivo em qualquer nível, com a contagem (como hoje). Sem arquivo, exclui a pasta e as subpastas vazias, de baixo para cima. Exclusão recursiva com arquivos fica de fora: apagaria bytes do volume sem volta |
| Mover arquivo | Para qualquer pasta do mesmo dono ou para a raiz. **O arquivo nunca troca de dono**, porque a categoria no volume sai do dono |

## 2. Migration e rollback

Duas migrations encadeadas, em PRs separados (seção 6). Antes de abrir cada
PR: `alembic -c migrations/alembic.ini heads` com um head só (hoje
`d4e6f8a0b2c3`).

### M1: renomear e generalizar

1. **Pré-checagem:** `arquivosCaso` com `id_caso IS NULL` e `pastasCaso` com nome "Processos". Se houver, aborta com a contagem, no padrão de `a8b9c0d1e2f3_eventos_multiplos_arquivos.py:28`. Produção: 0 e 0.
2. Remover as FKs com CASCADE (`fkt_arquivosCaso_id_caso`, `fkt_pastasCaso_id_caso`) e a FK simples `fkt_arquivosCaso_id_pasta`.
3. `RENAME TABLE arquivosCaso TO anexos, pastasCaso TO pastas_anexos` (metadados, instantâneo).
4. Adicionar as quatro colunas de dono nas duas tabelas, `id_pasta_pai` e `id_pai_chave` nas pastas. `pastas_anexos.id_caso` passa a aceitar nulo.
5. Trocar `uq_pastasCaso_caso_nome` pelos cinco UNIQUE de nome; criar os cinco UNIQUE alvo.
6. Recriar todas as FKs com os nomes de `nome_fk_tenant` (`tables.py:81-88`) para as tabelas novas, sem ação referencial, mais as FKs compostas de pasta e de pai.
7. Criar os dois CHECKs de dono. A validação de ciclos, inclusive pai igual ao próprio id, fica no service (decisão de 09/12/2026).

Com 250 linhas e nenhuma pasta, cada `ALTER` leva segundos. Os ids não mudam,
então URLs e textos do histórico continuam válidos.

### M2: anexos de evento

1. **Pré-checagem:** `arquivosEvento` com `id_evento` nulo ou evento inexistente aborta.
2. `INSERT INTO anexos (link_arquivo, nome, tamanho, criado_em, id_criado_por, id_pasta, indisponivel_origem, id_evento, tenant_id)` a partir de `arquivosEvento JOIN eventos`:
   - `nome`: a regra de `nome_original` (`private_file_storage.py:128-141`), aplicada em Python dentro da migration (465 linhas): tira o prefixo `<uuid32>_` quando houver, corta em 255;
   - `tamanho`: nulo na migration. O serviço `migrate` não monta o volume (`docker-compose.yml:13-28`). Um script idempotente, `scripts/preencher_tamanho_anexos.py`, roda no contêiner da API logo depois e preenche `tamanho` de toda linha com `tamanho IS NULL` cujo arquivo exista. Isso cobre também os anexos antigos do caso;
   - `criado_em`: `eventos.data_evento` à meia-noite;
   - `id_criado_por`: nulo;
   - `link_arquivo` igual: os bytes ficam em `<tenant>/eventos/`.
3. `DROP TABLE arquivosEvento`. A coluna `eventos.arquivo` fica (0 linhas preenchidas), mas o código deixa de consultá-la; a remoção fica para outro PR.
4. `tests/database/test_tenant_schema.py:42` passa de 51 para 50 tabelas. Ajustar essa contagem acompanha a remoção da tabela e não afrouxa nada, mas fica registrado para o revisor.

Os ids dos anexos de evento mudam (passam a ser ids de `anexos`). Só as URLs de
download usam esses ids, e elas são montadas na hora pela tela.

### Rollback

- **M2 `downgrade`:** recria `arquivosEvento` com a forma atual e copia de volta as linhas de `anexos` com `id_evento` (o `id_caso` vem do evento). Recusa se algum anexo de evento estiver numa pasta. Depois apaga essas linhas de `anexos`.
- **M1 `downgrade`:** recusa se houver anexo ou pasta de dono que não seja caso, ou pasta com `id_pasta_pai`, no padrão de `d4e6f8a0b2c3_pastas_caso.py:67`. Senão, desfaz os passos na ordem inversa e devolve as FKs com CASCADE.
- **Imagem:** depois de M1, a imagem antiga da API não funciona (as tabelas mudaram de nome). Voltar a imagem exige `downgrade` antes. Deploy à noite, migration e imagem juntas.
- Testar `upgrade`, `downgrade` e `upgrade` de novo numa cópia do banco de produção em MySQL 8.0.42 (o banco local de diagnóstico serve), além de `tests/database/test_multitenant_mysql.py`.

## 3. Backend

### Política por dono

Uma estrutura de dados por dono, num dicionário com cinco entradas. Sem
hierarquia de classes.

| Campo | Caso | Orientação | Processo | Evento (pergunta 1) | Atendido (pergunta 2) |
|---|---|---|---|---|---|
| Coluna | `id_caso` | `id_orientacao` | `id_processo` | `id_evento` | `id_atendido` |
| Categoria no volume | `casos` | `orientacoes` | `processos` | `eventos` | `atendidos` |
| Leitura | caso nas unidades visíveis | orientação nas unidades visíveis | `ProcessoService._visivel` | evento ativo de caso visível | atendido nas unidades visíveis |
| Envio | unidade ativa + `PAPEIS_ANEXAM` | idem | unidade ativa + `_visivel` + `PAPEIS_ANEXAM` | unidade ativa + `PAPEIS_ANEXAM` | unidade ativa + `PAPEIS_ANEXAM` |
| Gestão (renomear, mover, substituir, excluir qualquer) | `PAPEIS_GEREM_ANEXOS` | idem | idem | idem + quem criou o evento | idem |
| Autor renomeia e move o próprio | sim | sim | sim | sim | sim |
| `colab_proj` | só lê | só lê | só lê | só lê | só lê |
| Histórico | `HistoricoService.registrar` | — | — | — | — |
| Pastas virtuais na raiz | Eventos, Processos | — | — | — | — |

O tenant continua fora da política: vem do `RequestContext` pelo `escopo()` e
pelo `valores()` do repositório base (`repository.py:95-119`).

### Peças

- **`tables.py` e modelos:** `anexos` e `pastas_anexos`; `models/arquivo_caso.py` vira `Anexo` e `Pasta`, com os cinco ids opcionais e `id_pasta_pai`.
- **`AnexoRepository`:** o `ArquivoCasoRepository` com `do_dono(coluna, id, pasta)` no lugar de `find_by_caso_id`, e os métodos de pasta parametrizados pelo dono. Inclui a contagem agrupada `contar_por_dono(coluna, ids)` usada pela árvore.
- **`AnexoService(politica)`:** o bloco `caso_service.py:470-1097` movido para um arquivo próprio. `_caso_da_unidade_ativa` vira `politica.visivel(id)`, `CASO_CATEGORIA` vira `politica.categoria` e o histórico vira `politica.registrar`, quando houver. Validação de tipo e tamanho, nome sem repetição, zip e limpeza pós-commit vão junto, sem mudança de regra. `_completar` passa a buscar os autores com um único `IN`.
- **`EventoService`:** `_salvar_arquivos`, `delete_arquivo`, `get_evento_file_for_download` e `_carregar_arquivos` (`evento_service.py:198-357`) passam a chamar o `AnexoService` do evento. A extensão aceita já é a mesma lista (`evento_service.py:35-37`, `arquivos.ts:7-17`). `referencia_em_uso` deixa de existir: cada linha de `anexos` tem sua referência.
- **Rotas:** uma função que registra as rotas de arquivos e pastas num blueprint, a partir da política. Prefixos:
  - `/api/caso/<id>/arquivos…` e `/pastas…`: iguais às de hoje;
  - `/api/orientacao_juridica/<id>/…`, `/api/processos/<id>/…`, `/api/atendido/<id>/…` (prefixos de `controllers/__init__.py:29-46`);
  - `/api/evento/<id>/arquivos…` e `/pastas…`, blueprint novo. As rotas atuais de anexo de evento sob o caso (`caso_controller.py:395-425`) saem no mesmo PR em que o front muda. `/api/caso/<id>/anexos-eventos` também sai: o nó Eventos passa a vir da árvore.
  - `GET .../pastas` passa a devolver a árvore de pastas do dono (lista plana com `id_pasta_pai`); o front monta o caminho.

### Endpoint de árvore (atendido e caso)

`GET /api/atendido/<id>/arvore?no=<chave>&page=1&per_page=50`

Carrega **um nó por vez**. Cada chamada devolve os filhos virtuais daquele nó
com contadores. Os arquivos e pastas reais de um dono vêm das rotas genéricas
do dono, as mesmas da aba de cada tela. A árvore não duplica listagem de
arquivo.

| `no` | Filhos | Consulta |
|---|---|---|
| (vazio) | Documentos pessoais, Orientações, Casos, Processos sem caso | 4 contagens |
| `orientacoes` | orientações do atendido | `atendido_xOrientacaoJuridica` JOIN `orientacao_juridica`, `status = 1`, unidades visíveis |
| `casos` | casos do atendido | `casos_atendidos` JOIN `casos`, unidades visíveis |
| `caso:<id>` | Eventos, Processos (os arquivos do caso vêm de `/api/caso/<id>/arquivos`) | 2 contagens |
| `caso:<id>:eventos` | eventos ativos do caso | `eventos WHERE id_caso = ? AND status = 1` |
| `caso:<id>:processos` | processos do caso que o usuário vê | `processos WHERE id_caso = ?` + filtro de participante |
| `avulsos` | processos sem caso com o atendido como `representado` | `processo_partes` JOIN `partes` (`partes.id_atendido = ?`, `lado = 'representado'`) JOIN `processos` (`id_caso IS NULL`) + filtro de participante |

Regras:

- **Sem N+1:** cada nó é uma consulta para a lista (paginada) e uma consulta agrupada `SELECT id_<dono>, COUNT(*) FROM anexos WHERE id_<dono> IN (...) GROUP BY id_<dono>` para os contadores. Total fixo por nó, qualquer que seja o número de filhos.
- **Permissão por nó, no SQL:** o filtro de cada tipo de dono é o mesmo da política. Processo: `unidade_id IN visíveis AND (participante IS NULL OR id_caso IN _casos_do_participante(uid))` (`processo_repository.py:162-177`). Para `estag_direito` e `colab_ext`, isso esconde todos os processos sem caso, como já acontece na lista de processos. O que o usuário não vê não aparece nem nos contadores.
- **Paginação:** `PageParams` em todo nó de lista (`gestaolegal/common/`), padrão 50. Necessária no nó `avulsos` (até 206 processos para um atendido, na contagem local).
- **Resposta do nó:** `{ "no", "itens": [{ "chave", "tipo": "grupo"|"dono", "dono": {"tipo","id"}|null, "rotulo", "arquivos": n, "filhos": bool, "pode_enviar": bool }], "total", "page" }`. `pode_enviar` sai da política (papel + unidade ativa), para o front esconder o botão sem adivinhar.
- O próprio atendido é conferido antes, com `_exigir_atendido` (`atendido_controller.py:28-32`).
- **A aba do caso usa o mesmo mecanismo**: `GET /api/caso/<id>/arvore?no=…` devolve os nós Eventos e Processos e os filhos deles. A árvore do atendido reaproveita essa função no nó `caso:<id>`.

### Contrato

- Rotas do caso compatíveis: mesmos caminhos, verbos, códigos e campos. Mudança aditiva: arquivo e pasta ganham os ids dos outros donos e `id_pasta_pai`.
- Saem `/api/caso/<id>/anexos-eventos` e as rotas de anexo de evento sob o caso. O front muda no mesmo PR.
- `web/src/lib/types/caso.ts:49-80` (`ArquivoCaso`, `PastaCaso`, `AnexoEventoDoCaso`) vira `types/anexo.ts`, com `Anexo`, `Pasta` e `NoArvore`.

## 4. Frontend

- **Mover** `web/src/lib/components/casos/arquivos/` para `web/src/lib/components/arquivos/`. `arquivos.ts` e `preview-arquivo.svelte` não mudam.
- **Estado do navegador:** o `pasta: 'caso' | 'eventos' | number` (`navegador-arquivos.svelte:106-107`) vira um **caminho**, uma lista de segmentos, cada um de um destes tipos:
  - virtual (`{ tipo: 'no', chave, rotulo }`): lista os filhos vindos de `/arvore`;
  - dono (`{ tipo: 'dono', base: 'caso/12' | 'processos/8' | …, rotulo }`): lista a raiz real do dono;
  - pasta (`{ tipo: 'pasta', id, rotulo }`): lista uma pasta real do dono mais próximo no caminho.
- **Dono corrente** = o último segmento `dono` do caminho. Todas as ações (listar, enviar, renomear, mover, criar pasta, zip) usam a `base` dele. Em nó virtual sem dono (Casos, Orientações), não há envio nem criação de pasta.
- **Trilha de navegação** no topo: um botão por segmento, com reticências no meio no celular. O caminho vai para a URL (`?caminho=`), para voltar, recarregar e mandar link, como as abas já fazem (`casos/[id]/+page.svelte:48-49`).
- **Nós virtuais e reais na mesma lista:** pastas virtuais com ícone próprio e o contador de arquivos; pastas reais com o menu atual (renomear, mover, excluir). Só leitura onde `pode_enviar` é falso.
- **Fila de envio:** cada item guarda `base` e `id_pasta` do momento em que entrou na fila (hoje guarda só a pasta, `navegador-arquivos.svelte:86-88`, e a URL é fixa em `:406`). Trocar de pasta ou de dono durante o envio não desvia arquivo. O item mostra o destino ("Processo 0001234…/Petições").
- **Mover arquivo e pasta:** o seletor de destino mostra só as pastas do mesmo dono.
- **Formulário do evento** (`evento-dialog.svelte`, `anexos-evento.svelte`, `eventos/[eventoId]/editar/+page.svelte:71-95`): passa a enviar para `/api/evento/<id>/arquivos` depois de salvar o evento, com o mesmo `enviarComProgresso`, e a listar e excluir pelas rotas genéricas.
- **Abas:** extrair o `<nav>` de `casos/[id]/+page.svelte:373-400` para `lib/components/abas.svelte`. Orientação (`Orientação | Arquivos`), processo (`Processo | Arquivos`) e atendido (`Atendido | Arquivos`) usam `?aba=arquivos`. O conteúdo atual de cada tela entra inteiro na aba principal. O navegador fica montado fora do `{#if}` com `visivel`, para o envio não parar na troca de aba (padrão de `casos/[id]/+page.svelte:731-737`).
- **Papéis no front:** constantes espelhando o backend, como `CASO_PAPEIS_ANEXAM` (`types/caso.ts:85-87`). Na árvore valem os `pode_enviar` do servidor.

## 5. Volume

Layout sem mudança: `<PRIVATE_FILES_ROOT>/<tenant_id>/<categoria>/<ref>`.

| Dono | Categoria | Situação |
|---|---|---|
| Caso | `casos` | existe; nada se move |
| Evento | `eventos` | existe; nada se move (M2 só muda o banco) |
| Orientação | `orientacoes` | nova |
| Processo | `processos` | nova |
| Atendido | `atendidos` | nova; documentos pessoais (RG, comprovante, procuração) |

As três entram em `PRIVATE_FILE_CATEGORIES` (`config.py:123`). A categoria sai
do tipo de dono e o arquivo nunca troca de dono, então não é preciso coluna de
categoria. O CLAUDE.md lista as categorias (`casos`, `eventos` e `arquivos`) e
precisa ser atualizado no PR que cria as novas. `scripts/mover_arquivos_tenant.py`
trata só o layout anterior à multitenancy e não muda.

## 6. Fatiamento em PRs

Nenhum PR usa `[ci-local]`: todos tocam migration, permissão ou contrato da
API. Antes de cada push, `make verify`. Ordem: 1 → 2 → 3 → 4 → 5 → (6, 7) → 8.

| # | PR | Tamanho | Revisão humana | Testes |
|---|---|---|---|---|
| 1 | Extrair `AnexoService`, `AnexoRepository`, política e fábrica de rotas, só com o caso e as tabelas intactas | médio | `urole` (os decorators mudam de lugar) | `test_caso_pastas_api.py`, `test_caso_arquivo_permissoes_api.py` e `test_caso_arquivos_navegador_api.py` passam **sem edição**; teste novo: listar autores não faz uma consulta por autor |
| 2 | M1 + `tables.py` + modelos: renomear, cinco donos, pastas aninhadas no banco. Comportamento ainda só de caso, um nível | médio | migration, heads, rollback, `scripts/migrar_arquivos_privados.py:165`, contagem em `test_tenant_schema.py` | `test_multitenant_mysql.py` com CHECK, FKs de pasta e de pai e UNIQUE na raiz no MySQL real; upgrade, downgrade e upgrade na cópia local de produção; SQLite: inserir arquivo com pasta de outro dono falha |
| 3 | M2 + `EventoService` sobre o `AnexoService` + rotas `/api/evento/<id>/…` + formulário do evento + `scripts/preencher_tamanho_anexos.py` | grande | migration, contrato (rotas de evento saem), regra de quem exclui anexo de evento, deploy à noite com o script logo depois | `test_evento_api.py` adaptado às rotas novas (mesmas asserções de regra), migração de dados com linha herdada sem prefixo, indisponível e de evento inativo; script idempotente; Playwright existente do evento |
| 4 | Pastas aninhadas: criar, mover com ciclo e profundidade, excluir vazia recursiva; navegador com caminho e trilha no caso | médio | contrato (`pastas` com `id_pasta_pai`) | API: ciclo, profundidade 6 recusada, nome igual em pais diferentes aceito, igual no mesmo pai recusado, excluir com arquivo em neto recusado; `npm run check && npm run lint`; Playwright novo: criar subpasta, navegar pela trilha, enviar na subpasta |
| 5 | Árvore do caso: Eventos por evento e Processos por processo, com envio para o dono certo; fila com `base` por item; política, categoria e rotas de anexos de processo e testes de autorização/participante antecipados do PR 6 | médio | `urole` e participante no processo, contrato (`/arvore`) | API: estagiário não participante não vê o processo nem no contador; colab_proj sem `pode_enviar`; arquivo enviado no nó do processo fica com `id_processo`. Playwright novo: enviar dentro de Processos/<processo> e trocar de pasta durante o envio |
| 6 | Orientação: política, categoria e rotas; componente de abas e aba Arquivos nas telas de orientação e processo | médio | `urole`, unidade, tenant, contrato | por dono: quem anexa, quem gere, autor renomeia, outra unidade 404, outro tenant 404, participante no processo, avulso invisível ao estagiário, arquivo de um dono não sai pela rota de outro; Playwright novo nas duas telas |
| 7 | Atendido: política, categoria `atendidos`, aba Arquivos com Documentos pessoais | pequeno | `urole`, dados pessoais | os mesmos testes de política do PR 6, para o atendido |
| 8 | Árvore do atendido: endpoint `/arvore` com Orientações, Casos e Processos sem caso, paginação; navegador com nós do atendido | grande | `urole`, participante, unidade, dados pessoais, contrato | API: contagem fixa de consultas por nó (`sqlalchemy` event listener), paginação no nó `avulsos`, caso de outra unidade some, orientação inativa some, processo com `lado` nulo não aparece; Playwright novo: abrir caso dentro do atendido e enviar para o processo |
| — | Limite de 100 MB (depois da série) | pequeno | nginx e API juntos (#486) | testes de 413 atuais com o limite novo |

Deploys à noite: 2 e 3 obrigatoriamente (migration; a imagem antiga não roda
depois). Os PRs 2 e 3 podem ir no mesmo deploy, para não haver uma noite com
`anexos` renomeada e o evento ainda em `arquivosEvento`; não é necessário,
porque M1 não toca `arquivosEvento`.

## 7. Riscos e perguntas

### Riscos

- **CHECK com FK no MySQL 8.0.42.** Sem ação referencial funciona (precedente em `partes`), mas as FKs compostas de pasta e a coluna gerada nos UNIQUE não têm precedente no banco. Confirmar no PR 2 contra MySQL real, não só no SQLite.
- **Ciclos de pasta não são garantidos pelo banco**, só pelo service com trava. Um script que escreva direto em `pastas_anexos` pode criar um ciclo; a listagem do front precisa parar em 5 níveis para não entrar em laço.
- **A imagem antiga quebra depois de M1.** Rollback = `downgrade` + imagem anterior, nessa ordem.
- **Tamanho dos anexos de evento** depende do script rodar depois do deploy. Até lá a coluna fica nula (a tela já trata, como nos anexos antigos do caso).
- **Ids dos anexos de evento mudam** em M2. Nenhum texto guardado os cita, até onde vi; o histórico do caso não registra anexo de evento.
- **Regra de participante.** Se algum nó da árvore ou contador usar só a unidade, `estag_direito` e `colab_ext` veem a existência de processos que não podem abrir. Os testes dos PRs 5 e 8 cobrem os contadores também.
- **Processo vinculado a caso depois** (`processo_service.py:533-560`): os anexos continuam do processo e passam a aparecer dentro do caso, em Processos. Comportamento desejado, mas muda o que o estagiário vê ao ganhar o caso.
- **Dados pessoais.** Documentos do atendido ficam visíveis para todos que veem o atendido na unidade (pergunta 2).
- **Processos sem representado ou com lado nulo** (4 + 2 na contagem local) não aparecem em árvore nenhuma, só na aba do próprio processo.

### Perguntas para Roberto

1. **Evento.** Proposta: lê quem vê o caso; enviam `PAPEIS_ANEXAM`; gerem `PAPEIS_GEREM_ANEXOS`, quem criou o evento e o autor do anexo. Hoje qualquer autenticado anexa pelo formulário (`caso_controller.py:339-340`) e só o admin ou quem criou o evento remove anexo (`evento_service.py:294-300`). A proposta tira o envio do `colab_proj` e dá a gestão também a orientador e professor. Concorda?
2. **Atendido.** Proposta: lê quem vê o atendido (unidades visíveis, como a ficha, que já mostra CPF e endereço); enviam `PAPEIS_ANEXAM`; gerem `PAPEIS_GEREM_ANEXOS` e o autor. Hoje qualquer autenticado edita o cadastro (`atendido_controller.py:111-112`). Os documentos pessoais devem ficar restritos a menos papéis do que a ficha?
3. **Pastas aninhadas:** profundidade máxima de 5 níveis e exclusão recursiva só quando não há arquivo em nenhum nível. Serve?
4. **Pastas no evento.** O evento pode ter pastas (o modelo permite). Liberar na interface ou deixar o evento só com arquivos na raiz? Recomendo só raiz no começo.
5. **`eventos.arquivo`:** remover a coluna legada num PR depois da série, se a consulta 6 der 0 em produção?
6. **Processo com `lado` nulo:** revisar os vínculos pendentes antes do PR 8, para esses processos aparecerem na árvore?

### Confirmações recebidas durante a implementação (09/12/2026)

Roberto confirmou os papéis propostos para evento, a visibilidade dos documentos
pessoais como a ficha do atendido, a profundidade de cinco níveis, a exclusão
recursiva apenas sem arquivos e o evento somente com arquivos na raiz da interface.
Os processos com lado nulo não bloqueiam a série. A coluna `eventos.arquivo`
está vazia em produção segundo as contagens repassadas pelo coordenador; sua
remoção foi autorizada para depois, sem necessidade de incluí-la nestas oito fatias.

O MySQL 8.0.42 rejeitou o CHECK de pai diferente do próprio id com erro 3818,
por referenciar `AUTO_INCREMENT`. O coordenador autorizou remover apenas esse
CHECK, sem triggers: autorreferência e demais ciclos serão recusados no service,
com testes específicos. As FKs de dono, tenant, pasta e pai permanecem no banco.

### Ajuste de dependência aprovado em 09/12/2026

A política, a categoria `processos`, as rotas de anexos de processo e seus testes de autorização (inclusive participante) entram no PR 5, pois o envio na árvore depende dessas rotas. O PR 6 mantém orientação, componente de abas e as telas de orientação e processo. A série continua com oito PRs.
