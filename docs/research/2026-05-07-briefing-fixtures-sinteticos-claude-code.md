# Briefing — Geração de fixtures sintéticos para Fase 2

## Contexto

Este documento é uma instrução pro Claude Code. Foi escrito após uma sessão de pesquisa estrutural feita no Claude.ai (07 de maio de 2026).

A pesquisa estrutural está em `docs/research/2026-05-07-analise-estrutural-pecas-trabalhistas.md`. Leia ela primeiro.

## Objetivo

Gerar **20-30 peças trabalhistas sintéticas** para usar como conjunto de avaliação do pipeline de ingestão da Fase 2. As peças devem:

1. Reproduzir os padrões estruturais documentados na análise estrutural
2. Ter conteúdo **inteiramente fictício** (nomes, CPFs, CNPJs, valores, fatos) — nada copiado de peças reais
3. Vir acompanhadas de gabarito manual com a lista de teses esperadas

## Por que sintéticos e não reais

Decisão tomada na sessão de planejamento (registrada em `_decisions/` do vault da Stephanie):

- Peças reais via PDPJ levantam questões de LGPD (dados pessoais)
- Peças reais teriam questão ética (usar trabalho de advogado real para calibrar produto comercial)
- Peças sintéticas baseadas em análise de padrões resolvem ambos os problemas
- O conjunto de avaliação testa **pipeline técnico** (a IA segmenta certo, agrupa teses bem, extrai jurisprudência?), não fidelidade de estilo a humano específico

## Composição alvo

| Tipo de peça | Quantidade |
|---|---|
| Petição inicial (rito sumaríssimo) | 5 |
| Petição inicial (rito ordinário) | 8 |
| Contestação | 7 |
| Recurso ordinário | 3 |
| Sentença | 2 |
| **Total** | **25** |

## Variedade temática (para distribuir entre as iniciais)

Cada peça inicial deve focar em um tema dominante. Escolher 13 dos seguintes para as 13 iniciais:

- Verbas rescisórias clássicas (sem horas extras nem adicionais)
- Verbas rescisórias + multas 467/477
- Periculosidade (motorista com tanque suplementar)
- Periculosidade (atividade com inflamáveis)
- Insalubridade (poeira, ruído, agentes químicos)
- Cumulação periculosidade + insalubridade (com pedido subsidiário)
- Horas extras + reflexos
- DSR em dobro
- Intervalo intrajornada
- Reconhecimento de vínculo (terceirização)
- Reconhecimento de vínculo (autônomo disfarçado)
- Equiparação salarial
- Acúmulo de função
- Rescisão indireta (faltas graves)
- Reversão de justa causa
- Dispensa discriminatória
- Dano moral por assédio moral
- Dano moral por mora salarial
- Diferenças de comissões
- Gratificação por tempo de serviço

## Variedade de estilo de escritório

Distribuir aleatoriamente entre os 3 tipos:

- **Escritório solo** (5-7 peças): cabeçalho simples, peça enxuta (5-10 mil chars)
- **Escritório com timbre** (5-7 peças): cabeçalho elaborado, peça densa (15-30 mil chars)
- **Escritório de defesa empresarial** (3-4 peças): para contestações, foco em preliminares

## Instruções específicas

### Para cada peça, gerar:

1. **Arquivo Markdown** em `tests/fixtures/ingestion/sintetic/`
   - Nome: `001-inicial-verbas-rescisorias.md`, `002-inicial-periculosidade.md`, etc
   - Numeração sequencial 001-025
   - Conteúdo: peça completa em markdown, simulando o que o sistema receberia após extração de PDF

2. **Frontmatter YAML** em cada arquivo, contendo:
   ```yaml
   ---
   id: 001
   tipo: inicial | contestacao | sentenca | recurso_ordinario
   rito: sumarissimo | ordinario | n/a
   tribunal: TRT-7 (sintético - não corresponde a peça real)
   escritorio_estilo: solo | com_timbre | defesa_empresarial
   teses_principais: [verbas_rescisorias, horas_extras, periculosidade, etc]
   palavras_chave_argumentativas: [...]
   tem_jurisprudencia: true | false
   sumulas_citadas: [TST 146, TST 147, etc]
   ---
   ```

3. **Gabarito esperado** em `tests/fixtures/ingestion/sintetic/gabaritos.json`:
   ```json
   {
     "001": {
       "teses_esperadas": [
         {
           "nome": "Aviso prévio indenizado",
           "categoria": "verbas_rescisorias",
           "fundamento_legal": ["art. 487 CLT", "Lei 12.506/2011"],
           "jurisprudencia_citada": ["Súmula 380 TST"],
           "tem_calculo_monetario": true
         },
         ...
       ]
     }
   }
   ```

### Princípios de geração

- **Realismo estrutural**: a peça deve seguir a estrutura típica documentada (cabeçalho, qualificação, preliminares, fatos, mérito por tese, pedidos, tabela de cálculo, valor da causa, protesto por provas)
- **Linguagem jurídica autêntica**: usar terminologia trabalhista correta, citar súmulas e leis reais (CLT, CF/88, Súmulas TST que existem de verdade)
- **Conteúdo fictício**: nomes brasileiros plausíveis, CPFs/CNPJs no formato correto mas inventados, endereços fictícios, datas e valores plausíveis para o contexto
- **Variedade de qualidade**: nem todas precisam ser bem escritas. Algumas devem ter erros típicos (ortografia, formatação tosca, parágrafos longos demais) para testar robustez do pipeline
- **Tamanho variado**: 5k a 30k caracteres por peça
- **Em português brasileiro formal jurídico**

### O que NÃO fazer

- Não copiar texto real de peças reais (mesmo de processos públicos)
- Não usar nomes reais de advogados, escritórios, partes ou empresas (nem tribunais específicos como "Pedro Coutinho Advogados" da peça real)
- Não inventar súmulas que não existem (se citar Súmula 999 TST que não existe, o pipeline vai validar errado)
- Não inventar artigos de lei que não existem
- Não fazer todas as peças idênticas em estrutura — a graça do conjunto é que ele testa robustez contra variação

## Sequência sugerida de trabalho

1. Ler análise estrutural por completo
2. Ler este briefing
3. Criar diretório `tests/fixtures/ingestion/sintetic/`
4. Criar `gabaritos.json` vazio (estrutura inicial)
5. Gerar uma peça por vez, em ordem da numeração
6. Para cada peça, atualizar `gabaritos.json` antes de seguir pra próxima
7. Após gerar todas, criar `README.md` no diretório explicando origem e uso
8. Commitar tudo num único PR com mensagem "feat(fixtures): conjunto sintético de peças trabalhistas para Fase 2"

## Critério de qualidade

O conjunto está bom quando:

- Tem variedade temática (não 25 peças sobre verbas rescisórias)
- Tem variedade de estilo (mistura escritórios simples e elaborados)
- Tem variedade de tamanho (algumas pequenas, algumas grandes)
- Os gabaritos são consistentes (mesma tese sempre nomeada do mesmo jeito)
- Nenhuma peça parece copiada de outra (variar nomes, valores, narrativas)
- O pipeline pode usar isso para testar segmentação, agrupamento, extração de jurisprudência

## Checkpoint com Stephanie

Após gerar 5 peças (uma de cada tipo: 1 sumaríssimo, 1 ordinário, 1 contestação, 1 recurso, 1 sentença), parar e mostrar pra Stephanie revisar antes de gerar as outras 20.

Stephanie é advogada trabalhista por formação (ainda que atue em perícia hoje), então pode validar se a estrutura e fundamentação fazem sentido. Após o ok dela, seguir com as outras 20 sem checkpoint.

## Tempo estimado

Se Claude Code trabalhar focado: 4-6 horas para as 25 peças. Pode ser dividido em sessões.

## Conexões

- Análise estrutural fonte: `docs/research/2026-05-07-analise-estrutural-pecas-trabalhistas.md`
- Spec do produto: `docs/specs/2026-04-22-memoria-profissional-juridica-mvp-design-v2.md`
- Plano de implementação (Fase 2): `docs/plans/2026-04-22-memoria-profissional-juridica-mvp-implementation-plan-v1.md`
