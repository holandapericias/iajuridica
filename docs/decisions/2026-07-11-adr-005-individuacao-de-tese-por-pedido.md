# ADR-005 - Individuação de tese por pedido (granularidade do acervo)

**Data:** 11 de julho de 2026
**Status:** aceito (critério jurídico aprovado pela Stephanie em 2026-07-11, com os dois vetos resolvidos e registrados abaixo)

## Contexto

A decisão de granularidade da Fase 2a estava em aberto (registrada como questão de produto em `3f01a81`): o gabarito do corpus sintético contava teses em unidades inconsistentes. O caso limítrofe que forçou a decisão: as alíneas do art. 483 da CLT na rescisão indireta. A peça 015 contava cada alínea como tese (4 teses); a peça 022, o mesmo caso em grau recursal, contava uma. A pergunta jurídica de fundo: o que individua uma "tese" para efeito de acervo do advogado, o pedido ou o fundamento?

O diagnóstico da 2ª rodada de eval mostrou que essa ambiguidade era a maior fonte de falsos negativos das iniciais (~40% dos FN das 6 piores peças), e que ela corta nos dois sentidos: na 022 o extrator foi mais granular que o gabarito e gerou falsos positivos.

## Decisão

**A tese individua-se pelo pedido (petitum/capítulo de decisão), não pelo fundamento.** Uma tese = um pedido individualizável + toda a argumentação (causa de pedir) que o sustenta. Fundamentos alternativos do mesmo pedido não multiplicam teses.

### Fundamentação jurídica

- **Teoria dos capítulos de sentença** (Dinamarco, Barbosa Moreira): a unidade em que o processo opera (sucumbência, liquidação, execução, recurso) é o capítulo de decisão, que corresponde ao pedido, não ao fundamento.
- **Adstrição ao pedido** (arts. 141 e 492 CPC) e **iura novit curia**: o juiz está vinculado ao pedido e pode acolhê-lo por fundamento não invocado. O fundamento não delimita a prestação jurisdicional; o pedido sim.
- **Art. 508 CPC (eficácia preclusiva da coisa julgada)**: transitada em julgado a decisão de mérito, reputam-se deduzidas e repelidas todas as alegações que a parte poderia ter oposto. Fundamentos alternativos do mesmo pedido são juridicamente consumidos em bloco; não têm vida autônoma após a decisão.
- **Art. 840 §1º CLT**: o pedido certo, determinado e com valor é a unidade enumerável da reclamação trabalhista. O rol de pedidos é a lista pela qual o advogado formula, ganha e executa.
- O lado vencido (individuação pela causa de pedir, via teoria da substanciação do art. 319 III CPC e ônus da impugnação especificada do art. 341 CPC) foi considerado e não prevalece: a substanciação identifica demandas para fins de litispendência, mas não sobrevive à eficácia preclusiva dentro do mesmo processo. Nada se perde no acervo: o fragmento da tese preserva os fundamentos alternativos internamente; muda a unidade de contagem, não o conteúdo.
- Alinhamento com o modelo de dados: tese = fragmento argumentativo + pedido, pareados um a um (`pair_pedidos`). Individuar por fundamento criaria N teses disputando o mesmo pedido (o caso muitos-pra-um que o matcher já teve de contornar em `978acaa`).

### Aplicação ao caso limítrofe

As alíneas do art. 483 CLT são **uma tese** ("Rescisão indireta, art. 483"): um petitum (a declaração da rescisão indireta), fundamentos alternativos. O rol da peça 015 confirma (pedido "c" único citando as alíneas a, d, "e" em conjunto). Ressalva importante: o mesmo fato pode alimentar duas teses quando alimenta dois pedidos (as ofensas à honra da 015 sustentam também o pedido autônomo de dano moral, que permanece tese própria).

### As seis sub-regras

1. **Fundamentos alternativos ou cumulativos do mesmo pedido: 1 tese.** Ex.: alíneas do 483 (015); presunção da Súmula 443 TST + Lei 9.029/95 sustentando a mesma reintegração (020); requisitos da justa causa na defesa (023).
2. **Pedidos cumulados: N teses.** Cada verba individualizada na peça (nomeada com valor ou parâmetro próprio) é tese própria; pedido genérico em bloco, sem individualização, é uma tese só. Multas dos arts. 477 e 467 CLT são sempre teses próprias, mesmo pleiteadas na mesma linha do rol: fatos geradores e requisitos autônomos.
3. **Pedido subsidiário (art. 326 CPC): tese própria.** Petitum próprio, capítulo eventual próprio.
4. **Acessórios e requerimentos: tese quando têm fundamento jurídico e efeito material próprios** (justiça gratuita, honorários sucumbenciais, tutela de urgência, inversão do ônus/exibição de documentos, anotação/retificação de CTPS, liberação de guias com indenização substitutiva da Súmula 389 TST, arguição de inconstitucionalidade). **Não são teses:** requerimentos de mero expediente (notificação, ofícios, protesto por provas) e juros e correção monetária (ver veto 1).
5. **Contestação (espelho):** a tese defensiva individua-se pelo capítulo que ataca, mais preliminares, prejudiciais e pedidos próprios da ré. Múltiplas linhas de defesa contra o mesmo pedido são 1 tese. Uma defesa que ataca capítulo autônomo da inicial (ex.: negativa de redução salarial na 019, que ataca o capítulo de diferenças salariais da 015) permanece tese própria.
6. **Recurso:** a tese é o capítulo da sentença impugnado com argumentação própria nas razões; pedidos meramente consequentes da procedência não são teses. Pressupostos de admissibilidade (tempestividade + preparo) formam uma tese única (o juízo de admissibilidade é capítulo único de conhecimento). Pedidos recursais subsidiários são teses próprias. Ataques a capítulos distintos por fundamentos independentes permanecem separados (ex.: 024, negativa da discriminação versus impossibilidade fática da reintegração por cargo extinto).

### Os dois vetos resolvidos

1. **Juros e correção monetária: não é tese.** Pedido implícito por lei (art. 322 §1º CPC: o pedido principal compreende juros legais e correção monetária). O parágrafo de juros é boilerplate, não argumentação reutilizável. Consequência: removidos dos gabaritos 001, 002 e 007 (em vez de adicionados aos 9 gabaritos que não os contavam). Se a discussão de índices (SELIC/IPCA-E pós-ADC 58) vier a ter valor de acervo, a regra é revisitada em ADR próprio.
2. **Contagem sensível à redação da peça.** O gabarito divide quando a peça individualiza a verba (nome + valor/parâmetro próprio) e mantém bloco quando a peça pede em bloco genérico. O gabarito mede o que ESTA peça pleiteia, não um rol canônico abstrato.

## Consequências

- 15 gabaritos corrigidos para consistência com o critério (001, 002, 004, 007, 012, 013, 014, 015, 017, 019, 020, 021, 022, 023, 024); 8 já consistentes (003, 006, 008, 009, 010, 011, 016, 018); sentenças 005 e 025 fora do escopo (ADR-004). Saldo: o corpus passa de ~227 para ~212 teses esperadas.
- O prompt `extract_theses` precisa ser alinhado: a instrução "duas subseções que tratam do mesmo direito material são a mesma tese" contraria a sub-regra 2 (verbas individualizadas são teses próprias), e o prompt não reconhece requerimentos com fundamento próprio (sub-regra 4) nem pressupostos recursais (sub-regra 6) como teses.
- As métricas de eval anteriores a este ADR (recall global 0.529 e 0.674) não são comparáveis às posteriores: o denominador e a unidade de contagem mudaram. A próxima rodada estabelece a nova baseline de D.1.
- O critério vale para o corpus e para o produto: a extração em produção deve individuar teses pela mesma régua, ou o acervo do advogado herda a inconsistência que este ADR elimina.

## Referências

- Diagnóstico das causas de recall (2026-07-11, conversa da Fase 2a): causas A a D, atribuição de falsos negativos por peça.
- Questão de produto registrada em aberto: commit `3f01a81` (`docs/plans`).
- Caso muitos-pra-um no matcher: commit `978acaa`.
- ADR-004 (sentenças fora da extração): `docs/decisions/2026-07-07-adr-004-sentencas-fora-da-extracao.md`.
- Gabarito: `tests/fixtures/ingestion/synthetic/gabaritos.json`; prompt: `config/areas/trabalhista/prompts/extract_theses.md`.
