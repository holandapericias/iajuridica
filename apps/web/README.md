# apps/web — frontend Next.js

Next.js 15 (App Router), React 19, TypeScript, Tailwind.

## Setup local

```bash
# da raiz do repo:
make install-web
```

## Rodar

```bash
make dev-web        # sobe Next em :3000
curl http://localhost:3000/api/health
```

## Typecheck / Lint

```bash
make typecheck
make lint
```

## O que vive aqui

- `app/` — rotas do App Router. Por enquanto só `/` e `/api/health`. Telas de onboarding, biblioteca, geração (Manual/Sugerido/Automático) entram nas próximas fases.
- `app/globals.css` — Tailwind base.

## O que NÃO vive aqui

- Termos jurídicos específicos (Reclamante, CLT, TST) — virão via `ui_labels.yaml` da config de área carregada pelo backend.
