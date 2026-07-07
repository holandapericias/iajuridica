# Plano de implementação - Fase 2a: núcleo do pipeline de ingestão + avaliação offline

**Data:** 7 de julho de 2026
**Versão:** 1
**Baseado em:** `docs/specs/2026-04-22-memoria-profissional-juridica-mvp-design-v2.md` (§3.4), `docs/plans/2026-04-22-memoria-profissional-juridica-mvp-implementation-plan-v1.md` (Fase 2 e risco D.1), diagnóstico do repositório de 2026-07-07
**Status:** aprovado em 2026-07-07 (revisão da Stephanie) com dois ajustes aplicados: (1) as 2 sentenças saem explicitamente do denominador das métricas de extração, universo = 23 peças autorais; (2) agrupamento é medido e reportado na baseline SEM meta como portão de conclusão, a meta vira decisão informada pós-baseline.
**Escopo deste documento:** Fase 2a, conforme ADR-002: núcleo do pipeline de ingestão (classificação, segmentação, extração de teses, vinculação de jurisprudência, agrupamento) + harness de avaliação offline contra o corpus sintético de 25 peças.
**Fora do escopo:** Fase 2b (worker, upload, tela de revisão, persistência), banco de dados, auth, variantes de tese (sem ground truth no corpus), fidelidade de estilo.

> **Para executores agênticos:** REQUIRED SUB-SKILL: usar `superpowers:subagent-driven-development` (recomendado) ou `superpowers:executing-plans` para implementar tarefa a tarefa. Passos usam checkboxes (`- [ ]`).

**Goal:** um comando (`make eval-ingestion`) que roda o pipeline completo sobre as 25 peças sintéticas e emite relatório de precision/recall contra `gabaritos.json`, com o pipeline atingindo as metas do risco D.1 do plano v1.

**Arquitetura:** o pipeline vive em `iajuridica_api/ingestion/` como biblioteca pura (texto + `AreaConfig` entram, teses candidatas saem), sem dependência de banco, fila ou HTTP. LLM fica atrás de um Protocol em `iajuridica_api/llm/` com cache em disco. O harness de avaliação vive em `iajuridica_api/evalharness/` e é a única parte que conhece o gabarito.

**Stack:** Python 3.12, Pydantic v2, SDK `anthropic` (novo), pytest. Nenhuma dependência de infraestrutura nova.

## Restrições globais

Valem para todas as tarefas deste plano (herdadas do spec §8 e do repo):

- Nenhum literal trabalhista (`Reclamante`, `CLT`, `TST`, nomes de seções de peça) em código sob `apps/`. Tudo vem de `config/areas/trabalhista/`.
- Schema Pydantic da config permanece `extra="forbid"`, `frozen=True`. Campo novo entra no schema antes de entrar no YAML.
- `mypy --strict` e `ruff check` verdes em todo commit (CI já cobra).
- Nenhuma chamada LLM real no CI. Testes que precisam de LLM usam `FakeProvider` ou são marcados `@pytest.mark.llm` e pulados sem `ANTHROPIC_API_KEY`.
- O pipeline nunca vê `gabaritos.json` nem o frontmatter dos fixtures. Só o harness vê. (Anti data leakage: o corpo markdown da peça é a única entrada do pipeline.)
- Commits pequenos e descritivos, um por tarefa no mínimo.

---

# PARTE 1 - As três decisões em aberto

Cada decisão está destacada pra veto. Se você vetar A, B ou C, as tarefas afetadas estão indicadas.

---

## DECISÃO A - Métrica de match saída-vs-gabarito

> **DECIDIDO: matcher em dois estágios, determinístico primeiro, LLM-judge como fallback, com cache persistente e auditoria humana obrigatória antes de confiar nos números.**

**Como funciona:**

1. **Estágio 1 (determinístico, grátis):** normalização (minúsculas, sem acentos, sem pontuação) + tabela de aliases mantida à mão em `evalharness/aliases.yaml` (ex: "horas extraordinárias" -> "horas extras"). Resolve os casos óbvios e é 100% reproduzível.
2. **Estágio 2 (LLM-judge, só para o resíduo):** para cada peça, uma única chamada batched recebe a lista de teses extraídas não-resolvidas + a lista de teses do gabarito não-resolvidas, e devolve um pareamento 1:1 com justificativa por par, em JSON. Restrição 1:1: cada tese do gabarito casa com no máximo uma extraída (evita inflar recall). Resultado vai pro cache em disco, chaveado por hash do par: reexecuções são grátis e determinísticas.
3. **Auditoria (gate):** antes de qualquer número de precision/recall ser tratado como real, uma amostra de no mínimo 30 julgamentos do judge (misturando aceitos e rejeitados) é revisada por humano. Concordância abaixo de 90% bloqueia: revisa o prompt do judge e re-audita.

**Por que não as alternativas:**

- **Só regras/fuzzy:** "Reforma quanto ao adicional de periculosidade" vs "adicional de periculosidade indevido" é o caso normal, não a exceção. Regras quebram no caso normal e a manutenção da tabela de aliases viraria o trabalho principal.
- **Só embedding + threshold:** exige calibrar um threshold contra um conjunto rotulado de pares match/não-match que não existe (problema de bootstrap). Um threshold errado corrompe as métricas silenciosamente, que é o pior modo de falha possível pra um eval que existe pra dar confiança. E hoje não há provider de embedding no repo.
- **Só LLM-judge:** funciona, mas paga LLM até pra "Justiça gratuita" == "Justiça gratuita". O estágio determinístico corta custo e dá um chão reproduzível.

**Trade-off assumido:** o judge é Claude julgando saída de Claude. O risco de circularidade é real mas limitado, porque a tarefa do judge (nomes de teses são a mesma coisa?) é muito mais fácil que a tarefa avaliada (extrair teses de peça de 20k chars), e a auditoria humana de 30 pares é o freio. O custo é uma tarefa a mais (Tarefa 6) e a dependência das métricas num prompt a mais.

**Se vetada:** afeta Tarefas 6 e 12.

---

## DECISÃO B - As duas sentenças do corpus

> **DECIDIDO: sentença vira tipo de peça configurado com `authorship: juizo`. O pipeline classifica sentenças corretamente e NÃO extrai teses delas na Fase 2a. As duas sentenças do corpus são teste negativo do classificador. O campo `decisoes_esperadas` do gabarito fica reservado, sem consumidor, até uma fase futura de enriquecimento.**

**Fundamento:**

- O spec (§2.2, §3) é claro: o acervo é composto de peças que o advogado escreveu, e tese é unidade do trabalho do advogado. Sentença não é peça autoral, não gera tese, e o spec nunca define comportamento de ingestão pra ela.
- Mas sentenças VÃO aparecer em uploads reais (advogado sobe a pasta do processo inteira). Ignorar a existência delas seria pior: o pipeline precisa reconhecê-las pra não extrair "teses" do texto de um juiz e poluir o banco do advogado. Por isso a configuração existe (`sentenca.yaml` com `authorship: juizo`) e a regra do motor é genérica: extração só roda em peça com `authorship: advogado`. A regra passa no checklist do §8 ("seria verdade pra previdenciário? família?"): sim, toda área tem decisões judiciais no meio do acervo.
- O que uma fase futura pode fazer com sentenças (vincular resultado deferido/indeferido às teses, enriquecer jurisprudência) fica registrado no ADR-004 como possibilidade, não como compromisso. O gabarito das peças 005 e 025 (`decisoes_esperadas`) permanece no arquivo pra esse uso futuro.

**Consequência prática na Fase 2a:** as métricas de extração são computadas sobre as 23 peças autorais. As sentenças contribuem só pra métrica de classificação (2 de 25) e pro critério "0 teses extraídas de peça `juizo`".

**Se vetada:** afeta Tarefas 1, 2, 7 e a Decisão C.

---

## DECISÃO C - Critério objetivo de "Fase 2a concluída"

> **DECIDIDO: a Fase 2a está concluída quando todos os itens abaixo forem verdadeiros, verificáveis por comando ou por artefato commitado.**

**Bloqueantes com base no plano v1 (D.1):**

1. `make eval-ingestion` executa o pipeline completo (classificação -> segmentação -> extração -> jurisprudência -> agrupamento) sobre as 25 peças e emite relatório com precision/recall por tipo de peça, por categoria de tese e por `qualidade_redacional`, mais tokens e custo estimado da rodada.
2. **Detecção de teses nas 23 peças autorais: precision >= 70% e recall >= 80%** (números do D.1), medidos pelo matcher da Decisão A APÓS a auditoria de 30 pares passar com concordância >= 90%.
3. **Classificação de tipo de peça: 25/25**, incluindo as 2 sentenças classificadas como `sentenca` e com 0 teses extraídas.
4. **Robustez: as 25 peças processam sem erro fatal**, incluindo as 4 de qualidade ruim (006, 016, 019, 025) e as 2 órfãs (012, 017). Precision/recall menores nas peças ruins são esperados e aceitáveis (README do corpus), desde que a média global cumpra o item 2.

**Bloqueante com meta proposta por mim (D.1 não dá número; aprovada na revisão de 2026-07-07):**

5. **Vinculação de jurisprudência: recall >= 70%** das citações listadas no gabarito, atribuídas à tese correta, computado só sobre teses corretamente detectadas (pra não punir duas vezes o mesmo erro de extração). Racional do número: vincular citação a tese já detectada é tarefa mais fácil que extração, mas o corpus tem formatos deliberadamente sujos (peça 016), então repliquei o piso de precision do D.1.

**Medido e reportado, SEM meta como portão (ajuste da revisão de 2026-07-07):**

6. **Agrupamento inter-peças:** o harness computa precision/recall sobre pares de teses de peças diferentes que compartilham nome canônico no gabarito, e o número entra no relatório baseline. Nenhum valor bloqueia a conclusão da Fase 2a. A meta de agrupamento vira decisão informada DEPOIS da baseline, registrada como emenda a este plano ou ADR próprio. (Motivo do veto à meta fixa: o valor anterior de 70% era chute sem base em D.1.)

**Bloqueantes de engenharia:**

7. CI verde sem nenhuma chamada LLM; testes unitários cobrindo: schema estendido, loader, corpus loader do harness, estágio determinístico do matcher, regex de jurisprudência, e o pipeline inteiro com `FakeProvider`.
8. ADRs 001 a 004 com status "aceito" em `docs/decisions/`.
9. Relatório da rodada final (JSON + resumo) commitado como baseline em `docs/eval/`.

**Explicitamente NÃO exigido pra concluir a Fase 2a:** segmentação com métrica própria (não há ground truth; ela é avaliada indiretamente pela extração), detecção de variantes (§2.5, sem ground truth), qualidade do recorte do fragmento e pareamento fragmento-pedido (gabarito não tem texto esperado), qualquer coisa de Fase 2b.

---

# PARTE 2 - Plano de implementação

## 2.1 Decisões de arquitetura (com o porquê)

**Pipeline em `apps/api/src/iajuridica_api/ingestion/`, como biblioteca pura.** Irmão de `area_config/`. Recebe `AreaConfig` injetado (fronteira B.2 do plano v1: o pipeline conhece a área só via config). Nenhuma função do pipeline abre arquivo de fixture, conhece HTTP ou toca banco: assinatura de entrada é `(texto: str, area: AreaConfig, llm: LLMProvider)`. Isso é o que torna a Fase 2b uma questão de plugar worker/DB em volta, sem reescrever o núcleo.

**Provider LLM em `apps/api/src/iajuridica_api/llm/`, atrás de um Protocol.** O plano v1 (A.4) exige abstração de provider. Três implementações: `AnthropicProvider` (real), `CachingProvider` (decora qualquer provider com cache em disco chaveado por hash de modelo+prompt+params), `FakeProvider` (dict prompt->resposta, pra testes). O cache serve a dois propósitos: custo (iterar prompt de extração não repaga as etapas não alteradas) e determinismo do eval. Os aliases de modelo da config (`claude-sonnet`, `claude-opus` em `area.yaml`) são resolvidos pra IDs concretos dentro do módulo `llm/` via variáveis de ambiente, mantendo a config de área agnóstica de vendor.

**Harness em `apps/api/src/iajuridica_api/evalharness/`, dentro do pacote.** Alternativas consideradas: diretório solto `apps/api/eval/` (imports e mypy viram gambiarra) ou `tools/` na raiz (fora do venv e do CI da api). Dentro do pacote, o harness roda com `python -m iajuridica_api.evalharness`, é tipado pelo mesmo mypy strict e testado pelo mesmo pytest. Custo: código de avaliação viaja no pacote do produto, o que é irrelevante no MVP (o pacote não é distribuído). O harness é o ÚNICO módulo autorizado a ler `tests/fixtures/ingestion/synthetic/` e o gabarito.

**Prompts em `config/areas/trabalhista/prompts/*.md`, carregados pelo loader.** Já era a decisão A.9 do plano v1. O loader ganha carga de prompts como ganhou piece_types: convenção de diretório, chave = nome do arquivo. O módulo `ingestion/` valida na construção que as chaves de que precisa existem (validação fica no consumidor, não no loader, pra manter o loader genérico).

**Relatórios de eval:** saída de cada rodada vai pra `apps/api/.eval_out/` (gitignored). O baseline final (Decisão C item 9) é copiado manualmente pra `docs/eval/` num commit.

## 2.2 Mapa de arquivos

```
config/areas/trabalhista/
├── area.yaml                          (modificar: nada por ora; aliases de modelo ficam)
├── jurisprudence_sources.yaml         (criar - Tarefa 2)
├── piece_types/
│   ├── peticao_inicial.yaml           (existe)
│   ├── contestacao.yaml               (criar - Tarefa 2)
│   ├── recurso_ordinario.yaml         (criar - Tarefa 2)
│   └── sentenca.yaml                  (criar - Tarefa 2)
└── prompts/
    ├── classify_piece.md              (criar - Tarefa 3)
    ├── extract_piece_structure.md     (criar - Tarefa 3)
    ├── extract_theses.md              (criar - Tarefa 3)
    ├── extract_jurisprudence.md       (criar - Tarefa 3)
    └── group_theses.md                (criar - Tarefa 3)

apps/api/src/iajuridica_api/
├── area_config/
│   ├── schema.py                      (modificar - Tarefa 1)
│   └── loader.py                      (modificar - Tarefa 1)
├── llm/                               (criar - Tarefa 4)
│   ├── __init__.py
│   ├── provider.py                    (Protocol + FakeProvider)
│   ├── anthropic_provider.py
│   ├── caching.py
│   └── json_utils.py                  (parse de resposta JSON com 1 retry)
├── ingestion/                         (criar - Tarefas 7 a 11)
│   ├── __init__.py
│   ├── models.py                      (contratos de dados - Tarefa 7)
│   ├── classify.py                    (Tarefa 7)
│   ├── segment.py                     (Tarefa 8)
│   ├── extract.py                     (Tarefa 9)
│   ├── jurisprudence.py               (Tarefa 10)
│   ├── grouping.py                    (Tarefa 11)
│   └── pipeline.py                    (orquestra as etapas - Tarefa 11)
└── evalharness/                       (criar - Tarefas 5, 6, 12)
    ├── __init__.py
    ├── __main__.py                    (CLI)
    ├── corpus.py                      (Tarefa 5)
    ├── matcher.py                     (Tarefa 6)
    ├── aliases.yaml                   (Tarefa 6)
    ├── metrics.py                     (Tarefa 12)
    └── report.py                      (Tarefa 12)

apps/api/tests/
├── test_area_config_loader.py         (modificar - Tarefas 1, 2, 3)
├── test_llm_provider.py               (criar - Tarefa 4)
├── test_evalharness_corpus.py         (criar - Tarefa 5)
├── test_evalharness_matcher.py        (criar - Tarefa 6)
├── test_ingestion_classify.py         (criar - Tarefa 7)
├── test_ingestion_segment.py          (criar - Tarefa 8)
├── test_ingestion_extract.py          (criar - Tarefa 9)
├── test_ingestion_jurisprudence.py    (criar - Tarefa 10)
└── test_ingestion_pipeline.py         (criar - Tarefa 11)

docs/eval/                             (criar - Tarefa 12: baseline)
Makefile                               (modificar - Tarefa 12: alvo eval-ingestion)
apps/api/pyproject.toml                (modificar - Tarefa 4: dep anthropic; marker llm)
```

## 2.3 Contratos de dados do pipeline

Definidos na Tarefa 7 (`ingestion/models.py`) e consumidos por todas as etapas. Reproduzidos aqui porque são a interface entre tarefas:

```python
from pydantic import BaseModel

class Citacao(BaseModel):
    fonte_id: str            # id declarado em jurisprudence_sources.yaml (ex: "sumula_tst")
    referencia: str          # forma normalizada (ex: "Súmula 331 TST")
    trecho: str | None = None

class TeseCandidata(BaseModel):
    titulo: str
    fragmento: str           # texto do bloco argumentativo
    pedido: str | None = None
    fixed_part_id: str       # de qual parte fixa veio
    fundamentos: list[str] = []      # ex: ["art. 193 CLT"]
    citacoes: list[Citacao] = []

class Segmento(BaseModel):
    fixed_part_id: str
    start: int               # offset de caractere no texto da peça
    end: int

class ResultadoIngestao(BaseModel):
    piece_type_id: str
    authorship: str          # "advogado" | "juizo"
    segmentos: list[Segmento]
    teses: list[TeseCandidata]      # vazio quando authorship == "juizo"

class GrupoDeTeses(BaseModel):
    membros: list[tuple[int, int]]  # (índice da peça no lote, índice da tese na peça)
    titulo_canonico: str
```

## 2.4 Etapas do pipeline em ordem de dependência

Resumo antes das tarefas detalhadas. "Testada contra o corpus" = via harness com LLM real (fora do CI); "testada offline" = pytest com `FakeProvider` (no CI).

| # | Etapa | Entrada | Saída | Como é testada |
|---|---|---|---|---|
| 1 | Estender schema de config | - | `authorship`, `prompts`, `jurisprudence_sources` no schema | pytest (loader) |
| 2 | Configs dos 3 piece_types + fontes de jurisprudência | análise estrutural | 4 YAMLs | pytest (invariantes por tipo) |
| 3 | Prompts iniciais | análise estrutural | 5 arquivos .md | carga via loader (pytest); qualidade só na Tarefa 12 |
| 4 | Módulo llm/ | - | Protocol + 3 providers | pytest (Fake, cache); 1 teste `@llm` de fumaça |
| 5 | Corpus loader do harness | fixtures + gabarito | objetos tipados das 25 peças | pytest (contagens, ids, schemas dos 3 tipos de gabarito) |
| 6 | Matcher | teses extraídas + gabarito | pareamento 1:1 + TP/FP/FN | pytest (estágio 1); auditoria humana (estágio 2) |
| 7 | Classificação de tipo de peça | texto cru | `piece_type_id` | offline com Fake; corpus: 25/25 contra frontmatter `tipo` |
| 8 | Segmentação | texto + fixed_parts do tipo | `list[Segmento]` | offline com Fake; corpus: smoke checks (cobertura, sem overlap) |
| 9 | Extração de teses | segmentos `receives_theses` | `list[TeseCandidata]` | offline com Fake; corpus: precision/recall vs gabarito (métrica principal) |
| 10 | Jurisprudência | fragmentos + fontes da config | `citacoes` por tese | pytest (regex); corpus: recall de vinculação |
| 11 | Agrupamento inter-peças + orquestrador | teses de N peças | `list[GrupoDeTeses]` | offline com Fake; corpus: pares canônicos |
| 12 | Métricas, relatório, baseline, iteração | tudo | `make eval-ingestion` + baseline | é o próprio teste; loop até Decisão C |

## 2.5 Tarefas

### Tarefa 1: estender o schema de config

**Files:**
- Modify: `apps/api/src/iajuridica_api/area_config/schema.py`
- Modify: `apps/api/src/iajuridica_api/area_config/loader.py`
- Modify: `apps/api/src/iajuridica_api/area_config/__init__.py` (reexportar novos tipos)
- Test: `apps/api/tests/test_area_config_loader.py`

**Interfaces:**
- Produces: `Authorship` (StrEnum: `ADVOGADO = "advogado"`, `JUIZO = "juizo"`); `PieceType.authorship: Authorship` (default `ADVOGADO`); `JurisprudenceSource(id: Slug, label: str, patterns: list[str])`; `AreaConfig.jurisprudence_sources: list[JurisprudenceSource]` (default vazio); `AreaConfig.prompts: dict[str, str]` (chave = stem do arquivo, valor = conteúdo).

- [ ] **Passo 1: testes falhando**

```python
def test_piece_type_authorship_default_advogado(real_areas_root: Path) -> None:
    cfg = load_area_by_slug("trabalhista", areas_root=real_areas_root)
    assert cfg.piece_types["peticao_inicial"].authorship == Authorship.ADVOGADO


def test_carrega_prompts_do_diretorio(tmp_path: Path) -> None:
    area_dir = tmp_path / "x"
    area_dir.mkdir()
    (area_dir / "area.yaml").write_text(_area_yaml_minimo(), encoding="utf-8")
    (area_dir / "prompts").mkdir()
    (area_dir / "prompts" / "extract_theses.md").write_text("PROMPT", encoding="utf-8")
    cfg = load_area(area_dir)
    assert cfg.prompts["extract_theses"] == "PROMPT"


def test_carrega_jurisprudence_sources(tmp_path: Path) -> None:
    area_dir = tmp_path / "x"
    area_dir.mkdir()
    (area_dir / "area.yaml").write_text(_area_yaml_minimo(), encoding="utf-8")
    (area_dir / "jurisprudence_sources.yaml").write_text(
        "sources:\n  - { id: sumula_tst, label: Súmula TST, patterns: ['S[úu]mula\\s+n?\\.?[º°]?\\s*\\d+'] }\n",
        encoding="utf-8",
    )
    cfg = load_area(area_dir)
    assert cfg.jurisprudence_sources[0].id == "sumula_tst"
```

- [ ] **Passo 2: rodar e ver falhar** (`cd apps/api && .venv/Scripts/python -m pytest tests/test_area_config_loader.py -v`; esperado: falha por atributo/import inexistente)
- [ ] **Passo 3: implementar.** Em `schema.py`: enum `Authorship`, campo em `PieceType`, classe `JurisprudenceSource`, campos novos em `AreaConfig`. Em `loader.py`: após carregar piece_types, ler `prompts/*.md` (se o diretório existir) pra `area_data["prompts"]` e `jurisprudence_sources.yaml` (se existir; formato `{sources: [...]}`) pra `area_data["jurisprudence_sources"]`, com os mesmos erros claros do padrão atual (`AreaConfigError` nomeando o arquivo culpado). Regex inválida em `patterns` deve falhar no load (validator que tenta `re.compile`), não em runtime do pipeline.
- [ ] **Passo 4: rodar testes, mypy e ruff; tudo verde**
- [ ] **Passo 5: commit** (`feat(area-config): authorship, prompts e fontes de jurisprudencia no schema`)

### Tarefa 2: configs de contestação, recurso, sentença e fontes de jurisprudência

**Files:**
- Create: `config/areas/trabalhista/piece_types/contestacao.yaml`
- Create: `config/areas/trabalhista/piece_types/recurso_ordinario.yaml`
- Create: `config/areas/trabalhista/piece_types/sentenca.yaml`
- Create: `config/areas/trabalhista/jurisprudence_sources.yaml`
- Test: `apps/api/tests/test_area_config_loader.py`

**Interfaces:**
- Consumes: schema da Tarefa 1.
- Produces: `cfg.piece_types` com 4 tipos; `cfg.jurisprudence_sources` com fontes: `sumula_tst`, `oj_sdi1`, `sumula_stf`, `tema_stf`, `adi_adc_stf`, `acordao_trt`, `acordao_tst_rr`. Ids exatos importam: `jurisprudence.py` (Tarefa 10) e o gabarito usam esses formatos.

Estruturas derivadas da análise estrutural (`docs/research/2026-05-07-analise-estrutural-pecas-trabalhistas.md`). `contestacao.yaml`: `cabecalho`, `identificacao`, `preliminares` (receives_theses: true, fragmento_argumentativo), `do_merito` (true, fragmento_argumentativo), `dos_pedidos` (true, pedido), `fecho`. `recurso_ordinario.yaml`: `cabecalho`, `identificacao`, `pressupostos_recursais` (true, fragmento_argumentativo), `das_razoes` (true, fragmento_argumentativo), `dos_pedidos` (true, pedido), `fecho`. `sentenca.yaml`: `authorship: juizo`; `cabecalho`, `relatorio`, `fundamentacao`, `dispositivo` (todos receives_theses: false).

Nota honesta: duas partes com `thesis_component: fragmento_argumentativo` na mesma peça (preliminares + mérito) é situação que o schema atual permite e a peticao_inicial não tinha. O gabarito trata preliminares como teses (categoria `preliminar`), então extração precisa rodar nas duas. Nenhuma mudança de schema é necessária, mas o teste de invariantes deve fixar isso.

- [ ] **Passo 1: testes falhando** (asserts: 4 piece_types carregados; `sentenca` com `authorship == JUIZO` e nenhuma parte `receives_theses`; contestação e recurso com >= 2 partes de fragmento e 1 de pedido; fontes de jurisprudência com os 7 ids)
- [ ] **Passo 2: ver falhar**
- [ ] **Passo 3: escrever os 4 YAMLs.** Padrões de regex das fontes derivados dos formatos do gabarito ("Súmula N TST", "OJ N SDI-1", "Tema N STF (ARE N)", "ADI N STF", "ADCs N e N STF", "IN N/AAAA TST"): conferir contra os valores reais em `gabaritos.json` antes de fechar (a peça 016 tem formatos sujos de propósito; regex cobre o formato canônico, o LLM da Tarefa 10 cobre o sujo).
- [ ] **Passo 4: verde**
- [ ] **Passo 5: commit** (`feat(config): piece types de contestacao, recurso e sentenca + fontes de jurisprudencia`)

### Tarefa 3: prompts iniciais

**Files:**
- Create: `config/areas/trabalhista/prompts/classify_piece.md`, `extract_piece_structure.md`, `extract_theses.md`, `extract_jurisprudence.md`, `group_theses.md`
- Test: `apps/api/tests/test_area_config_loader.py` (as 5 chaves carregam e são não-vazias)

**Interfaces:**
- Produces: `cfg.prompts` com as 5 chaves. Cada prompt é template com placeholders `{...}` preenchidos via `str.format` pelo módulo que o consome (documentar os placeholders no topo de cada arquivo).

Conteúdo inicial de cada prompt: instrução de papel, contrato de saída JSON exato (espelhando os modelos da seção 2.3), e as regras anti-alucinação do plano v1 D.4 ("use apenas o conteúdo fornecido"). O texto definitivo é iterado empiricamente na Tarefa 12 contra o corpus; o desta tarefa precisa ser completo o bastante pra primeira rodada, não ótimo. Regra anti-overfitting: é proibido copiar nomes canônicos do gabarito pra dentro dos prompts como exemplos; exemplos few-shot, se necessários, usam teses inventadas que não estão no corpus (senão a métrica mede memorização, não extração).

- [ ] Escrever os 5 prompts, teste de carga, verde, commit (`feat(config): prompts iniciais do pipeline de ingestao`)

### Tarefa 4: módulo llm/

**Files:**
- Create: `apps/api/src/iajuridica_api/llm/{__init__,provider,anthropic_provider,caching,json_utils}.py`
- Modify: `apps/api/pyproject.toml` (dep `anthropic>=0.40`; `[tool.pytest.ini_options] markers = ["llm: chamadas reais, exige ANTHROPIC_API_KEY"]`)
- Test: `apps/api/tests/test_llm_provider.py`

**Interfaces:**
- Produces:

```python
class LLMProvider(Protocol):
    def complete(self, *, prompt: str, model_alias: str,
                 max_tokens: int = 4096, temperature: float = 0.0) -> LLMResponse: ...

class LLMResponse(BaseModel):
    text: str
    input_tokens: int
    output_tokens: int

class FakeProvider:            # respostas por substring do prompt; erro se nada casa
    def __init__(self, responses: dict[str, str]) -> None: ...

class CachingProvider:         # cache JSON em disco; chave sha256(model_alias, prompt, params)
    def __init__(self, inner: LLMProvider, cache_dir: Path) -> None: ...

class AnthropicProvider:       # resolve alias -> id concreto via env LLM_MODEL_<ALIAS>
    ...

def parse_json_block(text: str) -> Any:   # extrai JSON de resposta; 1 tentativa de reparo; senão LLMJsonError
```

- Contadores de tokens acumulam no provider (`.usage_total`) pro relatório de custo (D.5 do plano v1).

- [ ] TDD normal (testes com Fake e com cache em `tmp_path`: segunda chamada idêntica não chama o inner; chave muda se prompt muda), 1 teste `@pytest.mark.llm` de fumaça contra a API real, commit (`feat(llm): abstracao de provider com cache e fake`)

### Tarefa 5: corpus loader do harness

**Files:**
- Create: `apps/api/src/iajuridica_api/evalharness/{__init__,corpus}.py`
- Test: `apps/api/tests/test_evalharness_corpus.py`

**Interfaces:**
- Produces:

```python
class FixturePiece(BaseModel):
    id: str                    # "001"
    tipo: str                  # frontmatter (ground truth de classificação)
    qualidade: str
    orfa: bool
    body: str                  # markdown SEM frontmatter (única parte que o pipeline vê)

class GabaritoTese(BaseModel):
    nome: str
    categoria: str
    natureza: str | None = None
    fundamento_legal: list[str] = []
    jurisprudencia_citada: list[str] = []
    tem_calculo_monetario: bool | None = None

class GabaritoPeca(BaseModel):
    id: str
    tipo: str
    teses: list[GabaritoTese]          # vazio pra sentenças
    decisoes_brutas: list[dict] | None # 005/025, preservado sem consumo (Decisão B)

def load_corpus(root: Path) -> list[FixturePiece]: ...
def load_gabaritos(path: Path) -> dict[str, GabaritoPeca]: ...
```

- Parse de frontmatter: split manual por `---` (sem dependência nova). Campos ad hoc das sentenças (`valor_deferido`, `percentual_autora` etc, fora das convenções do `_meta`) ficam em `decisoes_brutas` sem validação estrita: o diagnóstico mostrou que o schema deles é irregular e a Fase 2a não os consome.

- [ ] TDD (asserts contra fatos conhecidos do corpus: 25 peças; ids 001-025; 13 iniciais/7 contestações/3 recursos/2 sentenças; 012 e 017 órfãs; gabarito de 001 tem 11 teses; 005 e 025 sem `teses`), verde, commit (`feat(evalharness): loader do corpus sintetico e gabaritos`)

### Tarefa 6: matcher (Decisão A)

**Files:**
- Create: `apps/api/src/iajuridica_api/evalharness/{matcher.py,aliases.yaml}`
- Test: `apps/api/tests/test_evalharness_matcher.py`

**Interfaces:**
- Consumes: `TeseCandidata` (2.3), `GabaritoTese` (Tarefa 5), `LLMProvider` (Tarefa 4).
- Produces:

```python
class MatchResult(BaseModel):
    pares: list[tuple[int, int]]       # (idx extraída, idx gabarito)
    extraidas_sem_par: list[int]       # -> contam como FP
    gabarito_sem_par: list[int]        # -> contam como FN
    origem: dict[tuple[int, int], str] # "deterministico" | "judge"
    justificativas: dict[tuple[int, int], str]

def match_theses(extraidas: list[TeseCandidata], gabarito: list[GabaritoTese],
                 llm: LLMProvider, prompt_judge: str) -> MatchResult: ...
```

- Estágio 1: `_norm()` (minúsculas, NFD sem acentos, sem pontuação) + aliases; match por igualdade normalizada. Estágio 2: uma chamada por peça com as listas residuais, saída JSON 1:1 com justificativa; passa pelo `CachingProvider` naturalmente. O prompt do judge vive em `evalharness/` (hard-coded no módulo), NÃO em `config/`: matcher é ferramenta de avaliação, não comportamento do produto.
- Auditoria (gate da Decisão C item 2): o harness (Tarefa 12) ganha subcomando `audit` que sorteia com seed fixa >= 30 julgamentos do judge (aceitos e rejeitados) e imprime par + justificativa pra revisão humana; o resultado (concordância) é anotado no baseline.

- [ ] TDD do estágio 1 (casos: idêntico, acento/caixa, alias, sem par) e do estágio 2 com `FakeProvider` (resposta JSON canned; restrição 1:1 violada pelo fake deve levantar erro), verde, commit (`feat(evalharness): matcher em dois estagios com auditoria`)

### Tarefa 7: contratos de dados + classificação de tipo de peça

**Files:**
- Create: `apps/api/src/iajuridica_api/ingestion/{__init__,models,classify}.py`
- Test: `apps/api/tests/test_ingestion_classify.py`

**Interfaces:**
- Consumes: `AreaConfig`, `LLMProvider`, prompt `classify_piece`.
- Produces: os modelos da seção 2.3, e:

```python
def classify_piece(text: str, area: AreaConfig, llm: LLMProvider) -> str:
    """Retorna piece_type_id dentre area.piece_types. Levanta IngestionError
    se o LLM devolver id desconhecido (nunca inventa fallback silencioso)."""
```

- O prompt recebe a lista de `(id, label)` dos piece_types da config (nada hard-coded) e os primeiros N caracteres da peça (a identificação está sempre no início; N configurável na chamada, começar com 4000).
- Réplica, contrarrazões, embargos e recurso de revista (tipos do spec §2.2 sem config ainda) ficam de fora: o corpus não os contém e YAGNI. Registrado como pendência da Fase 2b.

- [ ] TDD offline (Fake devolvendo id válido e id inválido), verde, commit (`feat(ingestion): contratos de dados e classificacao de tipo de peca`)

### Tarefa 8: segmentação

**Files:**
- Create: `apps/api/src/iajuridica_api/ingestion/segment.py`
- Test: `apps/api/tests/test_ingestion_segment.py`

**Interfaces:**
- Consumes: `classify_piece`, prompt `extract_piece_structure`, `PieceType.fixed_parts`.
- Produces:

```python
def segment_piece(text: str, piece_type: PieceType, area: AreaConfig,
                  llm: LLMProvider) -> list[Segmento]:
```

- O LLM devolve marcadores textuais (primeira linha de cada parte), o código resolve pra offsets com busca exata e valida: segmentos ordenados, sem overlap, partes desconhecidas rejeitadas. Partes não encontradas são permitidas (peça real nem sempre tem todas): ausência não é erro, é segmento faltante.
- Sem ground truth de segmentação no corpus (diagnóstico): a avaliação no harness é smoke check por peça (fração do texto coberta pelos segmentos >= 60%, toda parte `receives_theses` do tipo encontrada em pelo menos 20 das 23 peças autorais) + inspeção manual de 3 peças na primeira rodada (ver riscos, 2.7). Os números do smoke check são chutes iniciais a recalibrar na primeira rodada; estão aqui pra impedir falha silenciosa, não como meta de qualidade.

- [ ] TDD offline (Fake com marcadores válidos, marcador inexistente no texto, parte fora de ordem), verde, commit (`feat(ingestion): segmentacao por partes fixas`)

### Tarefa 9: extração de teses

**Files:**
- Create: `apps/api/src/iajuridica_api/ingestion/extract.py`
- Test: `apps/api/tests/test_ingestion_extract.py`

**Interfaces:**
- Consumes: `Segmento`, prompt `extract_theses`, `Authorship`.
- Produces:

```python
def extract_theses(text: str, segmentos: list[Segmento], piece_type: PieceType,
                   area: AreaConfig, llm: LLMProvider) -> list[TeseCandidata]:
    """Uma chamada LLM por parte com receives_theses e thesis_component ==
    FRAGMENTO_ARGUMENTATIVO. Pedidos: uma chamada extra sobre a parte de
    componente PEDIDO pra parear pedido a tese por título. Retorna [] se
    piece_type.authorship == JUIZO (Decisão B)."""
```

- Saída JSON por tese: `{titulo, fragmento, fundamentos}`. `fundamentos` extraídos aqui mesmo (o LLM está lendo o fragmento; separar em outra chamada dobraria custo sem ganho). `citacoes` ficam pra Tarefa 10.
- Decisão de granularidade (uma chamada por parte, não por peça) é o risco 3 da seção 2.7; validar com 3 peças antes de rodar as 25.

- [ ] TDD offline (Fake por parte; peça `juizo` retorna vazio; JSON malformado -> `LLMJsonError` propaga), verde, commit (`feat(ingestion): extracao de teses e fundamentos`)

### Tarefa 10: extração e vinculação de jurisprudência

**Files:**
- Create: `apps/api/src/iajuridica_api/ingestion/jurisprudence.py`
- Test: `apps/api/tests/test_ingestion_jurisprudence.py`

**Interfaces:**
- Consumes: `TeseCandidata`, `AreaConfig.jurisprudence_sources`, prompt `extract_jurisprudence`.
- Produces:

```python
def link_jurisprudence(teses: list[TeseCandidata], area: AreaConfig,
                       llm: LLMProvider) -> list[TeseCandidata]:
    """Regex das fontes sobre cada fragmento -> candidatos; LLM normaliza a
    referencia pro formato canonico e descarta falsos positivos. Vinculo
    tese-citacao e posicional: a citacao pertence a tese em cujo fragmento
    aparece (spec §3.4 item 3)."""
```

- A passada LLM é uma chamada por peça (batch dos candidatos), não por citação. Nas peças de formato sujo (016), o regex vai perder; o prompt recebe também 200 chars de contexto em volta de padrões parciais (`[Ss][úu]?mula` sem número claro) pra recuperar formato quebrado.
- **Pré-requisito obrigatório (revisão da Stephanie, 2026-07-07): ANTES de medir qualquer vinculação contra o corpus, resolver os minors de regex registrados na revisão da Tarefa 2** (padrões sem `\b` inicial, comprovado que `IN` casa dentro de "BOLETIN"; padrão de RR capturando pontuação final; revisar o padrão de `acordao_trt`, nunca exercitado contra formato do gabarito). Medir vinculação com regex furada produz número mentiroso. A lista viva está em `.superpowers/sdd/progress.md`.

- [ ] TDD (regex puro sem LLM em casos canônicos: "Súmula 331 TST", "OJ 415 SDI-1", "Tema 1046 STF"; e offline do fluxo com Fake), verde, commit (`feat(ingestion): extracao e vinculacao de jurisprudencia`)

### Tarefa 11: agrupamento inter-peças + orquestrador do pipeline

**Files:**
- Create: `apps/api/src/iajuridica_api/ingestion/{grouping,pipeline}.py`
- Test: `apps/api/tests/test_ingestion_pipeline.py`

**Interfaces:**
- Consumes: tudo acima; prompt `group_theses`.
- Produces:

```python
def group_theses(resultados: list[ResultadoIngestao], area: AreaConfig,
                 llm: LLMProvider) -> list[GrupoDeTeses]:
    """Pre-filtro barato (igualdade normalizada de titulo + sobreposicao de
    fundamentos) gera pares candidatos; LLM julga pares candidatos em batch.
    Sem embeddings na Fase 2a (ver ADR-003 e risco 4 da secao 2.7)."""

def ingest_piece(text: str, area: AreaConfig, llm: LLMProvider) -> ResultadoIngestao:
    """classify -> segment -> extract -> link_jurisprudence. Nao agrupa
    (agrupamento e operacao de lote, chamada a parte)."""
```

- Detecção de variantes (§2.5) fica fora: o corpus não tem ground truth de variantes (diagnóstico). O agrupamento da 2a decide só "mesma tese ou não". Registrar no relatório final como limitação conhecida.

- [ ] TDD offline (pipeline inteiro com Fake encadeado; lote de 2 peças com tese igual agrupa, com teses distintas não agrupa), verde, commit (`feat(ingestion): agrupamento e orquestrador do pipeline`)

### Tarefa 12: métricas, relatório, CLI, baseline e iteração

**Files:**
- Create: `apps/api/src/iajuridica_api/evalharness/{__main__,metrics,report}.py`
- Create: `docs/eval/2026-XX-XX-baseline-fase-2a.md` (na conclusão)
- Modify: `Makefile` (alvo `eval-ingestion`), `.gitignore` (`apps/api/.eval_out/`)
- Test: `apps/api/tests/` (metrics com dados sintéticos pequenos, sem LLM)

**Interfaces:**
- Consumes: tudo.
- Produces: CLI `python -m iajuridica_api.evalharness run [--only 001,002] [--skip-grouping]` e `... audit`; `metrics.py` com:

```python
class PieceMetrics(BaseModel):
    piece_id: str
    tp: int; fp: int; fn: int
    precision: float; recall: float
    jurisprudencia_recall: float | None   # so sobre teses TP

class RunReport(BaseModel):
    por_peca: list[PieceMetrics]
    global_autoral: tuple[float, float]           # precision, recall
    por_categoria: dict[str, tuple[float, float]]
    por_qualidade: dict[str, tuple[float, float]]
    classificacao_acertos: int                    # de 25
    agrupamento: tuple[float, float]              # precision, recall em pares
    tokens: dict[str, int]; custo_estimado_usd: float
```

- Agrupamento: ground truth = pares (peça A tese i, peça B tese j) cujos gabaritos têm `nome` idêntico; predito = pares no mesmo `GrupoDeTeses`. Precision/recall sobre pares, **reportados sem portão** (Decisão C item 6).
- **Denominador de extração (ADR-004): as métricas de precision/recall de extração são computadas exclusivamente sobre as 23 peças autorais.** Peças `authorship: juizo` ficam fora do denominador; no relatório elas aparecem só na classificação (x/25) e no check "zero teses extraídas de peça juizo". `metrics.py` deve ter teste unitário cobrindo isto (uma peça juizo no lote não altera precision/recall de extração).
- Custo estimado a partir dos contadores de tokens do provider e tabela de preço por modelo (constante no módulo, com data da tabela anotada).
- **Loop de iteração:** rodar baseline -> analisar FP/FN por peça (o relatório lista os títulos não pareados, que é onde mora o diagnóstico) -> ajustar prompt(s) -> rodar de novo (cache poupa etapas intocadas) -> repetir até Decisão C. Regressões entre rodadas são visíveis comparando os JSONs de `.eval_out/`.
- Primeira rodada real: `--only 001,003,022` (1 inicial boa, 1 contestação, 1 recurso) ANTES da rodada completa, pra validar custo e sanidade (riscos 2 e 3).

- [ ] TDD de metrics (caso pequeno construído à mão com TP/FP/FN conhecidos), CLI, rodada parcial, rodada completa, auditoria do matcher, iteração até metas, baseline commitado, commit final (`feat(evalharness): metricas, relatorio e baseline da fase 2a`)

## 2.6 Fundação (cuidado hoje) vs execução repetitiva (barata depois)

**Fundação, merece o modelo forte e revisão sua:**
- Decisões A/B/C e ADRs (este documento).
- Tarefa 1 (schema: é contrato público, `extra="forbid"` pune erro de design com migração).
- Seção 2.3 (contratos de dados entre etapas: mudar depois custa refazer testes de todas as etapas).
- Tarefa 6 (matcher: se ele estiver errado, TODAS as métricas mentem).
- Interface do `LLMProvider` e a semântica do cache (Tarefa 4).
- Primeira versão dos prompts de extração e do judge (Tarefa 3, Tarefa 6): o esqueleto e o contrato de saída, não o texto fino.

**Execução repetitiva, pode ser tocada depois por modelo mais econômico com o plano em mãos:**
- Os 3 YAMLs de piece_type seguindo o padrão de `peticao_inicial.yaml` (Tarefa 2).
- Manutenção de `aliases.yaml` conforme a auditoria revelar sinônimos recorrentes.
- Iterações de ajuste fino de prompt guiadas pelo relatório (Tarefa 12): o loop é mecânico depois que o harness diz exatamente o que errou.
- Formatação do relatório, mensagens de erro, docstrings.
- Testes adicionais de regex de jurisprudência conforme surgirem formatos novos.

## 2.7 As 5 decisões mais arriscadas e validação barata de cada uma

1. **LLM-judge no matcher pode inflar as métricas** (judge generoso transforma FP em TP). Validação barata: auditoria de 30 pares com seed fixa (subcomando `audit`, Tarefa 6) antes de aceitar qualquer número; custo: ~20 minutos de revisão humana. Gate já embutido na Decisão C.
2. **Segmentação sem ground truth pode falhar silenciosamente** e derrubar a extração sem que o relatório aponte a causa certa. Validação barata: na primeira rodada parcial, imprimir os segmentos de 3 peças (1 boa, 1 ruim, 1 contestação) e inspecionar a olho; smoke checks automáticos (cobertura >= 60%, partes-chave presentes) como alarme permanente.
3. **Granularidade das chamadas de extração** (por parte fixa vs peça inteira): por parte arrisca perder contexto entre seções (pedido numa seção, argumento noutra); por peça arrisca estourar contexto/custo nas peças de 30k chars. Escolhi por parte + chamada de pareamento de pedidos. Validação barata: rodada `--only` com 3 peças medindo tokens, custo e recall antes de rodar 25; se recall de pedidos for ruim, trocar pra chamada única por peça é mudança local em `extract.py`.
4. **Agrupamento sem embeddings** (pré-filtro + LLM em pares candidatos): o pré-filtro por título normalizado pode ter recall baixo (mesma tese com títulos muito diferentes entre escritórios nunca vira par candidato). Validação barata: computar o recall MÁXIMO do pré-filtro contra os pares canônicos do gabarito (análise pura, sem LLM, sai de graça do harness); se o teto for < 85%, ampliar pré-filtro por sobreposição de fundamentos/citações antes de pensar em embeddings.
5. **Cache de LLM pode mascarar regressão** (prompt mudou mas resposta veio do cache velho, ou o oposto: números irreproduzíveis). Mitigação estrutural: chave do cache = hash do prompt RENDERIZADO (prompt mudou -> chave muda, automático). Validação barata: uma rodada final da baseline com `--no-cache` (flag do CLI) comparando com a rodada cacheada; divergência significativa indica não-determinismo do modelo a documentar no baseline.

Custo estimado por rodada completa sem cache: na ordem de poucos dólares (25 peças, ~3-5 chamadas/peça, entrada média de 5-15k tokens por chamada em Sonnet). **Isto é estimativa não validada**; a rodada parcial da Tarefa 12 existe exatamente pra medir antes de gastar. Se a rodada parcial extrapolar muito, o plano não muda: só a frequência de rodadas completas.

## 2.8 Ordem de execução e prioridade

Estrita, por dependência: 1 -> 2 -> 3 -> 4 -> 5 -> 6 -> 7 -> 8 -> 9 -> 10 -> 11 -> 12. Tarefas 5-6 (harness) podem andar em paralelo com 7-11 (pipeline) depois da 4, se houver duas frentes; numa frente só, a ordem numérica vale porque o matcher (6) precisa existir antes da primeira avaliação real de extração (9).

O que vem primeiro se o tempo apertar: 1-9 + 12 sem agrupamento (`--skip-grouping`) já produz a métrica principal (D.1). Agrupamento (11) e jurisprudência (10) são o corte seguinte, nessa ordem de sacrifício (jurisprudência antes, porque é mais barata de fazer e é escopo nuclear da 2a; agrupamento é o candidato a adiar se algo estourar).

---

# PARTE 3 - ADRs

Criados em `docs/decisions/` junto com este plano:

- `2026-07-07-adr-001-corpus-sintetico-como-eval-set.md` - status: aceito (formaliza decisão de 2026-05-07 que só existia fora do repo).
- `2026-07-07-adr-002-resequenciamento-fase-2a-2b.md` - status: aceito (confirmado pela Stephanie em 2026-07-07).
- `2026-07-07-adr-003-matcher-eval-dois-estagios.md` - status: proposto (Decisão A deste plano).
- `2026-07-07-adr-004-sentencas-fora-da-extracao.md` - status: proposto (Decisão B deste plano).

Pendência consciente: o plano v1 (D.2) pede um lint de CI contra vazamento de vocabulário de área pra fora de `config/`. Continua não existindo e NÃO entrou no escopo da 2a pra não inchar; fica como primeira tarefa sugerida da 2b, registrada aqui pra não se perder.

**Questão de produto em aberto (registrada na primeira rodada real, 2026-07-07): granularidade de tese.** A peça 022 revelou o caso: a extração separou as alíneas do art. 483 CLT em teses distintas; o gabarito consolida numa tese única de "reforma da rescisão indireta". Qual é a unidade certa de tese pro produto (alínea = 1 tese ou N)? Isso toca o spec §2.4 (tese como unidade) e §2.5 (variantes) e afeta o banco que o advogado vai revisar na tela da 2b. O fix do judge muitos-pra-um torna a métrica computável nesse caso, mas NÃO resolve a questão: decisão de produto da Stephanie, provavelmente informada por mais exemplos da rodada completa.
