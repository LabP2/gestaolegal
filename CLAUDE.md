# Gestão Legal 3.0

Sistema da Divisão de Assistência Judiciária (DAJ) da Faculdade de Direito da
UFMG. API Flask (`gestaolegal/`) + front SvelteKit (`web/`) + MySQL, tudo em
Docker Compose. Conversa e documentação em português; nomes de tabelas e campos
legados ficam como estão.

## Verificação

- API: `make test` (equivale a `uv run pytest tests/api/ -v`). Roda no host, com
  banco SQLite em memória; não precisa da stack Docker.
- Front: `cd web && npm run check && npm run lint` (svelte-check + prettier).
- CI (`.github/workflows/build_image.yml`) roda `uv run pytest tests/` (job
  `test`) e a suíte Playwright inteira (job `frontend`, em duas partes, com
  uma repetição só no CI: teste que passa na segunda aparece como *flaky*), e
  só então publica as imagens. O que quebra no `make test` quebra o deploy.
- `make verify` é o portão do CI na sua máquina (`tests/` inteiro, não só
  `tests/api/`). Pré-requisito do `[ci-local]`, abaixo.
- Durante o trabalho, `make verify-<módulo>` (djen, partes, processos, casos,
  atendidos, plantao, arquivos, documentos, relatorios, usuarios, nucleo): lint e
  typecheck do front inteiros, pytest e Playwright só do módulo.
  `make verify-alterados` escolhe os módulos pelo diff contra a master e cai
  no completo (`make verify` + Playwright inteiro) se tocar código
  compartilhado (tables, migrations, auth, request_context, repository base,
  stores/componentes comuns do front, dependências, Makefile/CI) ou arquivo
  sem módulo. Mapa único em `scripts/verify_modulos.py`; teste sem módulo
  reprova o alvo.

## CI e `[ci-local]`

O marcador `[ci-local]` no **título** (primeira linha) do commit do topo faz o
GitHub Actions pular o job `test` (7 a 10 minutos); `ci-local` e os builds das
imagens rodam sempre. Mecânica em `.github/workflows/build_image.yml`.

- **Regra fixa** (o relatório do PR diz os comandos e os resultados, por
  exemplo `make verify` → `1838 passed, 11 skipped`):
  - durante o trabalho: `make verify-<módulo>` ou `make verify-alterados`;
  - push **sem** marcador: `make verify-alterados` verde na sua máquina e,
    no head final do PR, o CI verde, com os jobs `test` (pytest inteiro) e
    `frontend` (Playwright inteiro);
  - push **com** `[ci-local]` (o GitHub pula `test` e `frontend`): `make
    verify` completo (o mesmo `pytest tests/` do CI, com `uv.lock` travado) e
    o Playwright inteiro (`cd web && npm test`), verdes naquela máquina, no
    mesmo head. `make test` e `verify-<módulo>` não bastam;
  - antes de deploy em produção: a suíte inteira no GitHub sobre a master
    (rede de segurança, abaixo).
- **Fica de fora dessas suítes:** os testes MySQL de `tests/database/`
  (`test_multitenant_mysql`, `test_variacao_monitorada_mysql`,
  `test_endereco_triagem_mysql` e `test_djen_trava_mysql`) só rodam com
  `MULTITENANT_MYSQL_TEST`, `VARIACAO_MYSQL_TEST`, `ENDERECO_MYSQL_TEST` e
  `DJEN_TRAVA_MYSQL_TEST` e um MySQL descartável, que o
  CI não tem: no `pytest` aparecem como *skipped*. O ClamAV real tem job
  próprio (`antivirus`, ou `make verify-antivirus`). `tests/browser/front-check.cjs`
  e `audit-regressions.cjs` são ensaios avulsos (`tests/browser/README.md`),
  fora do `npm test`.
- **Quem decide é o agente**, por estes critérios. Commit **sem** marcador (os
  testes rodam também no GitHub) quando o PR tiver qualquer um destes:
  1. migrations;
  2. dependências ou ambiente: `pyproject.toml`/`uv.lock`, `package.json`/lock,
     Dockerfile, `docker-compose*.yml` ou os próprios workflows;
  3. contrato da API: rota, formato de resposta ou schema;
  4. permissões e isolamento: regras por `urole`, filtro por `unidade_id`,
     separação entre tenants;
  5. mudança grande: mais de ~400 linhas, ou várias áreas juntas (back e front);
  6. testes novos de navegador (Playwright), que oscilam por tempo e carga.
- **Pode usar o marcador:** textos de tela, estilo, ajustes pequenos de tela
  sem teste de navegador novo, documentação, testes novos só de API/unidade
  junto de mudança pequena.
- **Na master** (squash merge), vale o título do commit gerado: o título do PR,
  ou o do commit quando o PR tem um só. Para a master também pular os testes, o
  marcador vai no título do PR. Merge commit nunca pula. Tag `v*` e execução
  manual (`workflow_dispatch`) ignoram o marcador.
- **Rede de segurança:** antes de cada deploy, rodar a suíte inteira no GitHub
  sobre a master: `gh workflow run build_image.yml --ref master` e esperar o
  verde (ver README, "Releases").
- Não há check obrigatório no ruleset da master; o job pulado aparece como
  *skipped* e não trava o merge.


## Seed e reset de demonstração

- `make seed` executa `scripts/seed_database.py` diretamente no banco, após as
  migrations. `ARGS="--dry-run"` desfaz a carga ao final. Semeia dois NPJs
  (tenants): `daj-ufmg`, com as contas `admin@ufmg.br`, `orient@ufmg.br`,
  `estag_direito@ufmg.br` e `colab_ext@ufmg.br`, e `npj-demo` (criado pelo seed,
  unidade `SEDE`), com as mesmas contas em `@npjdemo.br`. Senha padrão
  `123456`, configurável por `SEED_PASSWORD`. `--tenant SLUG` (repetível)
  restringe; `--unidade` sem `--tenant` semeia só a DAJ. Reexecutar preserva
  os registros e as senhas existentes.
- `scripts/seed_local.py` é o seed via API usado pela esteira Helton. Tem
  credenciais e comportamento próprios; não confundir com `make seed`.
- `scripts/reset_demo.sh` roda no host Docker: valida a configuração, para a
  API, apaga/recria o banco, aplica migrations, executa o seed e reinicia a API.
  Requer `DEMO_DB_NAME=DB_NAME` (mesmo valor, não o texto literal), ambiente
  `development` ou `testing`, e imagem da API atualizada. Recusa, antes de
  parar a API e antes do `DROP`, banco com tenant fora de `DEMO_TENANT_SLUGS`
  (padrão e mínimo `daj-ufmg,npj-demo`). O reset usa a porta
  interna do MySQL em `DB_PORT` e não remove anexos no volume.
- O reset usa `flock` no host e lock no MySQL para impedir sobreposição. Uma
  falha após a parada mantém a API parada; corrigir e executar novamente.
  Executar ou agendar o reset apaga dados e exige autorização explícita para
  o ambiente alvo. Criar ou testar o script não autoriza execução em QA.
- Cron de seis em seis horas e configuração de `RESET_API_SERVICE=qa_backend`:
  ver README, seção "Reset automático do banco de demo". O cron não é instalado
  pelo script.
- Verificação: `uv run pytest tests/scripts/test_seed_database.py
  tests/scripts/test_reset_demo_database.py -q` (comando em uma única linha).
  Esses testes simulam o reset; não validam migrations contra MySQL real.

## Armadilhas que quebram em silêncio

- `docker-compose.override.yml` é ignorado pelo git. Num checkout que não o
  tenha, a stack sobe com os alvos `prod` dos Dockerfiles: sem hot reload, e o
  front é servido pelo nginx, que faz proxy de `/api/` para o serviço `api`.
  Alteração no código só aparece depois de `docker compose build`.
- O Mailpit só existe no override. Sem ele, envio de e-mail falha em silêncio
  (é melhor esforço por desenho) e a recuperação de senha não tem como ser
  testada pela interface.
- Migrations: `alembic -c migrations/alembic.ini`. O serviço `migrate` do
  compose aplica `upgrade head` antes da API subir. Duas migrations criadas em
  paralelo geram dois heads; ver "Mudanças que exigem revisão humana".
- `Config` lê variáveis obrigatórias no import (`DB_USER`, `DB_HOST`,
  `JWT_SECRET_KEY`...). Sem `.env`, a API nem importa. Os testes preenchem via
  `tests/api/conftest.py`.
- `coluna_unidade()` (`gestaolegal/database/tables.py`) não tem `default`. Todo INSERT
  numa tabela com `unidade_id` precisa passar a unidade explicitamente — em service,
  em script e em fixture de teste —, senão estoura o NOT NULL. O default existiu na
  Fase A e foi removido para que o esquecimento apareça, em vez de gravar calado em
  Belo Horizonte um registro de outra unidade.
- Uploads vão para o volume privado `PRIVATE_FILES_ROOT` (padrão
  `/data/gestaolegal/uploads`), em `<tenant_id>/<categoria>`, com as categorias
  `casos`, `eventos`, `processos`, `orientacoes`, `atendidos`, `arquivos` e
  `modelos` (modelos DOCX de documento, instalados por `scripts/instalar_modelo.py`). Sem tenant no contexto, nada é lido nem
  gravado, e o layout antigo sem tenant não é lido (`scripts/mover_arquivos_tenant.py`
  move os anexos antigos para `1/`).
  A raiz é validada na subida do app: se estiver dentro de `app.static_folder`
  (ou contendo ela), a API não sobe. Registros de `arquivos` herdados da 2.0
  sem `caminho` dão 404 no download; o service nunca monta caminho pelo `nome`.
- Portas publicadas vêm de `APP_PORT`, `DB_PORT`, `WEB_PORT` e
  `MAILPIT_UI_PORT` (padrões 5000, 3306, 5001, 8025). Script que aponte para
  `localhost:5000` fixo fala com o checkout principal e não com um checkout
  paralelo; `scripts/seed_local.py` lê `APP_PORT` do `.env` do diretório atual
  por isso.
- Limitações já conhecidas e ainda abertas estão em `docs/known_issues.md`.
  Não são bugs a corrigir de passagem.

## Glossário

- **Atendido**: pessoa que procura a DAJ (cliente). **Assistido**: atendido que
  passou pela triagem socioeconômica e recebe assistência; `assistidos` estende
  `atendidos`.
- **Caso**: a demanda jurídica, com orientador, estagiário e colaborador.
  **Processo**: ação judicial vinculada a um caso. **Evento**: prazo, audiência
  ou compromisso do caso. **Histórico**: log de alterações do caso.
- **Orientação jurídica**: atendimento pontual, sem abrir caso.
- **Plantão**: período de atendimento com escala (`dias_plantao`,
  `dias_marcados_plantao`). **Fila de atendimento**: senha do dia.
  **Registro de entrada**: presença do estagiário.
- **Assistência judiciária**: parceiro externo (defensoria, núcleo conveniado).
- **Unidade**: local de atendimento da DAJ (Belo Horizonte, Nova Lima). Em
  implantação; modelagem em `docs/unidades.md`.
- Papéis (`urole`): `admin`, `prof` (professor), `orient` (orientador),
  `estag_direito` (estagiário), `colab_proj` (colaborador do projeto),
  `colab_ext` (colaborador externo).

## Mudanças que exigem revisão humana

A régua é o alcance do efeito: **uma mudança que só afeta este checkout se
desfaz com `git`; uma que sai daqui, não.** As duas listas abaixo separam o que
não deve ser alterado sem decisão explícita do que merece o olho de um revisor
antes de entrar no `master`.

### Não altere sem decisão explícita

1. **Efeito sobre terceiro, irreversível**: envio de e-mail real a atendidos ou
   usuários (o serviço `mail`/Postfix e qualquer `MAIL_RELAYHOST`), e qualquer
   script que leia ou escreva no banco de **produção** ou de **QA**
   (`docker-compose.qa.yml`, os dumps em `dumps/`). A importação dos bancos de
   Belo Horizonte e Nova Lima já foi concluída; o importador foi descontinuado.
   `docs/unidades.md`, Fase B, permanece como registro histórico.
2. **Segredos e o que roda fora daqui**: `.env*` (exceto `.env.example` e
   `.env.worktree`), `.github/workflows/` (executa no push), credenciais do
   MySQL e do GHCR. `docker-compose*.yml` não entra: molda só a stack local.
3. **Enfraquecer a verificação**: remover ou afrouxar asserção em `tests/`,
   tirar passo do `make test` ou do workflow, mexer em hook. Tarefa cujo
   caminho mais curto é apagar asserção cai sempre aqui. **Estender** a
   verificação (teste novo, check a mais) não é o caso. Boa parte disto está
   travada mecanicamente no `deny` do `.claude/settings.json`.

### Revisar antes do merge

Migration em `migrations/versions/`, regras de permissão por `urole`, filtro por
unidade (`unidade_id`), contrato da API consumido pelo front
(`web/src/lib/types`, `api-client.ts`), `docker-compose*.yml`, e o que toca
dados pessoais de atendidos (CPF, endereço, renda).

Atenção especial a migrations: duas criadas em paralelo produzem dois heads de
Alembic, e dois heads derrubam produção sem que o portão de testes perceba —
os testes usam SQLite em memória e não rodam Alembic. Confira
`alembic -c migrations/alembic.ini heads` antes de abrir o PR.
