# Antivírus compartilhado

Stack independente, projeto **antivirus**, serviço/host **clamd**, porta **3310**,
protocolo **INSTREAM**, limite **100M**. Gestão Legal, Publica, PPGM e Ulysses
podem consumir o mesmo daemon. Deploys das aplicações não atualizam nem reiniciam
o scanner. Este PR não executa deploy: mudanças no servidor devem ocorrer à
noite, após confirmação de Roberto.

## Subir e operar

Execute da raiz deste repositório. Use sempre `-p antivirus` para impedir que
`COMPOSE_PROJECT_NAME` de uma aplicação substitua o nome fixado no arquivo.
Mantenha uma cópia operacional estável do repositório para esta stack, separada
dos checkouts de deploy das aplicações (inclusive os configs em `docker/clamav`).

```sh
docker compose -p antivirus -f deploy/antivirus/compose.yml config --quiet
docker compose -p antivirus -f deploy/antivirus/compose.yml pull
docker compose -p antivirus -f deploy/antivirus/compose.yml up -d --wait --wait-timeout 900
docker compose -p antivirus -f deploy/antivirus/compose.yml ps
docker compose -p antivirus -f deploy/antivirus/compose.yml logs -f --tail 100 clamd
```

A stack cria e mantém `antivirus_clamav_db` e a rede interna `clamav_shared`.
Não use `down -v`: apaga a base persistida. Não faça `down` nas rotinas de deploy
das aplicações. A primeira inicialização pode demorar vários minutos; aguarde
saúde antes de subir os clientes. Healthcheck não reinicia automaticamente um
daemon unhealthy. Reiniciar ou atualizar esta stack afeta todos os consumidores.

O scanner participa também de `antivirus_default`, rede exclusiva com saída
para DNS/HTTPS e `database.clamav.net`. FreshClam verifica assinaturas 12 vezes
por dia e notifica o clamd. Não há porta publicada no host. Os clientes entram
somente na rede interna compartilhada, nunca na rede de saída do scanner.
O protocolo não oferece autenticação: conecte apenas serviços confiáveis à rede.
Nenhum volume de documentos ou Docker socket é compartilhado com o scanner.

## Atualizar a imagem e dimensionar

A imagem oficial tem versão e digest fixados no Compose. Atualize ambos por PR,
confira também as referências em `docker-compose.dev.yml`,
`docker-compose.clamav-test.yml` e `tests/config/test_compose.py`, rode
`make verify` e `make verify-antivirus` e espere o CI. Na janela aprovada,
execute `pull` e `up -d --wait` acima. Isso recria o scanner e causa uma breve
indisponibilidade para todos os sistemas; preserve o volume e o digest anterior
para rollback. Atualização automática das assinaturas pelo FreshClam não exige
atualização da imagem nem deploy das aplicações.

`docker/clamav/clamd.conf` define `MaxThreads 4` e `MaxQueue 8`. Cada aplicação
deve limitar sua concorrência e recusar upload em caso de falha ou saturação.
`StreamMaxLength` e `MaxFileSize` ficam em **100M**; os comentários no config
indicam onde mudar se outro consumidor aceitar arquivos maiores. Revisar também
`MaxScanSize`, timeouts e limites dos clientes antes de aumentar.

`ConcurrentDatabaseReload yes` preserva o comportamento padrão: scans continuam
com a base antiga enquanto a nova carrega, sem parar as verificações. O pico de
RAM da base é aproximadamente **2x** durante a recarga, além dos scans em curso.
O container tem limite de 4 GiB e reserva de 3 GiB; medir `docker stats` e logs
sob carga conjunta e durante reload antes de ampliar concorrência. Reserva não
é memória garantida e 4 GiB não é garantia de capacidade para qualquer carga.

## Conectar outro sistema

No Compose de Publica, PPGM ou Ulysses, por exemplo:

```yaml
services:
  api:
    # imagem, volumes e demais opções do sistema
    environment:
      CLAMAV_HOST: ${CLAMAV_HOST:-clamd}
      CLAMAV_PORT: ${CLAMAV_PORT:-3310}
    networks: [default, antivirus]
networks:
  antivirus:
    external: true
    name: clamav_shared
```

Use TCP `clamd:3310` com INSTREAM (comando `zINSTREAM` terminado em NUL,
blocos com tamanho uint32 big-endian, bloco de tamanho zero para terminar).
Envie os bytes; não envie caminhos locais de arquivos. Só persista após resposta
limpa; falha de DNS/conexão, timeout, limite, saturação ou resposta inválida devem
recusar o upload. O Gestão Legal já mantém esse comportamento fail-closed.
Não adicione `depends_on: clamd` ao cliente: o serviço pertence a outro projeto.

## Ordem de deploy e migração

1. Na janela aprovada, guarde os Composes e digests atuais. Identifique o volume
   real pelo mount `/var/lib/clamav` no container antigo: pode ser
   `gestaolegal_clamav_db`, o valor de `CLAMAV_VOLUME_NAME` ou um volume prefixado
   pelo projeto. Não suponha o nome e não remova a origem.
2. Ainda usando o Compose **antigo** e seu nome de projeto original, execute
   `docker compose -p PROJETO_ANTIGO -f COMPOSE_ANTIGO stop clamd` e depois
   `docker compose -p PROJETO_ANTIGO -f COMPOSE_ANTIGO rm -f clamd`.
   Isso evita FreshClam escrevendo durante a cópia e deixa de manter um scanner
   órfão. Não use `down -v`. Uploads ficam recusados nessa transição.
3. Se quiser preservar a base existente, com o scanner antigo parado e o novo
   ainda sem iniciar, prepare o destino e copie (substitua `VOLUME_ANTIGO`):

   ```sh
   docker compose -p antivirus -f deploy/antivirus/compose.yml pull
   docker compose -p antivirus -f deploy/antivirus/compose.yml create clamd
   docker run --rm --network none --user 0 --entrypoint sh \
     -v VOLUME_ANTIGO:/origem:ro -v antivirus_clamav_db:/destino \
     clamav/clamav:1.5.5@sha256:cc5dfc094ba3afcec914ce00a860e9263d24ac6625131fc69c943cdd2bae5f56 \
     -c 'cp -a /origem/. /destino/'
   ```

   Use um destino novo nessa primeira migração; não sobrescreva uma base já
   compartilhada em uso. A cópia preserva proprietário/permissões. Alternativa:
   sem copiar, o volume novo recebe as assinaturas da imagem e o FreshClam as
   atualiza. A base de assinaturas não contém os documentos dos usuários.
4. Suba a stack antivirus pelos comandos acima e aguarde healthy. Depois instale
   o novo Compose do Gestão Legal e execute seu deploy normal. O `.env` aceita
   `CLAMAV_HOST=clamd` e `CLAMAV_PORT=3310`; retire `CLAMAV_VOLUME_NAME`, que deixou
   de pertencer à aplicação. Conecte os demais consumidores à mesma rede.
5. Verifique status autenticado do antivírus e upload sintético limpo em cada
   sistema. Scanner indisponível deve recusar uploads; consultas continuam.
   Se a rede ainda não existir, o Compose do cliente falhará ao subir: crie-a
   pela stack antivirus, nunca manualmente como rede pública.

Rollback da aplicação: antes de restaurar o Compose antigo, prepare uma cópia
sem o serviço/volume `clamd` e seu `depends_on`, mantendo a rede externa e o host
acima. Não recrie um segundo `clamd` na rede compartilhada nem pare a stack que
já atende outros sistemas. A origem da base permanece preservada para eventual
rollback planejado da infraestrutura.

## Desenvolvimento e CI

`make up` continua subindo o Compose de desenvolvimento completo com seu próprio
clamd, rede e volume por projeto, sem depender desta stack. `make verify` roda a
suíte completa; `make verify-antivirus` usa o Compose isolado de testes com
assinaturas da imagem e sem atualizar via internet. Ambos usam o mesmo
`clamd.conf`. Não conecte testes locais à rede compartilhada do servidor.
