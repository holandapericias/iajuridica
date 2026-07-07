# ADR-004 - Sentenças: reconhecidas pelo pipeline, excluídas da extração de teses

**Data:** 7 de julho de 2026
**Status:** aceito (aprovado pela Stephanie em 2026-07-07, com o ajuste de denominador registrado nas consequências)

## Contexto

O corpus sintético contém 2 sentenças (005 e 025) com gabarito próprio (`decisoes_esperadas`), mas o spec do produto nunca define comportamento de ingestão pra sentença: os tipos de peça do spec (§2.2) são todos autorais (o advogado escreve), e tese (§2.4) é unidade do trabalho argumentativo do advogado. Sentença é documento do juízo. Ao mesmo tempo, em uso real o advogado vai subir a pasta do processo inteira, com sentenças e peças adversárias no meio, e o pipeline precisa de um comportamento definido, não de um acidente.

## Decisão

1. O schema de configuração de área ganha o campo `authorship: advogado | juizo` em `PieceType` (default `advogado`).
2. `sentenca.yaml` entra em `config/areas/trabalhista/piece_types/` com `authorship: juizo` e nenhuma parte que recebe teses.
3. A regra do motor de ingestão é genérica e vale pra qualquer área: **extração de teses só roda em peça com `authorship: advogado`**. Peça `juizo` é classificada, opcionalmente segmentada, e nunca gera tese candidata. (Checklist do spec §8: a regra é verdadeira pra previdenciário, família, tributário - toda área tem decisões judiciais no acervo.)
4. Na Fase 2a, as 2 sentenças do corpus funcionam como teste negativo: o classificador deve reconhecê-las (2/2) e a extração deve devolver zero teses delas.
5. O campo `decisoes_esperadas` do gabarito **permanece no arquivo, sem consumidor**. Uso futuro possível (não é compromisso): vincular resultado deferido/indeferido às teses do advogado, enriquecendo a memória profissional com "essa tese ganhou/perdeu". Se esse produto for desejado, vira spec própria; a Fase 2a não o antecipa.

## Consequências

- O pipeline tem comportamento definido pro caso real "cliente subiu o processo inteiro", sem poluir o banco de teses do advogado com texto de magistrado.
- **As 2 sentenças saem do DENOMINADOR das métricas de extração de D.1** (ajuste explícito da revisão de 2026-07-07): o universo de extração é **23 peças autorais, não 25**. O harness não pode contar as sentenças ao computar precision/recall de extração; elas entram no relatório apenas na métrica de classificação (25/25) e no check "zero teses extraídas de peça `juizo`". Contá-las no denominador inflaria artificialmente o recall (zero FN em peça sem tese esperada) e mascararia perda real nas autorais.
- Peças adversárias (contestação da outra parte, por exemplo) NÃO são cobertas por este ADR: `authorship` distingue advogado de juízo, não "meu advogado" de "advogado adversário". Essa distinção exige contexto de caso que não existe offline e fica explicitamente em aberto pra Fase 2b (onde há usuário, escritório e caso associados ao upload).
- Custo de manter no gabarito um campo sem consumidor: baixo, e preferível a apagar ground truth que custou trabalho manual.

## Referências

- Plano da Fase 2a, Decisão B e Tarefas 1, 2, 7: `docs/plans/2026-07-07-fase-2a-pipeline-ingestao-eval-offline-plan-v1.md`
- Spec §2.2, §2.4, §3, §8: `docs/specs/2026-04-22-memoria-profissional-juridica-mvp-design-v2.md`
- Diagnóstico de 2026-07-07 (risco 3: "sentenças no corpus sem lugar no produto").
