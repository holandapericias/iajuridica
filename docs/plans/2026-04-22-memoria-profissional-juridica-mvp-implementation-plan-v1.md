# Plano de implementação — MVP memória profissional jurídica

**Data:** 22 de abril de 2026
**Versão:** 1
**Baseado em:** `docs/specs/2026-04-22-memoria-profissional-juridica-mvp-design-v2.md`
**Status:** aprovado em 2026-04-22

---

## 0. Como ler este plano

Este documento é o contrato de execução do MVP. Ele faz três coisas:

1. **Resolve as decisões em aberto do §9 do spec** com trade-offs explícitos e recomendação justificada (seção A).
2. **Define a arquitetura lógica** — módulos, fronteiras, schema inicial, contrato da configuração de Área (seção B).
3. **Quebra a construção em fases executáveis** com objetivo, entregáveis, aceitação e dependências (seção C). Mais riscos/mitigações (D) e pontos deixados em aberto (E).

O plano respeita as restrições de construção: nada de lógica trabalhista hard-coded fora de `config/areas/trabalhista/`, um único backend compartilhado pelos três modos, vocabulário neutro nas camadas compartilhadas, e viés permanente para "mínimo viável".

Quando a recomendação deste plano conflitar com o spec, o spec vence. Quando este plano e o spec forem silenciosos sobre um ponto, o princípio governante é o §8 do spec (reutilização + área como config).

---

## A. Decisões de stack e arquitetura

Cada decisão compara pelo menos duas opções viáveis e justifica a recomendação amarrada aos pilares do spec.

### A.1 Backend — linguagem e framework

| Opção | A favor | Contra |
|---|---|---|
| **Python + FastAPI** | Ecossistema de IA/NLP maduro (LangChain, LlamaIndex, PyMuPDF, python-docx); integração direta com SDKs da Anthropic/OpenAI; ideal pra pipelines de extração; tipagem com Pydantic serve pra validar config de Área; Claude Code escreve Python muito bem | Async menos natural que Node; deploy um pouco mais encorpado; escalar websockets exige ajustes |
| Node.js + NestJS/Fastify | Stack única JS (front+back); ótimo async; forte pra streaming de tokens | Todo o pipeline de ingestão (parse docx/pdf, tokenização, agrupamento) reaproveita bibliotecas Python maduras — refazer em Node é custo gratuito |
| Go + Gin | Performance e deploy trivial | Ecossistema de IA/NLP pobre; não justifica pra um MVP dominado por I/O e chamadas LLM |

**Recomendação: Python 3.12 + FastAPI + Pydantic v2.**

Justificativa amarrada aos pilares:
- **Reutilização máxima** (§8): Pydantic modela a config de Área como schema validado em runtime; o motor genérico recebe `AreaConfig` tipado e não precisa de `if area == "trabalhista"`.
- **Pipeline de ingestão** é o coração técnico do MVP. Python tem `python-docx`, `pypdf`, `pdfplumber`, `unstructured`, `tiktoken` prontos.
- **Runway apertado**: menos código a escrever.

### A.2 Frontend — linguagem e framework

| Opção | A favor | Contra |
|---|---|---|
| **Next.js 15 (App Router) + React + TypeScript** | SSR/ISR para marketing; um framework cobre app + landing; ecossistema de libs de editor (Tiptap, Lexical) maduro; streaming de respostas LLM nativo via Route Handlers; Claude Code altamente produtivo em Next | Curva do App Router; risco de over-engineering se cair em server components demais |
| SvelteKit | Menos boilerplate; bundle menor | Ecossistema de editores ricos (fundamental pro canvas/editor final) é menos maduro; comunidade de patterns menor |
| Remix | Boa DX; bons loaders | Menor massa crítica; menos libs de IA-chat prontas |

**Recomendação: Next.js 15 + React + TypeScript + TailwindCSS + shadcn/ui.**

Justificativa:
- **Três UIs que compartilham backend** (§4.1): componentes base (biblioteca de teses, canvas, chips de tese) vivem em um design system único; cada modo é um layout composto.
- **Vocabulário neutro** (§8): componentes só recebem labels via props derivadas de `AreaConfig.ui_labels` — não há `"Reclamante"` em JSX.
- **Editor rico**: Tiptap (ProseMirror) é o candidato para Manual/Sugerido/Automático — suporta marcas "origem desta frase: tese X" que o §4.4 checkpoint 2 exige.

### A.3 Banco de dados

| Opção | A favor | Contra |
|---|---|---|
| **Postgres + pgvector (mesma instância)** | Uma infra só; transacional + relacional + vetorial; suporta JSONB pra persistir partes de peça e metadados de variantes; backup trivial; versionamento de teses via tabela histórica | Retrieval vetorial em escala muito grande pode ficar lento — não é problema no MVP |
| Postgres + vector store separado (Pinecone/Weaviate/Qdrant) | Retrieval potencialmente mais rápido em escala | Duas infras, duas fontes de verdade, duas consistências pra garantir — custo operacional injustificável no MVP |
| Firestore/DynamoDB + vector store | NoSQL escalável | Perde transações ACID críticas para versionamento de teses e aprovação de edição de estagiário |

**Recomendação: Postgres 16 + extensão pgvector + SQLAlchemy 2.0 + Alembic.**

Justificativa:
- **Mínimo viável**: uma infraestrutura, um backup, um cliente.
- **Versionamento (§2.7) e papéis (§2.9)** pedem transações ACID.
- **Retrieval (§4.5)** no MVP opera sobre o acervo de um único escritório — ordens de magnitude longe de exigir vector DB dedicado.
- **JSONB** guarda a estrutura de partes fixas de uma peça sem multiplicar tabelas por tipo — reforça "tipo de peça é configuração".

### A.4 Modelo de IA (extração, geração, retrieval, embeddings)

| Opção | A favor | Contra |
|---|---|---|
| **Claude (Sonnet + Opus via Anthropic API)** para extração e geração; **text-embedding-3-large (OpenAI)** ou **voyage-law-2** para embeddings | Claude tem qualidade superior em texto longo jurídico em português e capacidade de seguir instruções complexas de composição (pilar "IA replica o advogado"); prompt caching reduz custo; voyage-law-2 é treinado em texto jurídico | Depende de dois provedores |
| Só OpenAI (GPT-4.1 + embeddings) | Um provedor só; bom em português | Em textos longos e composição fiel ao estilo de entrada, Claude se sai melhor nos nossos casos de teste informais — e o spec aposta em "replicar o jeito do advogado" |
| Modelos abertos auto-hospedados (Llama 3.x) | Custo variável, soberania de dados | Qualidade de geração jurídica em PT-BR ainda inferior; custo de infra de GPU inviabiliza MVP |

**Recomendação: Claude como provedor principal; embeddings em provedor dedicado, atrás de uma abstração.**

- **Extração/segmentação/agrupamento** (pipeline de ingestão, §3.4): Claude Sonnet 4.x (ou sucessor disponível no momento da construção) — custo/latência adequados, qualidade alta em texto longo.
- **Geração de peça** (§4.5): Claude Opus para composição final no modo Automático e para primeira passada das peças complexas (inicial, recurso); Sonnet para costura simples no Manual. A seleção é declarada em `AreaConfig.generation.models` — não é hard-coded.
- **Embeddings**: `voyage-law-2` (preferido, domínio jurídico) ou `text-embedding-3-large` como fallback. Atrás de uma interface `EmbeddingProvider`.
- **Prompt caching**: obrigatório para o retrieval aumentado por estilo — o acervo do advogado vira cache estável.

**Crítico**: todos os prompts de extração e geração vivem em `config/areas/<area>/prompts/`. O código do motor chama `prompts.render("extract_theses", context=...)` — nunca embute string jurídica.

### A.5 Infraestrutura de hosting

| Opção | A favor | Contra |
|---|---|---|
| **Render / Fly.io / Railway** (containers) + Postgres gerenciado | Deploy push-to-deploy; previsível; suporta workers de fila; mais barato do que AWS pra MVP | Teto de escala menor — não é problema agora |
| AWS ECS/Fargate + RDS + SQS | Mais controle, conformidade enterprise | Overhead de IaC/Terraform pra um time pequeno; mais lento pra iterar |
| Vercel (front) + AWS Lambda (back) | Vercel pra Next.js é natural | Jobs longos de ingestão (parse docx + 10 chamadas LLM) estouram limite de Lambda; workarounds aumentam complexidade |

**Recomendação: Vercel para o frontend Next.js + Render (ou Fly.io) para backend FastAPI, workers e Postgres gerenciado com pgvector.**

- **Workers de background** (ingestão, extração) via fila leve. Recomendação: `arq` (Redis) ou `rq` — sem Celery. Redis gerenciado no mesmo provider.
- **Runway**: escolher um só provider de backend. Migrar depois é trivial porque tudo roda em container.

### A.6 Autenticação

| Opção | A favor | Contra |
|---|---|---|
| **Clerk / WorkOS** | Gratuito até certo volume; MFA, social login, organização (escritório) como primitivo, papéis custom — cobre §2.8 e §2.9 direto; menos código nosso | Dependência de terceiro; custo cresce depois |
| Auth.js (NextAuth) + tabelas próprias | Zero custo; total controle | Construir organização + papéis + convites + reset + MFA é um sprint só pra isso |
| Supabase Auth | Integração bacana se usássemos Supabase | Não usamos |

**Recomendação: Clerk** (com WorkOS como segunda opção se Clerk não servir por LGPD).

- Organizações do Clerk = Escritório.
- Roles custom do Clerk = `socio`, `pleno`, `estagiario`.
- Convites de advogado: funcionalidade nativa.
- Reforça **mínimo viável**: nenhuma hora gasta reimplementando auth.

### A.7 Armazenamento de arquivos (.docx / .pdf)

| Opção | A favor | Contra |
|---|---|---|
| **S3-compatible (Cloudflare R2 ou AWS S3)** via URLs pré-assinadas | Padrão, egress barato no R2, presigned upload direto do browser | Precisa política de retenção |
| Disco local do container | Zero setup | Perde em reinício; não escala |

**Recomendação: Cloudflare R2** — egress zero-cost é relevante quando precisarmos reler arquivos pra reprocessar.

- Upload direto do browser via presigned URL (evita passar pelo backend).
- Criptografia at-rest (nativa R2).
- Nomeação: `orgs/{escritorio_id}/uploads/{upload_id}/{original_filename}`.

### A.8 Observabilidade mínima viável

| Opção | A favor | Contra |
|---|---|---|
| **Sentry (erros front+back) + Logfire ou Axiom (logs estruturados) + LLM tracing (Langfuse)** | Stack mínima mas cobre erro, log e IA; Langfuse é essencial para debugar geração | Três ferramentas |
| OpenTelemetry + Grafana Cloud | Padrão aberto | Overhead de setup grande |
| Só Sentry | Barato | Cega no que importa (traces de LLM) |

**Recomendação: Sentry + Langfuse + logs estruturados via Logfire (ou Axiom se preferido).**

- **Langfuse é não-negociável**: sem observabilidade de prompts/respostas/custos, não dá pra iterar o motor.
- Métricas de negócio (peças geradas, tempo de geração, tokens gastos por escritório) vão direto pro Postgres em tabela `events` — sem ferramenta separada no MVP.

### A.9 Como representar a configuração de Área *(decisão crítica)*

Este é o pilar arquitetural mais importante (§8, §2.1). Três opções reais:

| Opção | A favor | Contra |
|---|---|---|
| **Arquivos YAML + prompts em `.md` versionados em `config/areas/<area>/`, carregados no boot e validados via Pydantic** | Git é a fonte de verdade; diff/review de mudança de config é PR; nenhuma lógica trabalhista no DB ou no código; versionamento grátis; deploy de nova área = merge | Alterar config exige deploy; ok no MVP — só existe uma área |
| Tabelas no DB (`areas`, `part_types`, `piece_types`, `prompts`) | Editável sem deploy; permite UI de admin | Config precisa de schema complexo; prompts ficam em rows; revisar uma mudança vira diff de linha de DB; onboarding de nova área vira tarefa operacional, não merge |
| JSON num único arquivo por área | Simples | YAML é mais legível pra prompts/seções longas; sem estrutura de pasta perde organização |

**Recomendação: arquivos versionados em `config/areas/<area>/` com estrutura declarada abaixo, validados por Pydantic schema.**

Justificativa amarrada aos pilares:
- **Reforça "área é configuração, nunca hard-code"** porque a config fica fora do runtime-editável — qualquer mudança é code review.
- **Reutilização máxima**: o mesmo loader funciona pra qualquer área futura.
- **Runway**: zero infra adicional.
- **Auditoria**: história de mudança de prompts trabalhistas fica no git.

Estrutura recomendada:

```
config/
└── areas/
    └── trabalhista/
        ├── area.yaml                 # metadados da área
        ├── piece_types/
        │   ├── peticao_inicial.yaml
        │   ├── contestacao.yaml
        │   ├── replica.yaml
        │   ├── recurso_ordinario.yaml
        │   ├── contrarrazoes.yaml
        │   ├── embargos_declaracao.yaml
        │   ├── recurso_revista.yaml
        │   └── peticao_incidental.yaml
        ├── prompts/
        │   ├── extract_piece_structure.md
        │   ├── extract_theses.md
        │   ├── group_theses.md
        │   ├── extract_jurisprudence.md
        │   ├── suggest_theses.md
        │   ├── compose_piece.md
        │   └── rewrite_fragment.md
        ├── jurisprudence_sources.yaml   # TST, STF, súmulas, OJs
        └── ui_labels.yaml               # "Reclamante", "CLT", "Audiência" só aqui
```

Exemplo mínimo de `area.yaml`:

```yaml
id: trabalhista
name: Trabalhista
slug: trabalhista
locale: pt-BR
parties:
  - id: autor
    label_singular: Reclamante
    label_plural: Reclamantes
  - id: reu
    label_singular: Reclamada
    label_plural: Reclamadas
courts:
  hierarchy: [Vara do Trabalho, TRT, TST, STF]
generation:
  default_compose_model: claude-opus
  default_retrieval_model: claude-sonnet
  extraction_model: claude-sonnet
retrieval:
  style_examples_per_thesis: 3
  top_k_theses: 20
```

Exemplo mínimo de `piece_types/peticao_inicial.yaml`:

```yaml
id: peticao_inicial
label: Petição inicial
accepted_inputs: [audio, texto_livre, documentos_caso]
fixed_parts:
  - id: cabecalho
    label: Cabeçalho
    receives_theses: false
    prompt_key: compose_cabecalho
  - id: qualificacao
    label: Qualificação das partes
    receives_theses: false
  - id: dos_fatos
    label: Dos fatos
    receives_theses: false
  - id: do_direito
    label: Do direito
    receives_theses: true
    thesis_component: fragmento_argumentativo
  - id: dos_pedidos
    label: Dos pedidos
    receives_theses: true
    thesis_component: pedido
  - id: valor_da_causa
    label: Valor da causa
    receives_theses: false
  - id: provas
    label: Das provas
    receives_theses: false
  - id: fecho
    label: Fecho
    receives_theses: false
```

**Contrato mínimo que um `AreaConfig` precisa declarar** para o motor genérico funcionar:

1. Metadados (`id`, `name`, `locale`, partes processuais e nomes de tribunais).
2. Lista de `PieceType`s, cada um com:
   - lista ordenada de `FixedPart` (id, label, `receives_theses: bool`, opcional `thesis_component`);
   - `accepted_inputs` (quais tipos de insumo o modo Sugerido/Automático aceitam);
   - opcional override de prompts.
3. Referências de jurisprudência aceitas (fontes, abreviações, formato).
4. Rótulos de UI específicos da área (consumidos *só* quando o usuário está numa peça dessa área).
5. Paths pra prompts (extração, agrupamento, sugestão, composição, reescrita).
6. Parâmetros do motor (top-k, modelos, temperatura).

Qualquer coisa que não caiba nesse contrato provavelmente *não pertence* à config — pertence ao código genérico. Checklist mental: "essa chave funciona igual pra previdenciário, família, tributário?" Se não, está no nível errado.

---

## B. Arquitetura lógica

### B.1 Visão geral de módulos

```
┌─────────────────────────────────────────────────────────────────────┐
│                         Frontend (Next.js)                          │
│                                                                     │
│  Onboarding Wizard  │  Library UI  │  Manual │ Sugerido │ Auto     │
│        │                 │             └─────────┬─────────┘       │
│        │                 │                       │                 │
│        └─────────────────┴───────────────────────┘                 │
│                           │                                         │
│                    HTTP / SSE (JSON)                                │
└───────────────────────────┼─────────────────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────────────────┐
│                   Backend API (FastAPI)                             │
│                                                                     │
│  ┌──────────────┐  ┌─────────────────┐  ┌───────────────────────┐   │
│  │  Auth proxy  │  │  Office & Users │  │  Upload & Storage     │   │
│  │  (Clerk)     │  │  (RBAC)         │  │  (presign + metadata) │   │
│  └──────────────┘  └─────────────────┘  └───────────────────────┘   │
│                                                                     │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │                Area Configuration Loader                    │   │
│  │   carrega YAML → valida via Pydantic → expõe AreaConfig     │   │
│  └─────────────────────────────────────────────────────────────┘   │
│                                                                     │
│  ┌──────────────────────┐  ┌─────────────────────────────────────┐  │
│  │ Ingestion Pipeline   │  │   Generation Engine (shared)        │  │
│  │ parse → segment →    │  │   ┌──────────────────────────────┐  │  │
│  │ extract theses →     │  │   │ Retrieval (pgvector)         │  │  │
│  │ group → extract      │  │   │ Style examples               │  │  │
│  │ jurisprudence        │  │   │ Composition (Claude)         │  │  │
│  │                      │  │   │ Assembly (fixed parts + TPL) │  │  │
│  └──────────┬───────────┘  │   └──────────────────────────────┘  │  │
│             │              │   usado por Manual/Sugerido/Auto    │  │
│  ┌──────────▼───────────┐  └─────────────┬───────────────────────┘  │
│  │  Review Gate         │                │                         │
│  │  (pre-save thesis)   │                │                         │
│  └──────────┬───────────┘                │                         │
│             │                            │                         │
│  ┌──────────▼────────────────────────────▼──────────────────────┐  │
│  │                   Theses Repository                          │  │
│  │   Tese / Variante / Versão / Jurisprudencia / Visibilidade   │  │
│  └──────────────────────┬───────────────────────────────────────┘  │
│                         │                                           │
│  ┌──────────────────────▼──────────────┐  ┌──────────────────────┐  │
│  │   Pieces Repository                 │  │   Analytics          │  │
│  │   Peça / Partes preenchidas /       │  │   Events (socio dash)│  │
│  │   Teses usadas / Versões            │  │                      │  │
│  └─────────────────────────────────────┘  └──────────────────────┘  │
└─────────────────────────────────────────────────────────────────────┘
            │
┌───────────▼─────────────────────────────────────────────────────────┐
│ Postgres + pgvector │ Redis (fila) │ R2 (arquivos) │ Claude │ Voyage│
└─────────────────────────────────────────────────────────────────────┘
```

### B.2 Fronteiras e responsabilidades

| Módulo | Conhece a área? | Conhece o modo (Manual/Sugerido/Auto)? | Conhece o tipo de peça? |
|---|---|---|---|
| Area Configuration Loader | Sim — única fonte de verdade sobre áreas | Não | Sim — via config |
| Ingestion Pipeline | Via `AreaConfig` injetado | Não | Via config |
| Generation Engine | Via `AreaConfig` injetado | **Não** — recebe `set_of_theses` + `case_inputs` + `piece_type_id`; não sabe quem selecionou | Via config |
| Theses Repository | Via `area_id` FK | Não | Não |
| UI Manual/Sugerido/Auto | Só labels via `AreaConfig.ui_labels` | Sim — é o *diferencial* das três | Sim — rende campos conforme `piece_type.fixed_parts` |

**Consequência operacional** (pilar §8 reutilização máxima):
O Generation Engine expõe uma única função:

```
generate_piece(
    office_id, author_id,
    area_id, piece_type_id,
    case_inputs: dict,
    selected_theses: list[ThesisSelection],
    style_examples: list[PastPiece] | None = None,
    mode_hint: Literal["manual","suggested","auto"]  # apenas pra telemetria/trace
) -> GeneratedPiece
```

Os três modos diferem **apenas em como chegam à `selected_theses`**:
- **Manual**: UI deixa o usuário montar a lista manualmente.
- **Sugerido**: endpoint `/theses/suggest` (LLM + retrieval) produz lista, usuário edita, manda gerar.
- **Automático**: mesmo `/theses/suggest` + auto-aprovação com checkpoint 1 obrigatório, depois gera.

O backend do motor é **um**.

### B.3 Schema inicial de dados (Postgres)

Abreviado. `id` sempre `uuid`. Timestamps `created_at`/`updated_at` implícitos. Soft delete via `deleted_at` onde faz sentido.

```
-- organização e usuários
escritorio            (id, nome, clerk_org_id, plano, created_at)
advogado              (id, escritorio_id FK, clerk_user_id, nome, email, papel ENUM('socio','pleno','estagiario'))

-- áreas (espelho leve da config pra FK; a "verdade" é o YAML)
area                  (id, slug UNIQUE, nome, config_hash)  -- 1 row: trabalhista

-- upload e ingestão
upload                (id, escritorio_id, advogado_id, area_id, filename, r2_key, status ENUM, kind ENUM('onboarding','incremental'), created_at)
upload_peca           (id, upload_id, raw_text, estrutura JSONB, status ENUM('processing','awaiting_review','reviewed','discarded'))
review_session        (id, upload_id, started_by, completed_at, state ENUM)

-- núcleo: teses
tese                  (id, escritorio_id, area_id, autor_id, titulo, visibilidade ENUM('privada','escritorio'), current_version_id FK, deleted_at)
tese_versao           (id, tese_id, version_number, fragmento_argumentativo TEXT, pedido TEXT, embedding vector(1024), editor_id, created_at)
tese_variante         (id, tese_id, titulo, descricao, contexto JSONB)   -- ex: {"jornada":"12x36"}
variante_versao       (id, variante_id, version_number, fragmento_argumentativo TEXT, pedido TEXT, embedding vector(1024), editor_id, created_at)
jurisprudencia        (id, tese_id, tipo, fonte, referencia, trecho_citado, url_opcional)
edicao_pendente       (id, tese_id, sugerido_por, payload JSONB, status ENUM('pending','approved','rejected'), reviewer_id, reviewed_at)

-- peças
peca                  (id, escritorio_id, autor_id, area_id, piece_type_id, case_data JSONB, status, generation_mode ENUM, created_at)
peca_parte            (id, peca_id, fixed_part_id TEXT, ordem INT, conteudo_html TEXT)
peca_tese_usada       (id, peca_id, tese_id, variante_id NULL, fixed_part_id, offset_start, offset_end)
peca_versao           (id, peca_id, version_number, snapshot JSONB, created_at)

-- analytics
evento                (id, escritorio_id, advogado_id, tipo, payload JSONB, created_at)  -- peca_gerada, tese_criada, tese_editada, edicao_pos_geracao, etc
```

Observações:
- **Versionamento** (§2.7): `tese_versao` é append-only; `current_version_id` aponta para o último. Reverter é criar nova versão cujo conteúdo = versão antiga.
- **Variantes** (§2.5): `tese_variante` + `variante_versao` reutilizam o mesmo pattern. Uma tese *sem* variantes tem zero rows em `tese_variante`; a UI trata como caso default.
- **Embeddings**: cada versão (de tese e de variante) carrega seu próprio vetor, computado sobre o texto do `fragmento_argumentativo` — é sobre este vetor que o retrieval do §4.5 do spec opera. Quando a tese é editada, reindexa automaticamente.
- **Case data** é JSONB porque o shape depende do `piece_type` (configuração).

### B.4 Contrato da "configuração de Área" (resumo executável)

Já descrito em A.9. Pontos obrigatórios:

1. Todo termo jurídico visível ao usuário vem de `ui_labels.yaml` ou de `piece_types/*.yaml`.
2. Toda lógica "em trabalhista, horas extras aparece no Do Direito" é expressa como `thesis_component: fragmento_argumentativo` ligado a `fixed_part.id = do_direito` — não como regra no código.
3. Todo prompt enviado a LLM resolve de `config/areas/<area>/prompts/` via chave declarada na config do piece_type ou na config da área.
4. Loader Pydantic é chamado uma vez no boot; resultado é cacheado em memória. Hot-reload desnecessário no MVP.

### B.5 Como os três modos chamam o mesmo backend (resumo)

Endpoints (todos retornam SSE quando há geração de texto):

- `POST /cases` — cria contexto de um caso (dados das partes, tipo de peça).
- `POST /cases/{id}/inputs` — anexa insumo (áudio, arquivo, texto).
- `POST /cases/{id}/theses/suggest` — retorna lista sugerida (Sugerido e Auto usam).
- `POST /cases/{id}/generate` — dispara composição. Body: `{selected_theses, piece_type_id, mode_hint}`.
- `POST /pieces/{id}/rewrite-fragment` — reescreve trecho (checkpoint 2 do Auto).
- `POST /pieces/{id}/regenerate-thesis` — regenera bloco de uma tese (checkpoint 2 do Auto).

Manual pula `/theses/suggest` e chama `/generate` direto. Sugerido chama `/suggest` e `/generate`. Auto chama `/suggest` → checkpoint 1 → `/generate` → checkpoint 2 (que usa `/rewrite-fragment` e `/regenerate-thesis`). O backend é o mesmo.

---

## C. Plano em fases executáveis

Total estimado: **13 a 18 semanas** de construção pra uma dupla pequena (ou equivalente com Claude Code intensamente). As estimativas são ordem de grandeza, não precisão.

Sequência: cada fase encerra com algo usável (mesmo que não comercialmente). Isso permite decisão de corte a qualquer ponto.

---

### Fase 0 — Fundação técnica do repositório *(3 a 5 dias)*

**Objetivo:** repositório configurado, CI verde, deploy em staging funcionando com um "hello world" em front e back, loader de config de Área funcionando vazio.

**Entregáveis:**
- Monorepo com pastas `apps/web` (Next.js) e `apps/api` (FastAPI), mais `config/areas/trabalhista/` com `area.yaml` mínimo.
- `packages/area-config` (ou módulo dentro do back) implementando loader Pydantic com schema completo descrito em A.9/B.4.
- CI (GitHub Actions): lint, type-check, teste unitário, build.
- Deploy automático em staging (Vercel front + Render back + Postgres gerenciado + Redis gerenciado + R2 bucket).
- Sentry + Langfuse integrados vazios (sanity check).
- README atualizado com comandos essenciais.

**Critérios de aceitação:**
- `make dev` (ou equivalente) sobe front, back, Postgres local.
- `GET /api/health` retorna OK em staging.
- Loader de Área é testado: carregar `trabalhista` sem erro; carregar `trabalhista` quebrada falha com mensagem clara.
- Um teste unitário existe e roda no CI.

**Dependências:** nenhuma.

---

### Fase 1 — Identidade, escritório, papéis, upload cru *(1 a 2 semanas)*

**Objetivo:** advogado cria conta, escritório existe, upload de `.docx`/`.pdf` chega no R2 com metadados no Postgres.

**Entregáveis:**
- Integração com Clerk (signup, login, organização = escritório, convite).
- Espelho leve de `escritorio` e `advogado` no Postgres, sincronizados via webhook do Clerk.
- Papéis mapeados (`socio`/`pleno`/`estagiario`); RBAC middleware no FastAPI.
- Tela de upload (drag-and-drop) com presigned URL para R2.
- Registro de upload na tabela `upload`/`upload_peca` com status `processing`.
- Única row em `area` apontando pra config YAML de trabalhista, carregada do disco no boot.
- **Conjunto de avaliação para a Fase 2** (mitigação D.1): coletar 20-30 peças trabalhistas reais com gabarito manual de teses esperadas, guardadas em `tests/fixtures/ingestion/`. Sem isso a Fase 2 começa no escuro. Dono declarado, prazo: fim da Fase 1.

**Critérios de aceitação:**
- Um novo escritório consegue ser criado via Clerk, refletido no nosso DB.
- Advogado sócio consegue convidar pleno e estagiário.
- Upload de `.docx` de 2MB e `.pdf` de 5MB chega íntegro no R2 e aparece como row `upload_peca` com `raw_text` vazio.
- Endpoint protegido bloqueia estagiário numa ação só-de-sócio.

**Dependências:** Fase 0.

---

### Fase 2 — Pipeline de ingestão + tela de revisão (gate §3.5) *(3 a 4 semanas — é a fase mais pesada)*

**Objetivo:** subir 5-10 peças trabalhistas, o sistema extrai, agrupa, detecta jurisprudência, e o advogado valida tudo na tela de revisão antes de qualquer tese ser salva no banco.

**Entregáveis:**
- Worker de ingestão (arq): pega `upload_peca` com status `processing`, executa pipeline:
  1. **Parse**: `.docx` via `python-docx` (ou `docling`), `.pdf` via `pdfplumber`/`pypdf`. Resultado: texto + estrutura inicial.
  2. **Segmentação** chamando LLM com prompt de `config/areas/trabalhista/prompts/extract_piece_structure.md` e lista de `fixed_parts` da config — retorna mapeamento `{fixed_part_id → ranges de texto}`.
  3. **Extração de teses**: para cada `fixed_part` com `receives_theses: true`, chama prompt `extract_theses.md` — retorna lista de teses candidatas com `{titulo, fragmento, pedido_correspondente_se_visivel}`.
  4. **Agrupamento**: quando há múltiplas peças, chama `group_theses.md` com teses candidatas + teses já no banco do escritório; identifica variantes.
  5. **Extração de jurisprudência**: regex + LLM pra validar, usando `jurisprudence_sources.yaml`.
- Tela de revisão (§3.5) no frontend:
  - Lista de teses extraídas agrupada por peça-origem.
  - Ações por tese: aprovar, editar, separar variantes, fundir com outra, descartar.
  - Bloqueio de navegação até completar revisão (`review_session.state = completed`).
- Apenas ao completar a revisão, teses saem pro `theses` repository com embeddings computados.
- **Lote limitado a 10 peças no onboarding** (§3.2).
- Onboarding wizard que conecta Fase 1 + Fase 2: signup → escritório → primeiro upload → revisão → "sua biblioteca está pronta".

**Critérios de aceitação:**
- Submeter 5 petições iniciais reais (material de teste) resulta em teses com títulos legíveis e fragmentos coesos.
- Tela de revisão permite fundir duas teses equivalentes e separar variantes.
- Cancelar a revisão deixa o banco vazio (nenhum side-effect).
- Executar ingestão 2 vezes no mesmo lote é idempotente.
- Uploads incrementais (pós-onboarding) mostram apenas teses novas na revisão (§3.6).

**Dependências:** Fase 1.

**Risco da fase:** a qualidade da segmentação e do agrupamento é a maior incerteza técnica do MVP. Mitigação em seção D.

---

### Fase 3 — Biblioteca de teses + Modo Manual *(2 semanas)*

**Objetivo:** advogado navega teses, monta peça no Manual, gera, edita no editor final.

**Entregáveis:**
- Tela "Biblioteca" com lista de teses, filtros (tema, autor, mais recentes, mais usadas), busca textual (Postgres FTS) e por embedding.
- Visualização e edição de tese — com versionamento (§2.7).
- CRUD de variantes.
- Fluxo "Nova peça → Manual":
  - Seletor de tipo de peça (lê `AreaConfig.piece_types`). **Não há seletor de área na UI enquanto só existir uma área registrada** — alinha com §1.3 do spec ("a existência de outras áreas no roadmap não aparece na UI"). O componente de seletor será introduzido só quando a segunda área entrar.
  - Formulário de dados do caso renderizado dinamicamente a partir de `AreaConfig` (case_data schema).
  - Biblioteca drag-and-drop para canvas.
  - Seleção de variante ao arrastar tese que tem variantes.
  - Botão "gerar" chama `/cases/{id}/generate`.
  - Generation Engine implementado (apenas "costura" — sem sugestão nem retrieval ainda):
    - Monta `fixed_parts` na ordem correta.
    - Injeta `fragmento_argumentativo` no `fixed_part` com `thesis_component: fragmento_argumentativo`.
    - Injeta `pedido` no `fixed_part` com `thesis_component: pedido`.
    - Chama Claude com prompt `compose_piece.md` apenas para adaptar valores/datas/nomes do caso (respeitando pilar "IA replica, não inventa").
  - Editor final (Tiptap) com streaming de tokens.
- Exportação `.docx` e `.pdf`.

**Critérios de aceitação:**
- Advogado monta uma contestação arrastando 5 teses, gera, e o resultado tem as 5 teses costuradas na ordem escolhida com dados do caso preenchidos.
- Editar tese cria nova versão; versão antiga pode ser visualizada; é possível reverter.
- Exporta `.docx` abrível no Word sem quebras.

**Dependências:** Fase 2 (precisa de teses no banco).

**Observação de arquitetura:** é nesta fase que nasce a interface `GenerationEngine.generate_piece()` descrita em B.5. Ela precisa ser implementada de forma que a Fase 4 só adicione as entradas — não reescreva a assinatura.

---

### Fase 4 — Modo Sugerido e Modo Automático *(2 a 3 semanas)*

**Objetivo:** advogado fornece insumos (áudio, peça adversária, documentos), IA sugere teses, e em ambos os modos o motor compõe a peça. Automático tem dois checkpoints obrigatórios (§4.4).

**Entregáveis:**
- Ingestão de insumos:
  - Áudio: transcrição via Whisper (OpenAI) ou Gemini — o provider é configurável.
  - Peça adversária / documentos: reusa pipeline de parse da Fase 2.
  - Texto livre: direto.
- `POST /cases/{id}/theses/suggest`: prompt `suggest_theses.md` com contexto do caso, top-k teses por embedding + metadados, retorna lista com *justificativa curta por tese*.
- UI do Sugerido: painel de sugestões editável, mantém o canvas da Fase 3.
- UI do Automático:
  - Checkpoint 1: lista de teses com justificativa, aprovação explícita.
  - Checkpoint 2: peça completa no editor com marcas visuais "este trecho veio da tese X" (via ProseMirror marks); ações "regenerar tese X" e "reescrever trecho com instrução".
- **Retrieval aumentado por estilo (§4.5):** para cada tese selecionada, recupera N fragmentos historicamente escritos pelo advogado com essa tese; injeta como exemplos de estilo no prompt de composição.
- Prompt caching ativado sobre o bloco `style_examples` pra reduzir custo.

**Critérios de aceitação:**
- Upload de áudio de 15min vira transcrição + sugestão de teses em <3min.
- Modo Sugerido: lista de sugestões é revisável; gerar produz peça similar ao Manual.
- Modo Automático: **impossível pular** o checkpoint 1. Marcas de origem por tese são visíveis na peça.
- "Regenerar a parte de dano moral" mantém o resto da peça intacto.
- Generation Engine continua sendo **o mesmo** módulo, chamado pelos três modos (revisão no código).

**Dependências:** Fase 3.

---

### Fase 5 — Colaboração de escritório, papéis e aprovação de sugestão *(1 a 2 semanas)*

**Objetivo:** sócios e plenos editam livremente teses do escritório; estagiários só sugerem, precisam aprovação.

**Entregáveis:**
- Visibilidade `privada` vs `escritorio` no CRUD de tese.
- `edicao_pendente`: estagiário cria → sócio/pleno vê fila → aprova/rejeita → nova versão.
- Notificações in-app mínimas (lista de pendências).
- Histórico de edição com autor/timestamp (§5.2).
- Permissões na UI: botão "editar" some, vira "sugerir edição" para estagiário.

**Critérios de aceitação:**
- Estagiário não consegue forçar edição via API mesmo com chamada direta.
- Fila de sugestões aparece para sócios; aprovar gera nova versão de tese com autoria correta.
- Visibilidade `privada` é de fato privada: outro advogado do mesmo escritório não vê.

**Dependências:** Fase 3.

---

### Fase 6 — Analytics do sócio *(1 semana)*

**Objetivo:** dashboard básico para sócio com métricas essenciais.

**Entregáveis:**
- Tabela `evento` alimentada em pontos-chave (geração, edição pós-geração, criação de tese).
- Dashboard (§6.1):
  - Peças geradas no período com filtros.
  - Top teses por uso.
  - Produtividade por advogado.
  - Taxa de edição pós-geração (simples: % do texto alterado entre versão gerada e versão final).
  - Estimativa de horas economizadas (parâmetro configurável via `AreaConfig`: horas médias por tipo de peça).
- Exportação PDF do dashboard (puppeteer ou reportlab).

**Critérios de aceitação:**
- Sócio vê dashboard; pleno não.
- Filtros funcionam; export PDF gera arquivo coerente.

**Dependências:** Fases 2–4 (eventos precisam existir).

---

### Fase 7 — Polimento, hardening e deploy de produção *(1 a 2 semanas)*

**Objetivo:** produto pronto pra primeiros clientes pagos.

**Entregáveis:**
- Revisão completa de vocabulário neutro em todas as telas (lint manual guiado por checklist do README).
- Tratamento de erros e estados vazios em todas as telas.
- Rate limiting + proteção de abuso em endpoints de LLM.
- Política de retenção de uploads e arquivos R2.
- Backup automatizado de Postgres (snapshot diário).
- Auditoria de logs sensíveis (sem PII em logs).
- Checklist mínimo de LGPD: DPO designado, política de privacidade, direito de exclusão (endpoint `DELETE /escritorios/{id}` que apaga tudo).
- Runbook de incidentes mínimo (Sentry alerta → Discord/Slack).
- Deploy em produção.

**Critérios de aceitação:**
- Smoke-test E2E no prod: signup → upload → revisão → gerar peça em cada modo.
- Rodar `pytest -v` verde em produção CI.
- README e `docs/decisions/` atualizados com ADRs das escolhas deste plano.

**Dependências:** todas anteriores.

---

## D. Riscos e mitigações

### D.1 Risco: qualidade de segmentação e agrupamento na Fase 2 é o calcanhar técnico

Extrair teses limpas de uma peça trabalhista real é genuinamente difícil. Erros aqui se propagam — tese mal extraída gera peça ruim.

**Mitigação:**
- Construir um **conjunto de avaliação** com 20-30 peças reais e "gabarito" manual de teses esperadas antes de começar a fase.
- Iterar prompts medindo precision/recall na extração contra esse gabarito.
- A tela de revisão (§3.5) existe *exatamente* pra absorver erro residual — é parte da mitigação, não um bolt-on.
- Aceitar imperfeição. Se precision >70% e recall >80%, já é usável porque o humano corrige.

### D.2 Risco: vazar lógica trabalhista pro código genérico

Sob pressão de prazo, devs escrevem `if piece_type == "peticao_inicial"` no motor. Mata o pilar §8.

**Mitigação:**
- Lint customizado em CI que **carrega os termos listados nos `ui_labels.yaml` de todas as áreas registradas** (hoje só trabalhista; amanhã qualquer área) e falha se qualquer um aparecer em código fora de `config/areas/`. A lista de termos proibidos é derivada, nunca hard-coded no lint — adicionar uma área nova não exige editar o lint.
- Code review com checklist fixo: "essa lógica é verdadeira para previdenciário? família? tributário?"
- Revisão arquitetural a cada fim de fase.

### D.3 Risco: três UIs acabam com três backends

Modo Automático fica "especial" e ganha endpoints próprios. Rebenta §8.

**Mitigação:**
- Contrato único `GenerationEngine.generate_piece()` definido *antes* da Fase 3 e imutável entre Fase 3 e 4.
- Ao final da Fase 4, fazer checagem explícita: "os 3 modos realmente chamam as mesmas funções do engine?". ADR em `docs/decisions/`.

### D.4 Risco: motor de IA inventa argumento (viola "replica, não substitui")

LLM pode gerar texto plausível do zero mesmo com instrução pra só costurar.

**Mitigação:**
- Instrução explícita no prompt `compose_piece.md`: "use apenas o conteúdo fornecido; não introduza argumentos ou citações novas; adapte valores/datas/nomes".
- Teste de regressão: pra um input controlado, o output não pode conter tokens fora da união do input + fragmentos selecionados + dados do caso (heurística, mas detecta alucinação grosseira).
- Observabilidade Langfuse marca todas as gerações; review manual de amostra semanal durante as 4 primeiras semanas com clientes.

### D.5 Risco: custo de LLM explode com escritório que sobe 50 peças

Extração usa Claude com texto longo — facilmente 30-50k tokens por peça.

**Mitigação:**
- Limite rígido de 10 peças no onboarding (§3.2) já mitiga metade.
- Uploads incrementais processam peça por peça com fila controlada.
- Prompt caching no bloco de contexto da área.
- Dashboard interno de custo por escritório (Langfuse + events) desde dia 1 — sem medir, não controla.

### D.6 Risco: usuário não enxerga valor na primeira peça gerada e desiste

O onboarding é o gargalo comercial.

**Mitigação:**
- Wizard obriga: upload → revisão → criar primeira peça. Em 60 minutos o advogado *tem* que ver a própria tese saindo numa peça.
- Logar métricas de conclusão por step do onboarding; alerta se drop-out num step passa de X%.
- Primeira peça sugerida usa o tipo de peça mais comum (configurável em `AreaConfig`) se o usuário não escolher.

---

## E. Pontos que o plano deixa explicitamente em aberto

Decisões que só fazem sentido decidir depois de começar a construir — não bloquear o início.

1. **Qual editor rico usar** (Tiptap vs Lexical vs Slate) — decidir no começo da Fase 3, em função do suporte a "marks de origem" necessário para o checkpoint 2 do Automático.
2. **Provedor de transcrição de áudio** — Whisper (OpenAI) vs Gemini vs Deepgram. Benchmarkar com áudios reais de reuniões advogado-cliente na Fase 4.
3. **Parser de .pdf mais robusto** — `pdfplumber` basta ou precisa de `docling`/`llamaparse`? Testar na Fase 2 com material real.
4. **Versão exata dos modelos Claude** no momento da construção — a recomendação é "Opus pra composição, Sonnet pra extração" mas a variante exata se escolhe no dia. A interface de provider abstrai isso.
5. **Formato do "case_data" por tipo de peça** — está declarado que vive na config, mas o shape exato (campos, validação) de `peticao_inicial.yaml` vs `recurso_ordinario.yaml` precisa ser refinado com input jurídico, provavelmente durante a Fase 3.
6. **Política de retenção de dados e LGPD** — plan aponta o mínimo (Fase 7), mas o nível de formalização (DPIA, contrato de operador, etc.) depende de qual cliente vem primeiro. Resolver antes de assinar o primeiro contrato pago.
7. **Branding e copy definitivos** — README diz que fica em conversa separada. A UI do MVP usa placeholders neutros ("o Produto", "a Plataforma") até a decisão chegar. Não bloqueia.
8. **Modelo comercial** (preço, cobrança, limite de uploads por plano) — bloqueia só o ato de vender; não bloqueia build.
9. **Avaliação automatizada da qualidade de geração de peça** — na Fase 4 vai ficar claro se precisamos de um "LLM-as-judge" para regredir qualidade entre deploys. Decisão pós-Fase 4.
10. **Onboarding de novas áreas** (previdenciário, família) — fora do MVP, mas a Fase 7 deve confirmar que o processo "criar `config/areas/<nova>/` + testes" é realmente suficiente. Se não for, é dívida arquitetural a tratar antes da segunda área entrar.

---

## Apêndice — Resumo de uma página para kickoff

- **Stack:** Next.js + React/TS + Tailwind no front; FastAPI + Pydantic no back; Postgres 16 + pgvector; Redis + arq pra filas; Cloudflare R2 pra arquivos; Clerk pra auth; Claude (Anthropic) + Voyage embeddings pra IA; Sentry + Langfuse pra observabilidade.
- **Pilar central:** `config/areas/trabalhista/` em YAML versionado é a única casa de lógica trabalhista.
- **Backend único** servindo Manual/Sugerido/Automático via `GenerationEngine.generate_piece()`.
- **Fases:** 0 Fundação → 1 Auth+Upload → 2 Ingestão+Revisão (gargalo técnico) → 3 Manual → 4 Sugerido+Auto → 5 Colaboração → 6 Analytics → 7 Polimento.
- **Prazo ordem de grandeza:** 13 a 18 semanas até MVP de produção.
- **Primeiro risco a matar:** qualidade da Fase 2 — montar conjunto de avaliação com 20-30 peças reais *antes* de começar a iterar.
