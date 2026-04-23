# [nome-do-produto]

Plataforma de memória profissional com IA para advogados. MVP focado em peças trabalhistas.

Este repositório contém o produto. O README serve pra você (e pro Claude Code) entrar no projeto sem contexto prévio e saber onde estão as coisas, o que já foi decidido, e qual o próximo passo.

O nome do produto e da empresa ainda não foram definidos — ficam como decisão em aberto.

---

## O que é este produto, em uma linha

O advogado sobe seu próprio acervo de peças; o sistema extrai teses, pedidos e jurisprudências do acervo; e, ao gerar novas peças, a IA compõe usando o material do próprio advogado — preservando estilo, argumentos e referências.

Não é "IA que escreve peça jurídica". É "IA que replica o jeito do advogado escrever, usando o trabalho passado dele mesmo".

---

## Onde está o contexto completo

O spec do MVP é o documento autoritativo deste projeto. Qualquer decisão de construção precisa ser consistente com ele. Se algo que você está prestes a fazer não está alinhado com o spec, pare e reveja o spec antes.

**Spec principal:** [`docs/specs/2026-04-22-memoria-profissional-juridica-mvp-design-v2.md`](docs/specs/2026-04-22-memoria-profissional-juridica-mvp-design-v2.md)

Leitura recomendada antes de começar qualquer coisa:

- §1 (posicionamento) — a diferença entre identidade ampla do produto e escopo trabalhista do MVP
- §2 (modelo de dados) — especialmente §2.1 sobre Área como entidade configurável
- §8 (pilares arquiteturais) — as constraints que valem pro projeto inteiro

---

## Princípios que não negociamos

Estes princípios guiam toda decisão. Se você está construindo algo que viola um deles, é sinal de que algo está errado — pare e reveja.

### 1. Área do direito é configuração, nunca hard-code

O MVP só cobre trabalhista, mas o produto é uma plataforma horizontal. Qualquer lógica específica de trabalhista precisa viver dentro da configuração da área trabalhista, nunca espalhada no código do produto.

Checklist de revisão: "essa lógica aqui seria verdadeira se a área fosse previdenciário? família? tributário?". Se a resposta for "não, precisaria de mudança", então ela está no lugar errado — mova para a configuração da área.

### 2. A IA replica o advogado, não o substitui

O motor de geração nunca escreve texto original do zero quando há material do advogado disponível. Sempre costura, adapta, reordena, reformula o acervo do próprio advogado. O trabalho da IA é mecânico (digitar, formatar, costurar), não cognitivo (escolher argumentos, inventar teses).

Caso de teste mental: se o advogado olhar pra uma peça gerada e não reconhecer como "minha forma de escrever", o produto falhou.

### 3. Revisão humana é obrigatória em pontos críticos

- Tela de revisão pós-upload é gate obrigatório (§3.5 do spec)
- Modo Automático tem dois checkpoints obrigatórios (§4.4 do spec)
- Não existe modo "black box" em que o advogado recebe peça pronta sem passar por validação

### 4. Reutilização máxima de código

Três UIs distintas (Manual, Sugerido, Automático) chamam o mesmo backend. Múltiplos tipos de peça (inicial, contestação, recurso, etc) compartilham o mesmo motor de geração. Múltiplas áreas do direito (futuro) compartilham o mesmo motor, variando apenas a configuração.

Se você está prestes a duplicar uma lógica "só pra esse caso aqui", pare e pense se não é sinal de que a abstração certa ainda não existe.

### 5. Vocabulário neutro na UI

A UI do produto não usa jargão específico de trabalhista como se fosse universal. Exemplos de termos a evitar em nomes de telas, botões, labels, mensagens de erro:

- "Reclamação" / "reclamante" / "reclamada" → "peça" / "partes"
- "CLT" / "TST" / "súmulas do TST" → referências configuráveis por área
- "Audiência trabalhista" → termos configuráveis

Termos específicos só aparecem quando o usuário está trabalhando numa peça daquela área, e vêm da configuração da área.

---

## Estrutura do repositório

```
/
├── README.md                       este arquivo
├── Makefile                        atalhos (make install, make dev-api, etc)
├── package.json                    raiz de npm workspaces
├── .github/workflows/ci.yml        lint + typecheck + testes em PR
├── docs/
│   ├── specs/                      spec do MVP (v2 aprovado)
│   ├── plans/                      plano de implementação (v1 aprovado)
│   └── decisions/                  ADRs (ainda vazio)
├── apps/
│   ├── api/                        backend FastAPI + loader de AreaConfig
│   └── web/                        frontend Next.js 15 (App Router)
└── config/
    └── areas/
        └── trabalhista/
            ├── area.yaml           metadados, partes, tribunais, modelos
            └── piece_types/        um arquivo por tipo de peça
```

Regra de ouro: qualquer lógica específica de trabalhista vive em `config/areas/trabalhista/`. Código em `apps/` nunca contém literais como "CLT", "TST", "Reclamante" — eles só podem vir da config.

## Comandos essenciais

Pré-requisitos: Python 3.12+, Node 22+, npm 10+.

```bash
make install        # instala backend (venv em apps/api/.venv) e frontend
make test           # roda pytest no backend + typecheck no frontend (CI faz o mesmo)
make lint           # ruff na api + eslint no web
make typecheck      # mypy strict na api + tsc --noEmit no web

# desenvolvimento em dois terminais:
make dev-api        # uvicorn :8000, rota /health
make dev-web        # next dev :3000, rota /api/health
```

---

## Próximo passo

O spec foi aprovado. A próxima etapa é gerar o **plano de implementação** usando a skill `writing-plans`.

Como fazer:

1. Abrir o Claude Code neste repositório
2. Pedir: "leia o spec em `docs/specs/2026-04-22-memoria-profissional-juridica-mvp-design-v2.md` e invoque a skill `writing-plans` para gerar o plano de implementação"
3. O Claude Code vai produzir o plano em `docs/plans/` e, a partir dele, começar a construir o produto em fases

---

## Stack e infraestrutura

Ainda não decidido. São decisões em aberto listadas no §9 do spec:

- Framework frontend e backend
- Banco de dados
- Modelo de IA (Claude é a aposta provável, mas não está decidido formalmente)
- Infraestrutura de hosting
- Sistema de autenticação
- Ferramentas de observabilidade

Essas decisões devem ser feitas pelo plano de implementação, com trade-offs explícitos.

---

## Decisões em aberto (além do stack)

Lista completa está no §9 do spec. Resumo:

- Nome da empresa e do produto
- Design visual (cores, tipografia, branding)
- Preço e modelo comercial
- Plano de go-to-market
- Compliance LGPD e segurança de dados
- Roadmap pós-MVP (ordem de entrada de próximas áreas do direito)

Essas decisões **não bloqueiam** o início da construção. Elas podem ser tomadas em paralelo ao desenvolvimento técnico, em conversas separadas de brainstorming.

---

## Restrições e contexto do projeto

**Runway limitado.** Cada decisão técnica precisa considerar o custo em tempo e dinheiro. "O que seria o ideal" não é o critério — o critério é "o mínimo viável que entrega o valor".

**Construção com Claude Code.** Impõe disciplina extra em:
- Escopo claro por módulo (o que é, o que faz, o que depende)
- Testes automatizados sempre
- Documentação explícita de cada interface interna
- Commits pequenos e descritivos

**Produto ambicioso desde o MVP.** O MVP cobre 5+ tipos de peça, 3 modos de geração, colaboração de escritório, versionamento, analytics. Isso é muito escopo. Disciplina de execução vai importar mais do que velocidade bruta.

---

## Como contribuir (ou pedir pro Claude Code contribuir)

1. Leia o spec completo antes de qualquer tarefa não-trivial
2. Siga o plano de implementação — se ele não cobre o que você está fazendo, isso é sinal de que precisa atualizar o plano primeiro
3. Ao encontrar ambiguidade, marque e volte ao spec (ou me chame pra revisar)
4. Ao encontrar contradição no spec, pare e levante — não invente interpretação

---

## Dúvidas conceituais sobre o produto

Pra questões de produto, posicionamento, UX, estratégia, branding, GTM, pricing — a Stephanie está revisando esses temas em conversas separadas de brainstorming (ambiente Claude.ai). Quando uma decisão for tomada, ela entra no spec ou em documento próprio em `docs/decisions/`.

Pra questões técnicas de construção — o Claude Code é o ambiente certo.
