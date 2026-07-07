# ADR-003 - Matcher do eval em dois estágios (determinístico + LLM-judge com cache e auditoria)

**Data:** 7 de julho de 2026
**Status:** aceito (aprovado pela Stephanie em 2026-07-07, sem mudança)

## Contexto

O harness de avaliação da Fase 2a precisa decidir se uma tese extraída pelo pipeline ("adicional de periculosidade indevido por ausência dos requisitos da NR-16") corresponde a uma tese canônica do gabarito ("Negativa de periculosidade"). Sem essa correspondência não existem precision/recall, e as metas D.1 do plano v1 (precision >70%, recall >80%) ficam incomputáveis. O gabarito tem 142 teses canônicas distintas em 25 peças.

Alternativas consideradas:

1. **Regras/fuzzy matching puro:** determinístico e grátis, mas o caso normal é paráfrase semântica, não variação ortográfica. A tabela de sinônimos viraria manutenção dominante e ainda erraria.
2. **Embeddings + threshold:** exigiria calibrar o threshold contra um conjunto rotulado de pares que não existe (bootstrap circular), e um threshold errado corrompe as métricas silenciosamente. Não há provider de embeddings no repo hoje.
3. **LLM-judge puro:** semanticamente correto, mas paga LLM até pros casos triviais e é não-determinístico entre rodadas.

## Decisão

Matcher em dois estágios, no módulo `iajuridica_api/evalharness/`:

1. **Estágio determinístico:** normalização (caixa, acentos, pontuação) + tabela de aliases versionada (`evalharness/aliases.yaml`). Resolve os casos triviais, grátis e reproduzível.
2. **Estágio LLM-judge:** uma chamada batched por peça com as listas residuais (extraídas x gabarito), devolvendo pareamento restrito a 1:1 com justificativa por par, em JSON. Passa pelo cache em disco do provider: reexecução é grátis e estável.
3. **Auditoria humana como gate:** amostra de no mínimo 30 julgamentos do judge (seed fixa, misturando aceitos e rejeitados) revisada por humano antes de qualquer métrica ser tratada como real. Concordância < 90% bloqueia e força revisão do prompt do judge.

O prompt do judge vive no código do harness, não em `config/areas/`: é ferramenta de avaliação, não comportamento do produto.

## Consequências

- As métricas ganham robustez semântica com custo controlado (o estágio 1 corta o volume; o cache elimina repagamento).
- Risco de circularidade (Claude julgando saída de Claude) assumido e mitigado: a tarefa do judge é ordens de magnitude mais simples que a tarefa avaliada, e a auditoria humana é o freio. Se a auditoria reprovar repetidamente, a alternativa de fallback é rotular manualmente os pares residuais das 25 peças (viável no corpus pequeno, inviável só em corpora grandes).
- A restrição 1:1 evita inflar recall com matches múltiplos.
- Dependência nova: as métricas dependem de um prompt a mais (o do judge). Mudanças nesse prompt invalidam comparações entre rodadas e devem ser anotadas no relatório.

## Referências

- Plano da Fase 2a, Decisão A e Tarefa 6: `docs/plans/2026-07-07-fase-2a-pipeline-ingestao-eval-offline-plan-v1.md`
- Metas D.1: `docs/plans/2026-04-22-memoria-profissional-juridica-mvp-implementation-plan-v1.md`
