# apps/api — backend FastAPI

Python 3.12+, FastAPI, Pydantic v2.

## Setup local

```bash
# da raiz do repo:
make install-api
```

Isso cria `apps/api/.venv` e instala o pacote em modo editável com as deps de dev.

## Rodar

```bash
make dev-api        # sobe uvicorn em :8000 com reload
curl http://localhost:8000/health
```

## Testes

```bash
make test-api
```

## O que vive aqui

- `src/iajuridica_api/main.py` — app FastAPI com `/health`. Endpoints de produto entram nas próximas fases.
- `src/iajuridica_api/area_config/` — loader e schema Pydantic da configuração de Área. **Única fonte de verdade sobre o contrato da config** — qualquer lógica de área no código precisa vir daqui.
- `tests/` — pytest. Os testes de loader garantem que `config/areas/trabalhista/` carrega sem erro e que configs quebradas falham com mensagem explicando o arquivo culpado.

## O que NÃO vive aqui

- Regras específicas de trabalhista (nomes de partes, códigos, tribunais, prompts) — tudo em `config/areas/trabalhista/`.
- Prompts de IA — futuramente em `config/areas/<area>/prompts/`.
