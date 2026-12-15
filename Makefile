COMPOSE_DEV = docker compose -f docker-compose.dev.yml

.PHONY: up test test-cov test-watch seed verify

seed:
	uv run python scripts/seed_database.py $(ARGS)

up:
	$(COMPOSE_DEV) up -d --build

test:
	uv run pytest tests/api/ -v

# O mesmo escopo do job `test` do CI (build_image.yml), sem alterar arquivo:
# `--locked` reprova uv.lock defasado, como o `uv sync --locked` de lá.
# É o que precisa passar antes de usar `[ci-local]` (ver CLAUDE.md).
verify:
	uv run --locked --extra extra pytest tests/ -v

# Verificação durante o trabalho: lint e typecheck do front inteiros, testes
# (pytest e navegador) só do módulo. Mapa dos módulos em scripts/verify_modulos.py.
# `verify-alterados` escolhe os módulos pelo diff contra a master e cai no
# completo (`make verify` + navegador inteiro) se tocar código compartilhado.
verify-%:
	python3 scripts/verify_modulos.py $*

test-cov:
	uv run pytest tests/api/ --cov=gestaolegal --cov-report=html --cov-report=term

test-watch:
	uv run pytest tests/api/ -v --looponfail

help:
	@echo "Usage:"
	@echo ""
	@echo "  make [target] [options]"
	@echo ""
	@echo "Targets:"
	@echo "  help                Show this help message"
	@echo "  up                  Start containers in detached mode"
	@echo "  seed                Seed development database (ARGS='--dry-run' to preview)"
	@echo "  test                Run API tests"
	@echo "  verify              Run the CI test gate locally (required before [ci-local])"
	@echo "  verify-<módulo>     Lint, typecheck e testes só do módulo (djen, partes, processos, casos,"
	@echo "                      atendidos, plantao, arquivos, relatorios, usuarios, nucleo)"
	@echo "  verify-alterados    verify-<módulo> dos módulos do diff contra a master (ou o completo)"
	@echo "  test-cov            Run API tests with coverage report"
	@echo "  test-watch          Run tests in watch mode"

# Gate real adicional obrigatório para alterações do antivírus.
.PHONY: verify-antivirus
verify-antivirus:
	@set -e; trap 'docker compose -p gl-clamav-test -f docker-compose.clamav-test.yml down -v' EXIT; \
	docker compose -p gl-clamav-test -f docker-compose.clamav-test.yml up -d --wait --wait-timeout 900 clamd; \
	docker compose -p gl-clamav-test -f docker-compose.clamav-test.yml run --build --rm runner
