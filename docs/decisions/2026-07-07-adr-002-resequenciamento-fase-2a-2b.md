# ADR-002 - Resequenciamento: Fase 2 dividida em 2a (pipeline offline) e 2b (integração)

**Data:** 7 de julho de 2026
**Status:** aceito (confirmado pela Stephanie em 2026-07-07)

## Contexto

O plano de implementação v1 sequencia: Fase 1 (Clerk, escritório/advogado no Postgres, RBAC, upload pra R2) antes da Fase 2 (pipeline de ingestão + tela de revisão), e os critérios de aceitação da Fase 2 pressupõem banco, upload e sessão de revisão.

O diagnóstico do repositório em 2026-07-07 constatou o estado real: **da Fase 1, apenas o entregável "conjunto de avaliação" foi feito** (o corpus sintético, ver ADR-001). Banco, auth, upload e fila não existem. O que o registro informal chamava de "Fase 1 completa" era, de fato, Fase 0 + eval-set.

Ao mesmo tempo, o próprio plano v1 declara que o maior risco técnico do MVP é a qualidade da extração e agrupamento (D.1), e esse risco não depende de nenhuma peça de infraestrutura da Fase 1: o núcleo do pipeline é uma função de texto + configuração pra teses candidatas.

## Decisão

Dividir a Fase 2 do plano v1 em duas:

- **Fase 2a (agora):** núcleo do pipeline de ingestão (classificação, segmentação, extração de teses, vinculação de jurisprudência, agrupamento) como biblioteca pura, + harness de avaliação offline contra o corpus sintético. Sem banco, sem fila, sem upload, sem UI. Critério de conclusão objetivo definido no plano da 2a (`docs/plans/2026-07-07-fase-2a-pipeline-ingestao-eval-offline-plan-v1.md`, Decisão C).
- **Fase 2b (depois):** tudo da Fase 2 original que depende da Fase 1 real: worker (arq/Redis), registro de upload, tela de revisão (gate §3.5 do spec), persistência pós-revisão com embeddings, idempotência de ingestão, revisão reduzida em uploads incrementais. A Fase 1 (auth, DB, upload) precisa ser construída antes ou junto da 2b.

## Consequências

- Ataca primeiro o risco que o plano v1 chama de "calcanhar técnico" (D.1), com o eval-set que foi construído exatamente pra isso.
- Os critérios de aceitação da Fase 2 do plano v1 ficam redistribuídos: "teses com títulos legíveis e fragmentos coesos" -> 2a; "cancelar revisão deixa banco vazio", "idempotência", "uploads incrementais" -> 2b. O plano v1 permanece válido como referência da 2b; este ADR é a emenda de sequência.
- Risco assumido: construir o pipeline sem a persistência real pode gerar atrito de integração na 2b (shapes de dados pensados pra memória, não pra banco). Mitigação: os contratos de dados da 2a são modelos Pydantic explícitos, e o schema de banco da Fase 2b (plano v1, B.3) já existe como alvo declarado.
- O lint de CI contra vazamento de vocabulário de área (plano v1, D.2) segue pendente e vira primeira tarefa sugerida da 2b.

## Referências

- Diagnóstico: conversa de 2026-07-07 (Claude Code); estado do repo no commit `0636df3`.
- Plano da Fase 2a: `docs/plans/2026-07-07-fase-2a-pipeline-ingestao-eval-offline-plan-v1.md`
- Plano v1 (Fases 1 e 2): `docs/plans/2026-04-22-memoria-profissional-juridica-mvp-implementation-plan-v1.md`
