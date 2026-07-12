# Handoff Fase 2a: estado da extração de teses (2026-07-11)

Documento de retomada. Escrito para uma próxima sessão sem contexto, inclusive
com modelo mais barato. Tudo aqui foi verificado contra o repositório e o
relatório de rodada, não é memória de conversa.

## Onde a extração parou

**Meta D.1 batida na baseline pós ADR-005** (rodada de 2026-07-12 03:25 UTC,
relatório local em `apps/api/.eval_out/run-20260712-032545.json`, diretório
não versionado):

- Precision global: **0.763** | Recall global: **0.882** (meta: P>=0.70, R>=0.80)
- Denominador: 23 peças autorais, 212 teses (sentenças 005/025 fora, ADR-004)
- Classificação: 25/25
- Por tipo (P/R): contestação 0.833/0.923; inicial 0.730/0.867; recurso 0.762/0.842
- Custo da rodada: 278k tokens entrada / 68k saída (~US$ 1,24 no preço
  introdutório do claude-sonnet-5)

**ATENÇÃO: esses números NÃO são comparáveis com as rodadas anteriores
(0.529 e 0.674 de recall).** O ADR-005 mudou a unidade de contagem e o
denominador (227 -> 212 teses). Esta é a baseline nova; comparações valem
daqui pra frente.

O que foi feito nesta sessão (commits `abed09e`, `4767180`, `3060f64`):

1. **ADR-005** (`docs/decisions/2026-07-11-adr-005-individuacao-de-tese-por-pedido.md`):
   tese individua-se pelo pedido, não pelo fundamento. 6 sub-regras + 2 vetos
   (juros = pedido implícito, não é tese; contagem sensível à redação da peça).
2. **15 gabaritos corrigidos** (`tests/fixtures/ingestion/synthetic/gabaritos.json`):
   justificativa peça a peça no corpo do commit `4767180`.
3. **Prompt `extract_theses` alinhado ao ADR**
   (`config/areas/trabalhista/prompts/extract_theses.md`).

## Peças ainda abaixo da meta (7) e a causa dominante de cada uma

| Peça | P | R | Causa dominante |
|---|---|---|---|
| 001 | 0.69 | 0.90 | Causa E |
| 002 | 0.58 | 0.70 | Causa E + resíduo B (funde parcela com reflexos) |
| 006 | 0.67 | 0.55 | Resíduo B (bloco de verbas não dividido; peça de qualidade ruim) |
| 007 | 0.64 | 1.00 | Causa E |
| 011 | 0.57 | 0.80 | Possível erro de GABARITO (ver decisões pendentes) |
| 022 | 0.38 | 0.75 | Resíduo B inverso (divide razões recursais por fundamento) |
| 023 | 0.64 | 1.00 | Resíduo B inverso na defesa + possível componente de gabarito |

## Resíduos, com quem resolve cada um

### Causa E: over-extração de requerimentos de mero expediente (CONSERTO DE EXECUÇÃO, modelo barato basta)

Efeito colateral do prompt novo: ao mandar extrair requerimentos com fundamento
próprio (que fechou a antiga Causa A), o modelo passou a extrair TAMBÉM os que
o ADR-005 exclui. ~15 falsos positivos, motivo dominante de 001, 002 e 007.
Evidência (replay do cache): "Liquidação estimativa dos pedidos", "Juízo 100%
Digital", "Interesse na conciliação" extraídos em 001/002/006/007;
"Notificações" (002) e "Juros e correção" (006, 011) extraídos APESAR de o
prompt já excluí-los; "Exibição de documentos" extraída em 001/007 onde o
gabarito não tem essa tese.

Conserto: na regra 5 do prompt `extract_theses`, transformar a exclusão em
lista explícita e fechada (notificação, ofícios, protesto por provas, juros e
correção, liquidação estimativa/IN 41, juízo 100% digital, interesse na
conciliação) e reforçar que exclusão vence a regra 4 em caso de dúvida.
Exibição de documentos: só é tese quando pede inversão do ônus (002/018 contam,
001/007 não), vale um exemplo no prompt.

### Resíduo B: granularidade nos dois sentidos (CONSERTO DE EXECUÇÃO)

- Sentido "funde demais": 002 extrai "periculosidade e reflexos" e "HE e
  reflexos" como teses únicas (gabarito separa reflexos); 006 (qualidade ruim)
  extrai o bloco de verbas inteiro como uma tese apesar de a seção V.1
  individualizar com valores (4 fn, é o motivo do R=0.55).
- Sentido "divide demais" (vira FP): 022 extraiu 5 sub-teses da rescisão
  indireta seguindo as subseções por fundamento das razões recursais, contra a
  tese única do gabarito (P=0.38); 023 dividiu a defesa das verbas por verba
  contra o bloco do gabarito.

Conserto: exemplos no prompt (um negativo de razões recursais divididas por
fundamento, um positivo de verbas individualizadas com valor = teses
separadas). O modelo tende a seguir a estrutura de subseções do texto; o
prompt precisa dizer explicitamente que a régua é o pedido, não o título.

### Duas decisões de gabarito PENDENTES (SÃO DA STEPHANIE, não consertar sem ela)

1. **011**: gabarito tem "Verbas rescisórias com salário correto" em bloco
   (li só o rol, item f.ii genérico), mas o corpo da peça aparentemente
   individualiza as verbas. Pelo veto 2 do ADR-005 (contagem sensível à
   redação), se o corpo individualiza, o gabarito deveria DIVIDIR, e os 5
   "falsos positivos" do extrator estariam certos. Verificar o corpo da 011 e
   decidir.
2. **023**: gabarito tem "Inexistência das verbas rescisórias incompatíveis
   com justa causa" em bloco, mas a contestação ataca verba por verba, e os
   capítulos atacados são individuais no gabarito da inicial 010. Pela
   sub-regra 5 (espelho), decidir se a defesa individualiza junto.

Se as duas decisões forem "dividir", os P de 011 e 023 sobem sem tocar em
prompt. São mudanças de gabarito + rodada nova (paga) pra medir.

### Causa C: teses só-pedido (DECISÃO DE DESENHO, discutir antes)

~3 fn restantes: liberação de guias (001, 006), inversão dos ônus (022).
Vivem só na seção de pedidos; `pair_pedidos` anexa pedidos a teses existentes,
nunca cria tese nova (`apps/api/src/iajuridica_api/ingestion/extract.py`).
Consertar exige mudar o desenho do pipeline (ex.: extração leve sobre
`dos_pedidos` para pedidos órfãos). Custo/benefício baixo agora (3 fn);
registrado pra não esquecer.

### Fechadas (não reabrir sem evidência nova)

- Causa A (requerimentos/pressupostos devolvendo lista vazia): fechada pelo
  prompt novo. Justiça gratuita e admissibilidade recursal extraídas em tudo.
- Causa D (015, argumentação das alíneas dentro de "Dos fatos"): fechada no
  efeito pela fusão das alíneas no gabarito (015 em R=0.92).

## Próximos passos, em ordem

1. **Atacar Causa E** no prompt `extract_theses` (lista de exclusão fechada +
   exemplo da exibição de documentos). Execução pura, modelo barato basta.
   Rodar as 25 depois (~US$ 1-2) e comparar com a baseline 0.763/0.882.
2. **Junto ou em seguida: resíduo B** (dois exemplos no prompt, ver acima).
   Também execução pura. Atenção: mudar o prompt invalida o cache das chamadas
   de extração; classificação e segmentação continuam cacheadas.
3. **Decisões de gabarito 011 e 023** (da Stephanie) quando ela revisar.
4. **Seguir o plano da fase: Tarefa 10 (vinculação de jurisprudência)** e
   **Tarefa 11 (agrupamento de teses, prompt `group_theses` já existe na
   config)**. O campo `citacoes` das teses candidatas hoje é sempre vazio
   (reservado pra Tarefa 10, ver docstring de `extract.py`).

## Ferramentas úteis desta sessão

- **Replay grátis do cache**: o pipeline é reproduzível a custo zero com um
  provider que só lê `apps/api/.eval_out/llm_cache/` (chave = sha256 de
  `{model_alias, prompt, max_tokens, temperature}`, ver
  `apps/api/src/iajuridica_api/llm/caching.py`). Foi assim que todos os
  diagnósticos desta sessão foram feitos sem gastar API. O script vive no
  scratchpad da sessão (não versionado); é curto e fácil de recriar: provider
  cache-only que levanta erro em miss + chamar `classify_piece`,
  `segment_piece`, `extract_theses` por peça e imprimir extraídas x gabarito.
- **Rodada completa**: carregar as vars de `apps/api/.env.local` no ambiente e
  `python -m iajuridica_api.evalharness run` (aceita `--only 001,002`).
  O runner NÃO carrega o `.env.local` sozinho.
- **Testes locais** (sem API): `python -m pytest apps/api/tests -q` com o
  venv de `apps/api/.venv`. Um teste é skipped sem API key, é esperado.
