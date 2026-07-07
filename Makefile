.PHONY: help install install-api install-web dev dev-api dev-web test test-api test-web lint typecheck clean eval-ingestion

help:
	@echo "Targets disponíveis:"
	@echo "  install         instala deps do backend e do frontend"
	@echo "  install-api     cria venv em apps/api/.venv e instala deps Python (editable + dev)"
	@echo "  install-web     instala deps Node no workspace apps/web"
	@echo "  dev             sobe backend e frontend em paralelo (exige 'make install' antes)"
	@echo "  dev-api         sobe FastAPI em 8000"
	@echo "  dev-web         sobe Next.js em 3000"
	@echo "  test            roda testes de backend e frontend"
	@echo "  test-api        roda pytest no backend"
	@echo "  test-web        roda testes no frontend (vazio no MVP inicial)"
	@echo "  lint            roda linters (ruff + eslint)"
	@echo "  typecheck       roda mypy (api) + tsc --noEmit (web)"
	@echo "  clean           remove artefatos (caches, .venv, node_modules, builds)"
	@echo "  eval-ingestion  roda o runner de avaliação do pipeline de ingestão"

install: install-api install-web

install-api:
	cd apps/api && python -m venv .venv && \
	  .venv/Scripts/python -m pip install --upgrade pip && \
	  .venv/Scripts/pip install -e ".[dev]"

install-web:
	npm install

dev:
	@echo "Sem orquestrador no MVP — rode 'make dev-api' e 'make dev-web' em terminais separados."

dev-api:
	cd apps/api && .venv/Scripts/python -m uvicorn iajuridica_api.main:app --reload --port 8000

dev-web:
	npm run dev:web

test: test-api test-web

test-api:
	cd apps/api && .venv/Scripts/python -m pytest

test-web:
	@echo "(sem testes no frontend ainda)"

lint:
	cd apps/api && .venv/Scripts/python -m ruff check src tests
	npm run lint:web

typecheck:
	cd apps/api && .venv/Scripts/python -m mypy src
	npm run typecheck:web

clean:
	rm -rf apps/api/.venv apps/api/.pytest_cache apps/api/.mypy_cache apps/api/.ruff_cache
	rm -rf apps/api/src/*.egg-info apps/api/build apps/api/dist
	rm -rf apps/web/.next apps/web/node_modules node_modules

eval-ingestion:
	cd apps/api && .venv/Scripts/python -m iajuridica_api.evalharness run $(ARGS)
