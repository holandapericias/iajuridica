# Fixtures sintéticos de peças trabalhistas

Conjunto de **25 peças trabalhistas sintéticas** acompanhadas de gabaritos manuais. Usadas como conjunto de avaliação (*evaluation set*) do pipeline de ingestão da **Fase 2** do plano de implementação do MVP.

## Origem e princípio

Estas peças **NÃO são reais**. Foram redigidas a partir de uma análise estrutural de 6 peças autênticas do TRT-7 (que pode ser consultada em [`docs/research/2026-05-07-analise-estrutural-pecas-trabalhistas.md`](../../../../docs/research/2026-05-07-analise-estrutural-pecas-trabalhistas.md)) — porém **nenhum trecho de peça real foi copiado, e nenhum nome real (de partes, advogados, escritórios, empresas) foi utilizado**. Todos os CPFs, CNPJs, OABs, endereços e valores são inventados.

Briefing de geração: [`docs/research/2026-05-07-briefing-fixtures-sinteticos-claude-code.md`](../../../../docs/research/2026-05-07-briefing-fixtures-sinteticos-claude-code.md).

## Por que sintéticas e não reais

- **LGPD:** peças reais via PDPJ levantariam riscos de exposição de dados pessoais.
- **Ética:** usar trabalho de advogados reais para calibrar produto comercial é problemático.
- **Foco:** o evaluation set testa **pipeline técnico** (segmentação, agrupamento, extração de jurisprudência) — não fidelidade de estilo a humano específico.

## Composição

| Tipo | Quantidade |
|---|---|
| Petição inicial — sumaríssimo | 5 |
| Petição inicial — ordinário | 8 |
| Contestação | 7 |
| Recurso ordinário | 3 |
| Sentença | 2 |
| **Total** | **25** |

## Estrutura de cada peça

Cada arquivo `.md` começa com **frontmatter YAML** padronizado:

```yaml
---
id: "001"
tipo: inicial | contestacao | recurso_ordinario | sentenca
rito: sumarissimo | ordinario | n/a
tribunal: TRT-7 (sintético - não corresponde a peça real)
escritorio_estilo: solo | com_timbre | defesa_empresarial | n/a
teses_principais: [...]
palavras_chave_argumentativas: [...]
tem_jurisprudencia: true | false
sumulas_citadas: [...]
qualidade_redacional: bom | medio | ruim
peca_orfa: true                    # opcional, default false
peca_relacionada: "002"            # opcional, ID de peça do mesmo processo
---
```

O corpo é a peça em markdown, simulando o conteúdo que o sistema receberia após a extração de um `.docx` ou `.pdf` real.

## Variedade intencional

### Estilos de escritório

- **Solo** (~7 peças): cabeçalho simples (advogado individual), peça enxuta, foco em teses essenciais.
- **Com timbre** (~10 peças): cabeçalho elaborado (logo, identidade visual), peça densa com seções amplas, citação jurisprudencial farta.
- **Defesa empresarial** (~4 peças, todas contestações): foco em preliminares, súmulas favoráveis ao reclamado, tom técnico-combativo.

### Conexões entre peças

Algumas peças estão deliberadamente conectadas (mesmo processo, perspectivas diferentes), para testar agrupamento de teses:

| Caso | Peças |
|---|---|
| Verbas rescisórias / recuperação judicial | 001 (inicial) ↔ 005 (sentença) |
| Periculosidade motorista (TransBrasil) | 002 (inicial) → 003 (contestação) → 004 (recurso) |
| Cumulação adicionais | 008 (inicial) → 009 (contestação) → 025 (sentença) |
| Reversão de justa causa | 010 (inicial) ↔ 023 (contestação) |
| Terceirização | 011 (inicial) ↔ 013 (contestação) |
| Rescisão indireta | 015 (inicial) → 019 (contestação) → 022 (recurso pelo reclamante) |
| Dispensa discriminatória | 020 (inicial) → 021 (contestação) → 024 (recurso pela reclamada) |

Outras peças não têm contraparte no conjunto (caso típico em uso real).

### Peças órfãs (`peca_orfa: true`)

Foram **deliberadamente** mantidas duas peças isoladas, sem contraparte no conjunto, para testar o pipeline contra o cenário comum em que o cliente sobe apenas metade do caso:

- **012** — inicial sem contestação correspondente
- **017** — contestação sem inicial correspondente

### Variedade de qualidade redacional

A maioria das peças tem qualidade redacional **boa** (`qualidade_redacional: bom`). Quatro peças foram **deliberadamente** escritas com defeitos típicos do mundo real, para testar a robustez do pipeline:

| ID | Tipo | Defeito proposital |
|---|---|---|
| **006** | Inicial sumaríssimo | Ortografia ruim (faltam acentos, erros típicos), formatação markdown quebrada, capitalização inconsistente |
| **016** | Inicial ordinário | Súmulas em formato inconsistente (algumas sem "TST", uma sem acento), mistura `art`/`Art.`/`art.`, aspas mistas, indentação irregular |
| **019** | Contestação | Parágrafo de mérito único com 600+ palavras (sem quebras), tabela com pipes desalinhados e espaços extras |
| **025** | Sentença | Numeração de seções fora de ordem (2.2 antes de 2.1; itens do dispositivo III antes de I) |

O pipeline deve conseguir processar essas peças mesmo com os defeitos — **precision/recall mais baixos** nessas peças são esperados e aceitáveis.

## Gabaritos (`gabaritos.json`)

Arquivo central com o **ground truth** de cada peça — lista canonicalizada das teses esperadas, com:

- **nome** (canonicalizado — mesma tese sempre nomeada igual em todas as peças onde aparece);
- **categoria** (agrupamento temático);
- **fundamento_legal** (artigos/leis citados);
- **jurisprudencia_citada** (súmulas e jurisprudência);
- **tem_calculo_monetario** (boolean).

Para sentenças, o schema usa `decisoes_esperadas` em vez de `teses_esperadas`, com campos extras (`decisao: deferido | indeferido`, `valor_deferido`, `razao_indeferimento`).

Para contestações e recursos, cada item tem campo extra `natureza: defensiva | defensiva_subsidiaria | razao_recursal | etc.`.

## Padronização de citações

- **Súmula 437 TST**: sempre que citada, é acompanhada da observação **"parcialmente superada pela Reforma Trabalhista"** — alinhada com a alteração do art. 71 §4º da CLT pela Lei 13.467/2017, que mitigou parte do alcance da súmula.
- Súmulas e leis: sempre reais (nada inventado). Verificar antes de adicionar nova fixture.

## Como usar

1. **Avaliação inicial do pipeline (Fase 2):**
   - Rodar o pipeline (parse → segmentação → extração → agrupamento → extração de jurisprudência) sobre cada peça;
   - Comparar saída do pipeline contra `gabaritos.json`;
   - Calcular precision/recall por categoria de tese, por tipo de peça e por nível de qualidade.

2. **Iteração de prompts:**
   - Quando ajustar prompt de extração ou de agrupamento, rodar contra o conjunto e verificar regressões;
   - Atenção especial às peças `qualidade_redacional: ruim` (medem robustez) e às peças órfãs (medem isolamento contextual).

3. **Adição de novas peças:**
   - Manter naming convention `NNN-tipo-tema-detalhe.md`;
   - Atualizar `gabaritos.json` ANTES de seguir para a próxima;
   - Manter convenção de nomes canonicalizados (consultar gabaritos existentes).

## ⚠️ Aviso

**Estas peças são fixtures técnicas — NÃO devem ser usadas como modelo, peça-base, exemplo de referência jurídica ou material de estudo.** O texto é coerente para fins de teste de pipeline, mas não passou por revisão jurídica formal e pode conter imprecisões técnicas, especialmente nas peças marcadas com `qualidade_redacional: ruim` (que são propositalmente defeituosas).
