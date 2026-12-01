#!/usr/bin/env bash
# Reset não interativo para cron. Execute a partir do host Docker.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

# O arquivo permanece no disco; flock libera o lock ao encerrar o processo.
exec 9>.reset-demo.lock
flock -n 9 || { echo 'reset-demo: outra execução está em andamento.'; exit 1; }
service="${RESET_API_SERVICE:-api}"
compose=(docker compose -f "${RESET_COMPOSE_FILE:-docker-compose.yml}")
run=("${compose[@]}" run --rm --no-deps -T --entrypoint python "$service" scripts/reset_demo_database.py)
# Com DEMO_MODE=true, liga o DJEN fictício no NPJ de demonstração e captura
# as primeiras publicações; sem DEMO_MODE, o comando sai sem fazer nada.
semear=("${compose[@]}" run --rm --no-deps -T --entrypoint flask "$service" --app 'gestaolegal:create_app()' djen semear-demo)

# Valida o alvo antes de interromper a API.
"${run[@]}" --check
# Os workers do DJEN também usam o banco. Só voltam os que estavam ativos; a
# lista fica em arquivo para uma nova execução após falha ainda religá-los.
lista=.reset-demo.workers
ativos="$("${compose[@]}" ps --services --status running --status restarting)"
for worker in djen-worker djen-ml-worker; do
  if grep -qx "$worker" <<< "$ativos"; then echo "$worker" >> "$lista"; fi
done
workers=()
if [ -f "$lista" ]; then mapfile -t workers < <(sort -u "$lista"); fi
"${compose[@]}" stop "$service" "${workers[@]}"
# Se falhar, deixa a API e os workers parados para não servir um banco parcial.
"${run[@]}"
# Publicações fictícias são acessório: se falharem, a demo sobe sem elas.
"${semear[@]}" || echo 'reset-demo: publicações fictícias do DJEN não foram criadas.'
"${compose[@]}" start "$service" "${workers[@]}"
rm -f "$lista"
echo 'reset-demo: API iniciada.'
