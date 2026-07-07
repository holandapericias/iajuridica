# ADR-001 - Corpus sintético como conjunto de avaliação da Fase 2

**Data da decisão original:** 7 de maio de 2026 (sessão de planejamento no Claude.ai; registrada até agora apenas no vault da Stephanie, fora deste repositório)
**Data deste registro:** 7 de julho de 2026
**Status:** aceito
**Registro retroativo:** sim. Este ADR formaliza uma decisão já tomada e já executada (o corpus existe e está commitado). Ele existe porque a decisão contradiz o texto do plano de implementação v1 e precisava de registro dentro do repo.

## Contexto

O plano de implementação v1 (seção D.1) determina: "construir um conjunto de avaliação com 20-30 **peças reais** e gabarito manual de teses esperadas antes de começar a Fase 2". Durante a preparação (maio/2026), dois problemas com peças reais ficaram claros:

1. **LGPD:** peças obtidas via PDPJ contêm dados pessoais de partes reais (CPF, endereço, histórico trabalhista). Usá-las como fixture versionada num repositório é exposição desnecessária.
2. **Ética:** calibrar um produto comercial usando o trabalho autoral de advogados reais, sem consentimento, é problemático independente da legalidade.

## Decisão

Substituir as peças reais por **25 peças sintéticas**, geradas a partir de uma análise estrutural de 6 peças autênticas do TRT-7 (padrões documentados em `docs/research/2026-05-07-analise-estrutural-pecas-trabalhistas.md`, sem cópia de texto literal), acompanhadas de gabarito manual (`tests/fixtures/ingestion/synthetic/gabaritos.json`).

## Consequências

**Positivas:**
- Zero exposição de dados pessoais; corpus versionável e distribuível sem restrição.
- Controle deliberado da composição: variedade temática, peças conectadas (mesmo processo), peças órfãs, defeitos redacionais propositais, tudo escolhido pra testar o pipeline.

**Negativas e limitações, assumidas conscientemente:**
- O corpus mede **pipeline técnico** (segmentação, extração, agrupamento, jurisprudência), não fidelidade de estilo a advogado real. A validação de estilo fica pra quando houver acervo real de cliente (com consentimento).
- As metas de precision/recall do D.1 (>70% / >80%) foram escritas pensando em peças reais. Peças sintéticas tendem a ser mais "limpas" que as reais mesmo com defeitos propositais, então atingir as metas no corpus sintético é condição necessária, não suficiente, pra qualidade em produção. O primeiro lote real de cliente deve ser tratado como segundo eval, não como confirmação automática.
- O texto das peças foi gerado por Claude; o pipeline também usa Claude. Existe risco de o corpus ser "fácil" pro mesmo modelo que o processa. Mitigação registrada no plano da Fase 2a: proibido usar nomes canônicos do gabarito dentro dos prompts do pipeline.

## Referências

- Briefing de geração: `docs/research/2026-05-07-briefing-fixtures-sinteticos-claude-code.md`
- Corpus e gabaritos: `tests/fixtures/ingestion/synthetic/`
- Plano v1, seção D.1: `docs/plans/2026-04-22-memoria-profissional-juridica-mvp-implementation-plan-v1.md`
