# Antivírus nos uploads

Todos os anexos (atendido, orientação, processo, evento e caso) e arquivos gerais
passam pelas validações de formato e pelo ClamAV antes da persistência privada.
Somente `stream: OK` libera. Temporários HTTP/proxy podem existir antes do scan.
O teto é **100 MiB por arquivo** (`MAX_FILE_SIZE`); a interface chama MiB de MB
por convenção histórica. Cada pedido envia um arquivo. `MAX_CONTENT_LENGTH`
permite 101 MiB para incluir campos e envelope multipart; nginx permite 102 MiB.
Acima do teto por arquivo a API retorna 400; acima do corpo, 413. Ambos informam
“100 MB”, e o nginx também devolve JSON em português no 413.

O navegador valida o tamanho antes de transmitir (inclusive anexos de eventos).
Werkzeug usa spool temporário para arquivos grandes; validação lê cabeçalho de
8 KiB, clamd recebe blocos de 64 KiB e a persistência copia por blocos. Não há
cópia integral do upload em memória. Reserve espaço em disco para temporários
do nginx, Werkzeug e armazenamento privado.

O proxy mantém `proxy_request_buffering on`: recebe o upload em disco antes de
ocupar o Gunicorn. `client_body_timeout 210s` limita inatividade entre leituras,
não a duração total do upload; um envio contínuo lento pode durar mais.
Gunicorn mantém 180s, cliente ClamAV 120s totais, nginx espera resposta por 210s.
Assim o scan e a gravação têm margem depois do upload. A API direta não tem essa
proteção contra conexão lenta: usar o proxy na implantação. TI deve espelhar os
limites e buffering no proxy externo e reservar disco para o corpo de 102 MiB.

Clamd mantém `StreamMaxLength 100M`, `MaxFileSize 100M`, `MaxScanSize 400M`,
`MaxScanTime 90000`, `ReadTimeout 30` e `CommandReadTimeout 5`. O validador Office
continua limitado a 200 MiB expandidos, 10000 membros e taxa 100; esses tetos
independentes não aumentam com o upload. XML de metadados continua limitado a
1 MiB. A defesa adicional ZIP recusa membros acima de 100 MiB, expansão acima
de 400 MiB e cifragem antes de confiar no OK do daemon.

O gate real cobre 95 e 100 MiB aprovados com persistência, 100 MiB + 1 byte
recusado pelo arquivo e 105 MiB recusado pelo envelope, sem gravar. A varredura
do acervo continua fora deste escopo.

| Resultado | HTTP | Código |
| --- | --- | --- |
| Detecção | 422 | ARQUIVO_AMEACA_DETECTADA |
| Inspeção inconclusiva (limites/cifragem) | 422 | ARQUIVO_NAO_VERIFICAVEL |
| Serviço, protocolo, timeout ou saturação | 503 | VERIFICACAO_INDISPONIVEL |

Não há bypass, retry automático, quarentena nem envio para scanners externos.
Uma substituição recusada mantém os bytes e metadados anteriores. Em falha de
rede após envio, consulte a lista antes de repetir: a resposta pode ter se perdido.

## Compose e primeira subida

Imagem oficial `clamav/clamav:1.5.5`, índice OCI fixado em
`sha256:cc5dfc094ba3afcec914ce00a860e9263d24ac6625131fc69c943cdd2bae5f56`
(amd64, verificado no registro). Atualizações da imagem entram por PR;
a base de assinaturas é atualizada automaticamente pelo FreshClam.
A imagem já contém assinaturas; o volume nomeado vazio recebe essa base por
população inicial do Docker. Não monte bind vazio em `/var/lib/clamav`.

Em desenvolvimento, configure `.env` conforme README e execute:

```sh
docker compose -p gl-antivirus -f docker-compose.dev.yml up -d --build --wait --wait-timeout 900
```

Caso o pool Docker esteja esgotado, crie um override **local**, escolhendo duas
subnets livres após `docker network inspect` e conferindo rotas do host:

```yaml
networks:
  default:
    ipam:
      config: [{subnet: 10.249.97.0/24}]
  antivirus:
    ipam:
      config: [{subnet: 10.249.98.0/24}]
```

Acrescente `-f /caminho/override-local.yml` ao comando. Não execute prune nem
pare stacks de outros projetos. Acesse `http://localhost:${WEB_PORT}`; API e
web devem usar as portas desse mesmo `.env`. Para testar no navegador, envie
um TXT sintético limpo, acompanhe “Verificando antivírus…” e consulte Sobre.
EICAR é gerado apenas nos testes automatizados; nunca use documentos reais.

Em implantação, suba primeiro a [stack independente do antivírus](../deploy/antivirus/README.md).
Ela mantém a base e a rede interna `clamav_shared`; a API usa
`CLAMAV_HOST` (padrão `clamd`) e `CLAMAV_PORT` (padrão `3310`). O deploy do
Gestão Legal não reinicia o scanner. TI ainda provisiona o volume externo
`SECURITY_LOG_VOLUME_NAME` (padrão `gestaolegal_security_logs`).
A API não depende do scanner para iniciar: falhas bloqueiam uploads, mantendo
consultas. A rede compartilhada precisa existir antes do deploy da aplicação.
Em desenvolvimento, o scanner local continua sendo dependência saudável da API.
Healthcheck não reinicia sozinho um container unhealthy.

Não há publicação de 3310. O scanner compartilhado tem rede exclusiva de saída
para FreshClam; clientes entram apenas na interna. Não compartilha uploads,
Docker socket nem privilégios adicionais. FreshClam usa o espelho oficial,
TLS da imagem, `Checks 12`/`FRESHCLAM_CHECKS=12` e notifica reload; teste de
integridade e reload concorrente permanecem ativos. Migração da base antiga,
atualização e conexão de outros sistemas estão no README da stack.

## Capacidade e monitoramento

ClamAV tem teto real de 4 GiB e reserva de 3 GiB. Orçamento proposto nos 16 GB:
4 GiB scanner, 5 GiB MySQL, 3 GiB API e 2 GiB sistema/proxies, com margem.
Os outros valores são metas, não consumo medido nem limites impostos pelo PR.
`MaxThreads=4`, `MaxQueue=8` compartilhados; duas vagas `flock` entre os
processos da mesma API recusam imediatamente excesso com 503 e preservam dois dos quatro workers.
Com múltiplas réplicas, cada réplica tem duas vagas: dimensionar limite global
no proxy antes de escalar. Não aumentar workers sem medir memória. A recarga
concorrente mantém scans ativos e consome aproximadamente 2x a RAM da base durante a troca; some a
carga dos demais sistemas ao orçamento acima.

Conexão/DNS: 3 s; scan: deadline de 120 s; status: 2 s; Gunicorn: 180 s;
nginx interno: 210 s. TI precisa conferir o proxy externo e tempo de upload.
Fechar conexão não garante cancelamento imediato do scan no daemon.

`GET /api/antivirus/status` exige autenticação e consulta somente VERSION;
cache por worker de 60 s em sucesso e 10 s em falha. Não retorna host nem
resposta bruta. TZ do daemon é UTC, explicitamente interpretado pelo cliente.
A data é da **base carregada**, não da última execução de FreshClam.
A tela Sobre não bloqueia e mostra “indisponível” em falha.

Base com mais de 24 h gera `antivirus_signatures_stale` ao consultar status ou
enviar arquivo. Esse alerta **não bloqueia** scan limpo. Monitoramento deve
consultar periodicamente o endpoint autenticado e observar logs FreshClam para
distinguir atualização confirmada, falha/429/backoff e base nova não carregada.
Sem tráfego/consulta não há geração periódica de alerta pela aplicação.
Nunca reinicie em loop para forçar downloads.

Observe PONG/VERSION, latência, recusas, fila, RSS/pico, OOM/restarts, disco e
reload concorrente. Aprovação significa ausência de detecção nas condições do
scan, sem garantia de ausência de ameaça. Validadores Office continuam impondo
limites próprios antes do clamd; formatos ou conteúdo não interpretáveis não
podem ser tratados como equivalentes a inspeção completa de todo formato possível.

## Auditoria restrita

`upload_security_result` é JSON fora da transação recusada: UTC, correlation ID
gerado no servidor, resultado/código, duração, bytes, engine/base, dono/operação,
IDs internos de tenant/usuário/registro e assinatura sanitizada (até 256 ASCII).
Não contém nome, caminho, título, conteúdo, corpo HTTP ou token.

Logger `upload_security` não propaga ao console geral. `SECURITY_LOG_DIR` aponta
para `/var/log/gestaolegal-security` na API Compose, volume próprio. Fora do
Compose o padrão é `instance/security` (ignorado pelo Git e Docker). Diretório
novo 0700, arquivo novo 0600. TI controla acesso e coleta; não publique esse
volume, logs ou dumps como artefatos de CI.

TI deve configurar logrotate no host sobre o volume, com `daily`, `size 10M`,
`rotate` conforme retenção aprovada, `compress`, `missingok`, `notifempty` e
`create 0600` com o UID/GID da API. Use rename/create, **não copytruncate**:
WatchedFileHandler reabre o arquivo entre emissões e funciona nos workers.
Retenção e acesso são decisão de Roberto/TI antes da implantação; monitorar
espaço até a rotação estar configurada. Assinatura fica só nesse canal restrito.

## Verificação e rollback

```sh
make verify
make verify-antivirus
cd web && npm run check && npm run lint && npm test -- --grep 'antivirus:'
```

O gate real usa Compose isolado, sem `.env`, porta publicada ou volume externo,
base embutida sem FreshClam (somente nesse job), espera limitada de 900 s e
EICAR gerado em memória. `CLAMAV_TEST_SUBNET` permite escolher rede livre local.
Job `antivirus` roda inclusive com `[ci-local]` e é dependência dos builds.

Preferir rollback só do scanner preservando gate e base compatível. Se inviável,
suspender uploads/substituições mantendo consultas. Reverter API para versão sem
verificação exige autorização expressa e registro do intervalo; nunca automático.
Nenhuma migration, varredura de acervo, merge ou deploy faz parte desta mudança.

### Ensaio local em 09/12/2026 (horário de Brasília)

Imagem com base 28196 de 29/11: EICAR, TXT limpo, fronteira direta de 100 MiB,
expansão agregada acima de 400 MiB e preservação na API passaram. A expansão
usa múltiplos membros abaixo de MaxFileSize; um membro único acima de 100 MiB
pode ser omitido pelo engine sem alerta, por isso a API também confere os
metadados ZIP (inclusive com prefixo), recusando membros acima do teto,
cifrados ou expansão/contagem excessivas antes de aceitar o OK. Arquivo ZIP genérico não é aceito
pela API, e os validadores Office impõem seus próprios limites antes do scan.
FreshClam no Compose completo atualizou para 28206 de 09/12 e notificou reload;
a mesma suíte passou com a base atualizada. Pico cgroup observado durante startup,
atualização e reload: 2.072.367.104 bytes, sem OOM. Isso é um ensaio sintético,
não dimensionamento de carga de produção.

Com daemon parado, upload retornou 503 e consulta retornou 200; após reinício,
upload retornou 201. Rede dedicada sem portas publicadas e limites efetivos de
4.294.967.296 / 3.221.225.472 bytes foram conferidos no Docker inspect.

Referências: [Docker oficial](https://docs.clamav.net/manual/Installing/Docker.html),
[protocolo](https://docs.clamav.net/manual/Usage/ClamdProtocol.html),
[configuração 1.5.5](https://raw.githubusercontent.com/Cisco-Talos/clamav/clamav-1.5.5/etc/clamd.conf.sample).

### Ensaio do limite de 100 MB em 10/12/2026

Gate isolado com scanner real: 8 testes passaram, incluindo multipart de 95 e
100 MiB com hash dos bytes persistidos, 100 MiB + 1 byte recusado com 400 e
105 MiB com 413, sem arquivos gravados nas recusas. A fronteira direta INSTREAM,
EICAR e a expansão excessiva continuam cobertas.

Na stack local com nginx de produção, quatro workers Gunicorn e ClamAV 1.5.5
(base 28206), 95 MiB retornaram 201 em 3,49 s; 105 MiB retornaram 413 do nginx
com JSON em português. No Chromium, 105 MiB foram recusados antes do envio e
95 MiB foram salvos. Um multipart de 100 MiB durante RELOAD retornou 201 em
3,58 s, enquanto o daemon carregava as assinaturas (03:40:29–03:40:35 UTC).
São medições de arquivos sintéticos locais, não garantia de latência em produção.

O upload contínuo de 95 MiB limitado a 400 KiB/s retornou 201 em 246,90 s,
acima dos 180 s do worker e dos 210 s entre leituras do proxy: o buffering
permitiu concluir a transmissão antes de ocupar o worker. `/health` respondeu
200 durante o envio. Pico cgroup do scanner ao longo dos ensaios e reload:
2.156.118.016 bytes, sem OOM, dentro do limite de 4 GiB. Cgroup inclui cache de
arquivos; essa medida não equivale a RSS nem substitui ensaio de carga.
