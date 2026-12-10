# Antivírus nos uploads

Todos os anexos (atendido, orientação, processo, evento e caso) e arquivos gerais
passam pelas validações de formato e pelo ClamAV antes da persistência privada.
Somente `stream: OK` libera. Temporários HTTP/proxy podem existir antes do scan.
O teto público continua **10 MiB**; 100 MiB e varredura do acervo ficam para outros PRs.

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
(amd64, verificado no registro). Atualizações de imagem/base entram por PR.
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

Em implantação, TI provisiona `CLAMAV_VOLUME_NAME` (padrão
`gestaolegal_clamav_db`) e `SECURITY_LOG_VOLUME_NAME` (padrão
`gestaolegal_security_logs`) como volumes externos antes de subir. Preserve-os
em rollback. Só a API depende da saúde do scanner: no bootstrap, scanner sem
base impede API de subir; em runtime, falha bloqueia uploads, mantendo consultas.
Healthcheck não reinicia sozinho um container unhealthy.

A rede `antivirus` é interna, sem publicação de 3310. O scanner também participa
da rede default para FreshClam; outros serviços dessa rede podem alcançar 3310.
Não compartilha uploads, Docker socket nem privilégios adicionais. FreshClam
usa o espelho oficial, TLS da imagem, `Checks 12`/`FRESHCLAM_CHECKS=12` e
notifica reload; teste de integridade e reload concorrente permanecem ativos.

## Capacidade e monitoramento

ClamAV tem teto real de 4 GiB e reserva de 3 GiB. Orçamento proposto nos 16 GB:
4 GiB scanner, 5 GiB MySQL, 3 GiB API e 2 GiB sistema/proxies, com margem.
Os outros valores são metas, não consumo medido nem limites impostos pelo PR.
`MaxThreads=2`, `MaxQueue=4`; duas vagas `flock` entre os processos da mesma
API recusam imediatamente excesso com 503 e preservam dois dos quatro workers.
Com múltiplas réplicas, cada réplica tem duas vagas: dimensionar limite global
no proxy antes de escalar. Não aumentar workers sem medir memória.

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
