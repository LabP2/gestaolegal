# Guia de contribuição

## Ambiente de desenvolvimento

Siga a [instalação no README](README.md#instalação) para configurar o `.env`
e iniciar a stack. Para usar os dados de demonstração, configure
`FLASK_ENV=development` ou `testing`; o seed e o reset recusam produção.

Após aplicar as migrations, execute:

```bash
make seed ARGS="--dry-run"
make seed
```

O comando usa `scripts/seed_database.py`. Ele cria uma conta por papel
(`admin@ufmg.br`, `prof@ufmg.br`, `orient@ufmg.br`, `estag_direito@ufmg.br`,
`colab_proj@ufmg.br` e `colab_ext@ufmg.br`, e as equivalentes em
`@npjdemo.br`), além do administrador da plataforma `plataforma@npjdemo.br`.
Todas usam a senha inicial `123456` (substituível por `SEED_PASSWORD`). Reexecutar preserva
as senhas e os registros existentes. O script `scripts/seed_local.py` é uma
alternativa via API, com contas próprias, para testar endpoints e uploads.

## Reset periódico da demo

Para restaurar uma demo descartável, use `scripts/reset_demo.sh` no host Docker.
Ele para a API, apaga e recria o banco, aplica migrations, roda o seed e inicia
a API. Configure `DEMO_DB_NAME` no `.env` com o mesmo nome de `DB_NAME` e
atualize a imagem da API para incluir os scripts antes da primeira execução.
O usuário MySQL precisa de permissões de `DROP` e `CREATE` nesse banco.

O agendamento a cada seis horas, as variáveis para a stack de QA e os requisitos
do host estão em [Reset automático do banco de demo](README.md#reset-automático-do-banco-de-demo).
O cron deve usar o caminho absoluto do script e um usuário com acesso ao Docker.
Não configure esse agendamento em bancos com dados que devam ser preservados.

Se o reset falhar após a parada, a API permanece parada. Corrija a causa e rode
novamente o script; não há rollback da exclusão do banco. Os anexos no volume
não são removidos, embora seus registros sejam apagados.

## Verificação das alterações

```bash
make verify   # o mesmo portão de testes do CI: uv run --locked --extra extra pytest tests/
make verify-djen        # durante o trabalho: lint/typecheck + testes só do módulo
make verify-alterados   # módulos do diff contra a master; cai no completo se tocar código compartilhado
uv run pytest tests/scripts/test_seed_database.py tests/scripts/test_reset_demo_database.py -q
cd web && npm run check && npm run lint
```

Os testes dos scripts verificam o seed em SQLite e simulam a orquestração do
reset, sem apagar um banco MySQL real. Alterações em migrations também exigem
conferir que há um único head (`uv run alembic -c migrations/alembic.ini heads`)
e validar a execução em um MySQL descartável antes de usar o reset na demo.

### Pular os testes no GitHub: `[ci-local]`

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
  (`test_multitenant_mysql`, `test_variacao_monitorada_mysql` e
  `test_endereco_triagem_mysql`) só rodam com `MULTITENANT_MYSQL_TEST`,
  `VARIACAO_MYSQL_TEST` e `ENDERECO_MYSQL_TEST` e um MySQL descartável, que o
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

## Relatar problemas

Oi, pessoal!

Siga as orientações abaixo para reportar os bugs encontrados no sistema ou sugerir melhorias.

## Instruções de Postagem

1. Pense bem. Ao escrever um relatório de um problema, tente se colocar na posição do desenvolvedor e se perguntar: "O que eu gostaria de saber para ser capaz de investigar e consertar esse problema?"
2. Exclusividade. Cada problema encontrado deve ser reportado em uma mensagem própria. Diferentes problemas, diferentes mensagens.
3. Título. Insira um título objetivo e claro: ao invés de "problema no cadastro de assistidos", experimente "não consigo cadastrar um assistido PJ como administrador";
4. Numeração. Inclua um passo a passo detalhado de como você chegou no erro, de preferência numerados.
5. Descrição. Descreva o (i) problema em si, (ii) o tipo de login utilizado (administrador, estagiário, etc.), (iii) o navegador utilizado, (iv) e tudo mais que for ajudar a quem for resolver o problema.
6. Imagens. Use e abuse de capturas de tela, legendas para elas, highlights na captura e etc.

Como postar um erro?

Cada erro deverá ser postados como uma Issue separada, para facilitar o acompanhamento:

![](https://user-images.githubusercontent.com/55855366/110985390-2dda5000-834b-11eb-82d3-d8061da082e7.png)

Depois de clicar em 'New Issue', basta preencher os campos seguindo as instruções acima.
![](https://user-images.githubusercontent.com/55855366/110985770-99bcb880-834b-11eb-9f63-75a9fdc1b366.png)
