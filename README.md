# Gestão Legal UFMG

<p align="center">
  <img src="docs/images/gestao-legal-capivara.png" alt="Gestão Legal — capivara advogada" width="560">
</p>

Sistema de Gestão de Assistências Judiciárias e Escritórios de Advocacia Modelo

---

## Sobre

Sistema desenvolvido pelo projeto de extensão da Faculdade de Direito da UFMG [Gestão Legal](https://gestaolegal.direito.ufmg.br/) para auxiliar o gerenciamento e funcionamento da [Divisão de Assistência Judiciária - DAJ](https://daj.direito.ufmg.br/).

O **Gestão Legal é uma iniciativa do LAB P² — Laboratório de Tecnologias Públicas para o Setor Público**, da Faculdade de Direito da UFMG.

O laboratório desenvolve e integra tecnologias livres e abertas para atender às necessidades das instituições públicas. Reúne estudantes, professores e servidores em projetos que articulam ensino, pesquisa, extensão e gestão, promovendo formação interdisciplinar, compartilhamento de soluções e autonomia tecnológica. [Conheça o LAB P²](https://labp2.direito.ufmg.br/o-projeto/).

<table>
  <tr>
    <td align="center"><a href="https://labp2.direito.ufmg.br/"><img src="docs/images/labp2.png" alt="LAB P²" width="220"></a></td>
    <td align="center"><a href="https://www.direito.ufmg.br/"><img src="docs/images/fdufmg.png" alt="Faculdade de Direito da UFMG" width="100"></a></td>
    <td align="center"><a href="https://ufmg.br/"><img src="docs/images/ufmg.png" alt="Universidade Federal de Minas Gerais" width="220"></a></td>
  </tr>
  <tr>
    <td align="center">LAB P²</td>
    <td align="center">Faculdade de Direito</td>
    <td align="center">UFMG</td>
  </tr>
</table>

### Funcionalidades

- Gestão de casos jurídicos e processos
- Cadastro e acompanhamento de clientes
- Controle de orientações jurídicas
- Gerenciamento de equipe (orientadores, estagiários, colaboradores)
- Ativação e desativação de usuários por interruptor, com confirmação e data de
  desligamento opcional
- Acompanhamento de eventos e prazos processuais
- Upload e gerenciamento de documentos
- Organização dos atendimentos por unidade, com a opção "Todas as unidades" para
  consultar de uma vez os dados de quem atua em mais de uma
- Escalas de plantão, fila de atendimento e registro de presença
- Monitoramento de publicações do DJEN por processo, parte e advogado, com
  vínculo aos processos e casos
- Dashboard de carga por estagiário, com casos em andamento e divisão por área
- Busca e filtro de casos por descrição, parte envolvida e estagiário responsável
- Indeferimento de casos em massa, com justificativa, para administrador e professor
- Etiquetas em processos, com cores, filtro na lista e gestão do catálogo por NPJ
- Número CNJ com máscara na digitação e na exibição
- Vários NPJs na mesma instalação, com dados isolados entre eles

O que entrou em cada versão está nas
[notas de versão](https://github.com/LabP2/gestaolegal/releases).

---

## Requisitos

- **Python 3.11+**
- **Docker** e **Docker Compose** (recomendado)
- **Node.js 24** (apenas para desenvolvimento do frontend, como nas imagens Docker)

---

## Instalação

### Desenvolvimento local

O repositório tem dois Composes independentes:

| Arquivo | Uso |
|---|---|
| `docker-compose.dev.yml` | Código local, hot reload, MySQL e Mailpit. |
| `docker-compose.yml` | Produção ou QA, com imagens publicadas no GHCR e volumes externos. |

Não é necessário criar `docker-compose.override.yml`. Se ainda existir um
antigo, arquive-o fora do checkout e use os comandos com `-f` abaixo; não
combine os dois arquivos. O Compose da fusão fica no
[repositório de fusão](https://github.com/gestaolegalufmg/gestaolegal-fusao).

```bash
git clone https://github.com/gestaolegalufmg/gestaolegal.git
cd gestaolegal
cp .env.example .env
# Edite credenciais e JWT_SECRET_KEY.
# Para executar seed pelo host, configure FLASK_ENV=development no .env.
make up
# Equivale a:
# docker compose -f docker-compose.dev.yml up -d --build
```

Frontend: <http://localhost:5001>; API: <http://localhost:5000>;
Mailpit: <http://localhost:8025>. As portas são configuradas por `WEB_PORT`,
`APP_PORT`, `DB_PORT` e `MAILPIT_UI_PORT`. Para manter o frontend em 5002,
use `WEB_PORT=5002 make up` e a mesma variável nos próximos comandos.
Numa instalação nova, as primeiras contas vêm de `make seed`. O antigo
`/setup-admin` saiu com o multitenant: o primeiro admin de cada NPJ é criado
pela administração da plataforma (`docs/plano-multitenant.md`, §6).

O desenvolvimento força o uso do Mailpit e monta os anexos em `./uploads`
(ou `DEV_UPLOADS_PATH`). O banco fica no volume `<projeto>_mysql_data`.
Para migrar de um ambiente antigo, confira os mounts existentes antes de
subir: se os anexos estavam em um volume nomeado, copie-os para a pasta de
desenvolvimento preservando os arquivos. O seed não roda automaticamente.

### Produção e QA

Ambos usam `docker-compose.yml`; mudam o `.env`, o projeto, os volumes e a
versão publicada. Defina `IMAGE_TAG` com uma tag ou SHA disponível **nas duas
imagens** (`gestaolegal-api` e `gestaolegal-web`). Não há build no servidor.

Para uma **instalação nova**, suba antes a [stack do antivírus](#antivírus-compartilhado),
que cria a rede `clamav_shared`, e crie os volumes externos cujos nomes foram
definidos no `.env` (`MYSQL_VOLUME_NAME`, `UPLOADS_VOLUME_NAME` e
`SECURITY_LOG_VOLUME_NAME`; com o profile `mail`, também `MAIL_DKIM_VOLUME_NAME`).
Com os nomes do `.env.example`:

```bash
docker volume create gestaolegal_mysql_data
docker volume create gestaolegal_uploads
docker volume create gestaolegal_security_logs
docker compose -f docker-compose.yml config --quiet
docker compose -f docker-compose.yml pull
docker compose -f docker-compose.yml up -d
```

Em instalação existente, use os volumes que já contêm os dados. Não crie
volumes vazios como substitutos. As portas são locais (`127.0.0.1`); o proxy
HTTPS, como o Caddy de glteste, fica no servidor.

QA pode habilitar `COMPOSE_PROFILES=mailpit,adminer`, com SMTP apontando para
`mailpit:1025`, sem SSL/TLS. Produção pode usar SMTP externo ou o profile
`mail` do Postfix; veja [E-mail](docs/email.md).

**Antes de substituir o Compose de glteste**, siga a transição de serviços e
volumes em [Implantação](docs/implantacao.md). Os serviços antigos se chamam
`qa_*`; os novos são `web`, `api`, `db`, `migrate`, `mailpit` e `adminer`.

---

## Administração da plataforma (vários NPJs)

Cada NPJ atendido pela instalação é um *tenant*, com usuários, unidades e dados
próprios. Quem cadastra os NPJs é o administrador da plataforma, uma conta
separada das contas de NPJ, com login em `/plataforma` (veja
`docs/plano-multitenant.md`, §6).

O primeiro administrador da plataforma é criado pela linha de comando; a senha
é pedida no terminal:

```bash
docker compose -f docker-compose.dev.yml run --rm api \
  flask --app 'gestaolegal:create_app()' plataforma criar-admin \
  --email voce@exemplo.br --nome "Seu Nome"
```

Em `/plataforma/novo`, criar um NPJ cria também a unidade inicial e o primeiro
admin do NPJ. A tela mostra um link de primeiro acesso, válido por 3 dias, para
ser repassado à pessoa; nenhum e-mail é enviado. Desativar um NPJ impede o
login dos usuários dele e encerra as sessões abertas. Não há exclusão.

---

## Dados de demonstração (seed)

Após aplicar as migrations, execute o seed direto no banco, sem precisar da API:

```bash
make seed ARGS="--dry-run"  # simula a carga e faz rollback
make seed                 # grava os dados dos dois NPJs de demonstração
make seed ARGS="--unidade BH"  # opcional: apenas uma unidade ativa da DAJ
make seed ARGS="--tenant npj-demo"  # opcional: apenas um NPJ (pode repetir)
```

O comando usa `uv` e lê `DB_HOST`, `DB_PORT` (padrão `3306`), `DB_NAME`,
`DB_USER` e `DB_PASSWORD` do ambiente ou do `.env` da pasta atual. Para executar
no host com MySQL no Docker, use `DB_HOST=127.0.0.1 make seed` e a porta publicada.
Para executar dentro do container, após `make up` (que aplica as migrations):

```bash
docker compose -f docker-compose.dev.yml exec api python scripts/seed_database.py --dry-run
docker compose -f docker-compose.dev.yml exec api python scripts/seed_database.py
```

O sistema é multitenant: cada NPJ é um tenant, e os dados de um não aparecem
para o outro. Sem `--tenant`, o seed semeia dois NPJs de demonstração:

| NPJ (slug) | Origem | Unidades | Contas |
|---|---|---|---|
| DAJ/UFMG (`daj-ufmg`) | tenant 1, criado pela migration | as ativas das migrations (BH, Nova Lima) | `admin@ufmg.br`, `prof@ufmg.br`, `orient@ufmg.br`, `estag_direito@ufmg.br`, `colab_proj@ufmg.br`, `colab_ext@ufmg.br` |
| NPJ de Demonstração (`npj-demo`) | criado pelo seed, se faltar | `Sede` (`SEDE`), criada pelo seed | `admin@npjdemo.br`, `prof@npjdemo.br`, `orient@npjdemo.br`, `estag_direito@npjdemo.br`, `colab_proj@npjdemo.br`, `colab_ext@npjdemo.br` |

Os nomes dos atendidos diferem entre os dois NPJs, para que um vazamento fique
visível na tela. `--unidade` sem `--tenant` semeia só a DAJ, como antes; com
`--tenant`, a sigla é procurada em cada NPJ informado. Só esses dois slugs são
aceitos: o seed nunca grava dados fictícios num NPJ real.

Em cada NPJ, o script `scripts/seed_database.py` cria seis usuários, um por
papel, compartilhados entre as unidades e, por unidade ativa, **20 atendidos (10 deles assistidos)**, dois casos com processos, três casos aguardando
deferimento (para o indeferimento em massa), quatro eventos,
duas orientações jurídicas, dois lembretes e uma escala com duas marcações.
Os dados são fictícios. Usuários e atendidos recebem CPFs sintéticos, distintos
e com dígitos verificadores válidos; isso não comprova inscrição real. Cada
processo tem número no formato CNJ, com o atendido do caso como parte ativa. O
número usa o segmento de Justiça `0`, que não existe, e por isso nunca é de um
processo real. A OAB fictícia do orientador (`990001/MG` na DAJ, `990002/MG` no
NPJ de demonstração) entra pausada. O seed não cria publicações, e a rotina do
DJEN não traz nada de verdade para esses dados.

O seed cria também o administrador da plataforma `plataforma@npjdemo.br`, que
entra em `/plataforma`. Os nomes e demais textos exibidos não contêm “Seed”.
Não são criados anexos nem enviados e-mails. As unidades da DAJ vêm das
migrations.

A senha inicial de todas as contas é `123456`, configurável por `SEED_PASSWORD`.
Cada NPJ pode ter senha própria, e o administrador da plataforma também:

| Variável | Contas afetadas |
|---|---|
| `SEED_PASSWORD` | todas, salvo as sobrepostas abaixo (padrão `123456`) |
| `SEED_PASSWORD_DAJ_UFMG` | contas `@ufmg.br` do NPJ `daj-ufmg` |
| `SEED_PASSWORD_NPJ_DEMO` | contas `@npjdemo.br` do NPJ `npj-demo` |
| `SEED_PLATAFORMA_PASSWORD` | administrador da plataforma (`plataforma@npjdemo.br`) |

O nome da variável de cada NPJ vem do slug, em maiúsculas e com `-` trocado
por `_`. Variável ausente ou vazia cai em `SEED_PASSWORD`; sem nenhuma delas,
todas as contas recebem a mesma senha, como antes. Cada senha precisa ter de 6
a 72 bytes em UTF-8; fora disso o seed não grava nada. As senhas só valem para
contas criadas na execução: reexecutar não troca a senha de conta existente.
Reexecutar reconhece os identificadores da versão antiga, remove seus rótulos
“Seed” e substitui CPFs zerados pelos sintéticos, preservando IDs, vínculos,
senhas e outros campos editados. Não é preciso apagar o banco. Datas de
novos registros são relativas à execução; reexecutar não renova a agenda.
Não altere os identificadores do seed (e-mails, descrições e nome da escala)
se quiser preservar a deduplicação. Execute apenas uma instância por vez.

A carga é transacional: uma falha desfaz todas as inserções daquela execução.
`--dry-run` também pode consumir valores de auto incremento no MySQL, embora
não persista registros. Use apenas em desenvolvimento/testes; a execução é
bloqueada com `FLASK_ENV=production`. O script não cria nem altera o schema.
O seed via API existente, `scripts/seed_local.py`, continua disponível para
cenários que precisam exercitar endpoints e uploads.


### Aviso de ambiente de demonstração

Com `DEMO_MODE=true` no `.env` da API, a tela de login e o topo do painel
mostram o aviso “Ambiente de demonstração: os dados são apagados todos os dias
à 0h. Não envie documentos nem dados reais.”. O front consulta a rota pública
`GET /api/ambiente`, que devolve só `{"demo": true|false}`; por isso a mesma
imagem serve à produção e à demo. Sem a variável (o padrão), nada aparece.

### DJEN fictício na demonstração

Com `DEMO_MODE=true`, o cliente do DJEN não acessa a rede: ele usa o
transporte de `gestaolegal/integrations/djen_demo.py`, que responde assim:

- processo com CNJ de demonstração (segmento de justiça 0, como os do seed):
  histórico fixo de publicações inventadas, até a sentença;
- OAB de demonstração (número iniciado por `9900`): publicações recentes de um
  processo não cadastrado, que caem em "Publicações sem caso";
- qualquer CNJ, OAB ou nome de parte real: resposta vazia, sem erro.

Nenhuma publicação verdadeira entra na demo, e as telas do DJEN mostram uma
nota dizendo isso. `flask --app 'gestaolegal:create_app()' djen semear-demo`
liga o DJEN do NPJ `npj-demo`, ativa a OAB do orientador e faz a primeira
captura. Sem `DEMO_MODE`, o comando sai sem fazer nada. O reset abaixo já o
executa depois do seed.

### Reset automático do banco de demo

`scripts/reset_demo.sh` para a API e os workers do DJEN ativos, **apaga e recria
o banco inteiro**, com todos os NPJs, aplica as migrations e executa `seed_database.py` nos dois NPJs
de demonstração. Em seguida roda `flask djen semear-demo` (veja acima); se
essa etapa falhar, a API sobe sem as publicações fictícias. Só voltam os workers
que estavam ativos; se o reset falhar, a lista fica em `.reset-demo.workers`
para a próxima execução. As contas e senhas voltam aos valores do seed a cada execução.

As senhas seguem as mesmas variáveis do seed (`SEED_PASSWORD`,
`SEED_PASSWORD_DAJ_UFMG`, `SEED_PASSWORD_NPJ_DEMO` e
`SEED_PLATAFORMA_PASSWORD`; ver [Dados de demonstração](#dados-de-demonstração-seed)).
Como o banco é recriado, todas as contas voltam às senhas configuradas. Defina-as
no `.env` da demo: o Compose repassa esse arquivo ao container do reset
(`env_file`). Uma senha fora de 6 a 72 bytes faz o `--check` falhar antes de
parar a API.

Antes de parar a API (`--check`) e de novo antes do `DROP`, o reset lê a tabela
`tenants` e **recusa** se houver NPJ com slug fora de `DEMO_TENANT_SLUGS`
(lista separada por vírgulas; padrão `daj-ufmg,npj-demo`). A lista só pode
ampliar o padrão, porque o reset recria esses dois NPJs. Um NPJ cadastrado na
demo por engano, ou um banco real apontado por erro, faz o reset parar sem
alterar nada. O usuário MySQL precisa de permissão para `DROP` e
`CREATE` no banco configurado.

Para usar o reset com o Compose de desenvolvimento, defina
`RESET_COMPOSE_FILE=docker-compose.dev.yml`; por padrão ele usa o Compose de
implantação. Nunca rode o reset sobre o acervo da fusão.

No `.env` exclusivo da demo, configure `FLASK_ENV=development` ou `testing` e
`DEMO_DB_NAME` com o mesmo valor de `DB_NAME`. Essa confirmação é obrigatória.
O script recusa ambientes de produção e bancos de sistema. Dentro do Docker,
`DB_PORT` deve ser a porta interna do MySQL (`3306`), mesmo que a porta publicada
no host seja outra.

Com a stack já iniciada e a imagem da API atualizada com os scripts, execute no
host (requer Bash, Docker Compose e `flock`):

```bash
/opt/gestaolegal/scripts/reset_demo.sh
```

Para agendar às 00h, 06h, 12h e 18h, no fuso do servidor, adicione ao `crontab`
de um usuário com acesso ao Docker e escrita no checkout/log:

```cron
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
0 */6 * * * /opt/gestaolegal/scripts/reset_demo.sh >> /opt/gestaolegal/reset-demo.log 2>&1
```

Ajuste o caminho ao checkout da demo. Para a stack de QA, cujo serviço se chama
`qa_backend`, use `RESET_API_SERVICE=qa_backend` antes do comando. Se o arquivo
Compose tiver outro nome, informe também `COMPOSE_FILE` com seu caminho absoluto.
O script usa o `.env` e o Compose do checkout, independentemente da pasta atual.

Há bloqueios contra resets simultâneos no host e no MySQL. A API fica indisponível
durante o reset; se ele falhar, permanece parada. Corrija a causa e execute o
script novamente. A exclusão do banco não tem rollback. Os arquivos de anexos
no volume permanecem no disco, mas seus registros no banco são apagados.
O script não instala o cron automaticamente.

## Rotina do DJEN

A integração com o DJEN (Comunica PJe, `docs/plano-djen.md`) captura as
publicações de OABs, nomes de partes e números CNJ cadastrados em **DJEN > Busca e monitoramento**.
O serviço `djen-worker` do Docker Compose executa todos os dias, no fuso
`America/Sao_Paulo`: 04h com `DJEN_JANELA_DIAS=7`, e 10h/16h com
`DJEN_JANELA_DIURNA_DIAS=3`. As janelas incluem hoje. Não instale também o
cron antigo de 8h/14h; remova-o ao adotar o worker.

São duas chaves: `DJEN_SYNC_ENABLED=true` no ambiente e `djen_ativo` no NPJ.
O padrão permanece desligado; publicar o código não autoriza ativar produção.
O worker recupera o último horário vencido ao reiniciar e as consultas recuperam
o período desde o último sucesso, com sobreposição. O banco impede rotinas
simultâneas no mesmo NPJ. `--max-processos` é mantido por compatibilidade,
mas a nova rotina percorre todos os itens ativos e todas as páginas.

OAB e processo consultam todos os tribunais na rotina; nomes usam os tribunais
cadastrados. Buscas manuais possuem filtros independentes. Processos ativos com
CNJ são incluídos automaticamente; pausas e remoções explícitas são preservadas.
Itens iguais de várias unidades compartilham a chamada, mantendo acesso para cada
unidade. A associação permanente do acervo não depende dos logs temporários.
Toda captura manual ou automática vincula a publicação ao processo ativo único
com o mesmo CNJ, inclusive em reconsultas. Se houver caso, gera evento sem
repeti-lo nas consultas seguintes. Classificações humanas e descartes anteriores
são preservados; publicações sem processo correspondente aguardam importação.

Logs por consulta ficam em `djen_consultas`, com resumo da execução em
`djen_sincronizacoes`. A aba **Logs de varredura** mostra andamento, resultados e
falhas. `DJEN_LOG_RETENCAO_DIAS=90` controla a limpeza diária. Publicações,
classificações e vínculos não expiram com os logs.

Execução manual (sem depender do agendador):

```bash
docker compose exec api flask --app 'gestaolegal:create_app()' djen sincronizar --tenant daj-ufmg
# Desenvolvimento:
docker compose -f docker-compose.dev.yml up -d --build djen-worker
```

---

## Modelos de documento

O menu **Documentos** e o botão **Gerar documento** das fichas de caso,
processo e atendido preenchem um modelo DOCX com os dados do cadastro
(docxtpl, em sandbox e com autoescape). O documento gerado é sempre anexado
ao registro de origem, na aba Arquivos, e o histórico do caso registra o tipo e
o sha256 do modelo usado. Editar um campo no formulário vale só para aquele
documento: o cadastro não muda.

Os modelos não ficam no repositório. Cada NPJ tem os seus no volume privado,
em `PRIVATE_FILES_ROOT/<tenant_id>/modelos/<tipo>.docx`, e um tipo só aparece
para o NPJ que tiver o arquivo instalado. O catálogo (tipos, campos e
variáveis) está em `gestaolegal/services/documentos/catalogo.py`.

### Instalar ou atualizar um modelo

No contêiner da API (precisa do volume e do ClamAV):

```bash
docker compose exec api uv run python scripts/instalar_modelo.py \
  --tenant <slug> --tipo procuracao /caminho/procuracao.docx --so-validar
docker compose exec api uv run python scripts/instalar_modelo.py \
  --tenant <slug> --tipo procuracao /caminho/procuracao.docx
```

O script recusa o arquivo se ele não for um DOCX válido, se tiver macro, se o
antivírus não o liberar, se pedir uma variável que o catálogo do tipo não
tem ou se não puder ser preenchido no sandbox. A versão anterior fica ao lado,
como `<tipo>.<sha256 curto>.anterior.docx`, e o script imprime o sha256 da
nova. `--so-validar` faz as mesmas checagens sem instalar.

Linguagem aceita nos modelos: variáveis, `{% if %}`, `{% for %}`, as tags do
docxtpl (`{%p %}`, `{%tr %}`...), métodos de texto como `.upper()`, os filtros
`capitalize`, `count`, `default`/`d`, `escape`/`e`, `first`, `int`, `join`,
`last`, `length`, `lower`, `replace`, `string`, `title`, `trim` e `upper`, e o
global `range`. Fica de fora o que desliga o escape (`safe`, `tojson`,
`xmlattr`, `{% autoescape false %}`); o modelo que usar é recusado. Abrir e
preencher rodam num processo filho com limite de 20 s, 15 s de CPU, 1 GiB de
memória e 50 MiB de saída, dois por processo da API (com os 4 workers do
gunicorn, até 8 na API); o modelo instalado tem até 10 MiB. O filho roda como
`nobody` quando a API roda como root, morre junto com o worker
(`PR_SET_PDEATHSIG`), tem prazo de relógio próprio e não pode criar processos;
pastas `gl-modelo-*` esquecidas por um worker morto, com mais de 10 minutos,
saem numa faxina que roda na primeira geração do processo e depois no máximo
uma vez por minuto. O XML que o modelo produz é conferido sem reparo
antes de o docxtpl reabri-lo com `recover=True`. Os limites estão em
`gestaolegal/services/documentos/render.py`.

### Variáveis por tipo

Texto fixo do NPJ (nome, rodapé, logos, lista de advogados) fica no próprio
DOCX. Datas chegam por extenso ("18 de dezembro de 2026"), CPF como
`000.000.000-00` e número de processo no padrão CNJ quando tiver 20 dígitos.
O número da OAB chega como `123.456`, venha do cadastro ou da digitação (número
digitado só com dígitos ganha a mesma máscara; com letra, como `12345-E`, passa
como veio), e a UF em variável própria: o modelo põe o espaço entre as duas, como
em `{{ uf_oab }} {{ num_oab }}`, para sair `MG 123.456`. Variável opcional não preenchida chega como texto vazio.
O local da assinatura vem sugerido pela cidade da unidade ativa (campo
"Cidade" na tela de unidades); sem ela, o navegador sugere o último local
usado. Quem gera pode trocar o texto antes de gerar.

**Procuração** (`procuracao`; sai de caso ou processo): `nome_assistido`,
`num_cpf`, `sigla_identidade`, `sigla_estado_identidade`, `num_rg`,
`nome_orientador`, `uf_oab_orientador`, `num_oab_orientador`,
`nome_estagiario`, `uf_oab_estagiario`, `num_oab_estagiario`, `tipo_acao`,
`num_acao` (opcional; o modelo escolhe o texto com `{%p if num_acao %}`),
`cidade_assinatura`, `data_assinatura`. O `procuracao.docx` do docsdaj
funciona sem ajuste.

**Declaração de hipossuficiência** (`declaracao_hipossuficiencia`; atendido ou
caso): `nome_assistido`, `num_cpf`, `sigla_identidade`, `num_rg`, `cidade`,
`data_assinatura`. Sem ajuste.

**Declaração de veracidade e responsabilidade** (`declaracao_veracidade`;
atendido, caso ou processo): `nome_assistido`, `num_cpf`, `sigla_identidade`,
`sigla_estado_identidade`, `num_rg`, `tipo_acao`, `num_caso`,
`cidade_assinatura`, `data_assinatura`. Sem ajuste.

**Declaração de ciência e responsabilidade trabalhista**
(`declaracao_ciencia_trabalhista`; atendido ou caso): `nome_assistido`,
`num_cpf`, `doc_identidade_assistido`, `num_identidade_assistido`, `num_caso`,
`cidade_assinatura`, `data_assinatura`. Sem ajuste.

**Declaração de comparecimento** (`declaracao_comparecimento`; atendido):
`nome_assistido`, `num_cpf`, `hora_inicial`, `hora_final` (`HH:MM`, sugeridas
pela última passagem do atendido na fila da unidade), `data_comparecimento`,
`cidade`, `data_assinatura`, `nome_colaborador`, `uf_oab`, `num_oab` (quem
gera). Ajuste no DOCX do docsdaj: trocar `{{ format_time(hora_inicial) }}` e
`{{ format_time(hora_final) }}` por `{{ hora_inicial }}` e `{{ hora_final }}`.
Pôr também um espaço em `OAB: {{ uf_oab }}{{ num_oab }}`, para sair `MG 123.456`.

**Substabelecimento** (`substabelecimento`; processo ou caso) e **Petição de
juntada de substabelecimento** (`peticao_juntada_substabelecimento`; processo
ou caso): `nome_patrono_atual`, `patrono_estadooab`, `patrono_numoab` (o
orientador do caso), `colaboradores` (lista; cada item tem `nome`, `uf_oab` e
`num_oab`, escolhidos entre as pessoas da unidade com OAB ou digitados),
`nome_assistido`, `num_cpf`, `tipo_acao`, `num_autos`; o substabelecimento
usa `cidade_assinatura` e `data_assinatura`, a petição usa `juizo_competente`
(sugerido pela vara do processo), `cidade` e `data`. Ajuste nos dois DOCX do
docsdaj: `colaborador.name.full()` vira `colaborador.nome`,
`colaborador.estadooab` vira `colaborador.uf_oab` e `colaborador.numoab` vira
`colaborador.num_oab`. Sem o ajuste, o script de instalação recusa o modelo.
Cada colaborador traz também `colaborador.oab`, já no formato `MG 123.456`
(UF, espaço, número); o mais simples é trocar `{{ colaborador.estadooab }}{{
colaborador.numoab }}` do docsdaj por `{{ colaborador.oab }}`. Sem isso, os dois
campos colados saem como `MG123.456`.

**Recibo de documentos** (`recibo_documentos`; atendido ou caso):
`nome_recebedor`, `num_cpf_recebedor`, `num_rg_recebedor` (quem gera),
`nome_entregador`, `num_cpf_entregador`, `num_rg_entregador` (o atendido),
`num_caso`, a lista de documentos, `cidade`, `data_assinatura`. A lista chega
como `doc_1` a `doc_10` e `decisao`, `decisao2`..`decisao9` (verdadeiro quando
há documento depois do k-ésimo), como os `{%p if %}` aninhados do docsdaj
esperam. Sem ajuste.

**Pedido de isenção de custas cartorárias** (`pedido_isencao_custas`;
atendido ou caso): `enderecamento_cartorio`, `nome_assistido`,
`num_cpf_assistido`, `sigla_identidade`, `sigla_estado_identidade`,
`num_rg_assistido`, `nacionalidade_assistido`, `estado_civil_assistido`,
`profissao_assistido`, `filiacao_assistido`, endereço (`logradouro`,
`num_residencial`, `complemento`, `bairro`, `cidade`, `sigla_estado`, `cep`),
`telefone_assistido`, `telefone_assistido2`, `email_assistido`, a lista de
documentos (como no recibo) e `data`. Ajuste no DOCX do docsdaj: corrigir a
grafia de `estado_civil_assitido` e `email_assitido` para
`estado_civil_assistido` e `email_assistido`.

**Requerimento de desarquivamento** (`requerimento_desarquivamento`; caso):
identificação completa, endereço com `cidade_assistido`, `num_caso`,
`razoes_desarquivamento`, `data_arquivamento`, `motivos_arquivamento`,
`num_acao` e `decisao` (verdadeiro quando há número de processo),
`cidade_assinatura`, `data_assinatura`. Sem ajuste.

Pontos a ajustar nos DOCX do docsdaj, vistos no ensaio de 18/12/2026 com os
modelos abertos no LibreOffice Writer (o código não muda nada disso):

- **Substabelecimento** e **Petição de juntada de substabelecimento**: a UF e o
  número da OAB de cada substabelecido saem colados (`MG234.567`), porque o
  DOCX junta os dois campos sem espaço. Trocar
  `{{ colaborador.uf_oab }}{{ colaborador.num_oab }}` (no original do docsdaj,
  `{{ colaborador.estadooab.upper() }}{{ colaborador.numoab }}`) por
  `{{ colaborador.oab }}`, que já vem como `MG 234.567`, ou pôr um espaço entre
  os dois campos. Nos dois modelos.
- **Procuração**: com a OAB do estagiário em branco (é opcional), o texto fixo
  do modelo deixa `OAB -E` solto. Envolver o trecho em
  `{% if num_oab_estagiario %}…{% endif %}`.
- **Recibo de documentos**: com 10 itens, a segunda página sai só com cabeçalho
  e rodapé. Rever as quebras e o espaçamento depois da lista.
- **Pedido de isenção de custas**: com 3 itens na lista, a linha do RG da
  assinatura vai sozinha para a segunda página. Manter o bloco da assinatura
  junto (propriedade "manter com o próximo" nos parágrafos).

A `declaracao-de-ciencia-e-comparecimento.yml` do docsdaj aponta para um DOCX
que não existe e ficou fora do catálogo; o DOCX
`declaracao-de-veracidade-...-e-de-comparecimento.docx` não tem entrevista e
também ficou fora.

## Antivírus compartilhado

Em produção/QA, suba a [stack independente antivirus](deploy/antivirus/README.md)
antes do Gestão Legal. Ela mantém o scanner, a base e a rede `clamav_shared`;
deploys das aplicações não reiniciam o antivírus. Desenvolvimento continua com
`make up` em um comando.

## Releases

O número é `3.5.<PR>`: o último termo é o número do PR de versão, que é o último
a entrar antes da release.

1. Abra o PR de versão e use o número dele em `web/package.json` (fonte da página
   Sobre), `web/package-lock.json`, `pyproject.toml`, `uv.lock` e no texto
   esperado em `tests/browser/frontend.spec.cjs`.
2. Com o CI verde, faça o merge no `master` e espere o CI do `master`.
   Como commits com `[ci-local]` pulam a suíte no GitHub, rode-a inteira sobre
   a master antes de cada deploy: `gh workflow run build_image.yml --ref master`
   e espere o verde (`gh run watch`). Ver CLAUDE.md, "CI e `[ci-local]`".
   Essa execução cobre o pytest inteiro e o Playwright inteiro (jobs `test` e
   `frontend`). Não cobre os testes MySQL de `tests/database/`, que exigem as
   variáveis `*_MYSQL_TEST` e saem como *skipped*. Os alvos `make verify-<módulo>` e
   `make verify-alterados` são para o dia a dia (ver CLAUDE.md, "Verificação").
3. Crie a release `v3.5.<PR>` no commit desse merge, com as mudanças desde a
   release anterior e, se houver, as migrations e os cuidados para atualizar.
4. Confira as imagens `3.5.<PR>` da API e do front no GHCR.

As notas de cada versão ficam na página de
[Releases](https://github.com/LabP2/gestaolegal/releases) do GitHub.

O push no `master` publica `latest` e o SHA curto. A tag `v*` publica a imagem
com o número dela e não altera `latest`. Nenhum dos dois faz deploy em servidor.

---

## Documentação

- 📖 [Wiki do Projeto](https://github.com/gestaolegalufmg/gestaolegal/wiki) - Documentação completa
- 🏗️ [Arquitetura](https://github.com/gestaolegalufmg/gestaolegal/wiki/Arquitetura) - Detalhes técnicos e stack
- 🔧 [Guia de Contribuição](CONTRIBUTING.md) - Como contribuir
- [Notas de versão](https://github.com/LabP2/gestaolegal/releases) - O que mudou em cada release
- [Problemas conhecidos](docs/known_issues.md) - Limitações atuais e correções já entregues
- 🐛 [Reportar Issues](https://github.com/gestaolegalufmg/gestaolegal/issues) - Bugs e melhorias

---

## Contribuindo

Contribuições são bem-vindas! Por favor:

1. Leia o [guia de contribuição](CONTRIBUTING.md)
2. Crie uma branch para sua feature
3. Faça commit das mudanças
4. Abra um Pull Request

---

## Licença

Este projeto está licenciado sob os termos especificados no arquivo [LICENSE](LICENSE).

Componentes de terceiros com aviso próprio (docxtpl, LGPL-2.1-only; fontes): [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

---

## Suporte

- **Issues:** [GitHub Issues](https://github.com/gestaolegalufmg/gestaolegal/issues)
- **Wiki:** [Documentação](https://github.com/gestaolegalufmg/gestaolegal/wiki)
- **Site:** [gestaolegal.direito.ufmg.br](https://gestaolegal.direito.ufmg.br/)

---

**Status:** Em desenvolvimento ativo — versão 3.0

Uma iniciativa do [LAB P²](https://labp2.direito.ufmg.br/), da [Faculdade de Direito da UFMG](https://www.direito.ufmg.br/).
