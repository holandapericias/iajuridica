# Memória profissional jurídica com IA — spec do MVP

**Data:** 22 de abril de 2026
**Versão:** 2 (reposicionamento pra plataforma ampla com MVP trabalhista)
**Autora:** Stephanie (produto) com apoio do Claude (brainstorming)
**Status:** aprovado em 2026-04-22
**Escopo deste documento:** especificação do produto (o que ele faz e como funciona)
**Fora do escopo:** plano de negócio, pricing, GTM, branding, arquitetura técnica detalhada, plano de implementação

---

## 1. Posicionamento

### 1.1 Problema

Advogados escrevem peças processuais repetitivas. Escritórios de massa — trabalhista, consumidor, previdenciário, bancário, família — chegam a produzir dezenas ou centenas de peças por mês, cada uma com estrutura altamente padronizada e combinações finitas de teses jurídicas. Esse trabalho consome tempo desproporcional ao valor cognitivo que agrega: o advogado está, na prática, recortando, colando e adaptando texto do próprio acervo antigo, num trabalho quase mecânico.

As ferramentas atuais de IA jurídica (Harvey, CoCounsel, Lawgorithm, ChatGPT, Claude direto) abordam o problema oferecendo "IA jurídica de alta qualidade" — geram texto genérico, usando argumentos que não são do advogado, em estilo que não é o dele, citando jurisprudências que não são as que ele confia. O resultado: o advogado precisa reescrever tudo, e a IA vira curiosidade, não ferramenta.

### 1.2 Proposta de valor

O produto é uma **plataforma de memória profissional com IA** para advogados. O advogado sobe seu próprio acervo de peças; o sistema extrai, organiza e cataloga os componentes reutilizáveis desse acervo (teses, pedidos, jurisprudências); e, na geração de novas peças, a IA compõe usando **o próprio material do advogado**, preservando estilo, argumentos e referências.

A IA não substitui o pensamento do advogado. A IA automatiza o trabalho braçal (digitar, formatar, recortar, colar, costurar) que o advogado já faz mecanicamente a partir do próprio trabalho passado.

### 1.3 Identidade do produto vs escopo do MVP

**Identidade do produto (permanente):** plataforma horizontal de memória profissional para advogados de qualquer área do direito. A arquitetura, o vocabulário interno, a marca, a comunicação institucional e a visão de longo prazo refletem essa amplitude.

**Escopo do MVP (temporário):** o primeiro módulo cobre área trabalhista. É a primeira área a ser suportada porque tem mercado claro e validável (escritórios de massa trabalhistas são um ICP reconhecível), mas não define o produto. Áreas adicionais entrarão em fases posteriores sem reescrita arquitetural.

**Consequência para o design:** o produto é construído como "plataforma + módulo de trabalhista", nunca como "produto de trabalhista". Toda decisão arquitetural, de UI e de conteúdo respeita esse princípio. O usuário do MVP, no entanto, vê apenas o produto funcionando — a existência de outras áreas no roadmap não aparece na UI, pra não gerar expectativa ou ruído.

### 1.4 Público-alvo comercial do MVP

Escritórios de advocacia trabalhista brasileira de operação em massa, dos dois lados (autor e réu). A comunicação comercial do MVP foca neste segmento, enquanto a comunicação institucional (landing page principal, pitch para investidores, marca) reflete a visão ampla de plataforma.

---

## 2. Conceitos e modelo de dados

### 2.1 Área do direito como entidade configurável

**Área do direito** é uma entidade de primeira classe no sistema. Cada Área carrega sua própria configuração: lista de tipos de peça suportados, estrutura (partes fixas) de cada tipo de peça, nomenclatura específica (como se chamam as partes processuais, quais tribunais são referência, quais códigos e legislações são aplicáveis), e parâmetros do motor de IA (prompts, regras de seleção de teses, heurísticas de extração).

No MVP existe apenas a configuração da **área trabalhista**. Adicionar outra área no futuro é criar nova configuração — não é reescrever o produto. Esta é uma constraint arquitetural crítica: nenhuma lógica específica de trabalhista pode estar hard-coded no produto. Tudo que for específico de uma área vive dentro da configuração daquela área.

### 2.2 Tipos de peça

Cada Área define sua lista de tipos de peça. Para a área trabalhista no MVP:

- Petição inicial
- Contestação
- Réplica / impugnação à contestação
- Recurso ordinário
- Contrarrazões
- Embargos de declaração
- Recurso de revista
- Petições incidentais (emenda, manifestação sobre prova, pedido de adiamento, etc)

Cada tipo de peça tem estrutura fixa própria (partes diferentes, insumos diferentes), mas todos os tipos — e todas as áreas no futuro — compartilham o mesmo motor subjacente de geração (retrieval + prompt de estilo + composição). O que varia entre tipos e entre áreas é configuração declarativa: lista de partes fixas, tipo de insumo aceito, lógica de seleção inicial de teses. O código de núcleo é compartilhado.

### 2.3 Estrutura de uma peça

Uma peça tem dois níveis hierárquicos:

**Partes fixas (esqueleto):** a lista varia conforme o tipo de peça — para uma petição inicial trabalhista pode ser cabeçalho, qualificação das partes, dos fatos, do direito, dos pedidos, do valor da causa, das provas, fecho; para contestação muda; para recurso muda mais. Cada tipo de peça tem sua lista própria definida na configuração da área.

**Subpartes modulares (teses):** dentro de partes específicas da peça (tipicamente "Do Direito" e "Dos Pedidos", mas isso também é configurável por tipo de peça) entram blocos reutilizáveis, cada um correspondente a uma tese jurídica.

### 2.4 Tese — a unidade central do sistema

Uma **tese** é a unidade reutilizável do banco. Cada tese pertence a uma Área e contém três componentes vinculados:

1. **Fragmento argumentativo** — texto que entra na parte argumentativa da peça (em trabalhista, "Do Direito")
2. **Pedido correspondente** — texto que entra na parte dispositiva da peça (em trabalhista, "Dos Pedidos")
3. **Jurisprudências vinculadas** — súmulas, orientações, acórdãos e decisões extraídos das peças que usaram essa tese

Quando o advogado adiciona a tese a uma peça, o sistema injeta o fragmento argumentativo na parte argumentativa, o pedido na parte dispositiva, e tem disponíveis as jurisprudências vinculadas para inserir no texto conforme apropriado.

Nota: os termos "parte argumentativa" e "parte dispositiva" são abstrações internas. Na UI o usuário vê os nomes reais de cada parte na área em que está trabalhando ("Do Direito", "Dos Pedidos", etc.).

### 2.5 Variantes de uma tese

Uma mesma tese pode ter **variantes** legítimas para contextos diferentes. Exemplo em trabalhista: "horas extras" pode aparecer com configuração de banco 44h, banco 40h, ou cargo de confiança — são três variantes da mesma tese, não três teses separadas.

Na fragmentação do acervo (ver §3), a IA detecta essas variantes e as agrupa sob a mesma tese-mãe. No uso da tese, o advogado (ou a IA) seleciona qual variante se aplica ao caso em questão.

### 2.6 Visibilidade de teses

Cada tese tem um dos três níveis de visibilidade:

- **Privada** — só o advogado que criou vê
- **Escritório** — compartilhada com todos os advogados do mesmo escritório
- **Plataforma** (fora do escopo do MVP) — banco curado da plataforma, não existe no MVP

### 2.7 Versionamento

Cada edição numa tese cria uma nova versão. O histórico completo é preservado. O advogado pode ver versões anteriores e reverter se desejar.

### 2.8 Entidades organizacionais

- **Escritório** — organização no sistema. Tem advogados vinculados e um acervo de teses com visibilidade "escritório". No MVP, um escritório pode ter teses de qualquer área do direito suportada pela plataforma (hoje: só trabalhista).
- **Advogado (usuário)** — conta individual vinculada a um escritório. Tem um papel (sócio, advogado pleno, estagiário).
- **Peça** — documento gerado pelo sistema, pertence a um advogado e a um escritório, vinculada a uma área e a um tipo de peça.

### 2.9 Papéis e permissões

- **Sócio** — acesso total. Pode criar, editar e excluir qualquer tese do escritório. Vê o dashboard de analytics.
- **Advogado pleno** — pode criar e editar teses privadas e do escritório. Não exclui teses de outros advogados.
- **Estagiário** — pode usar teses de qualquer visibilidade para gerar peças. Pode criar teses privadas. Edições em teses do escritório ficam como "sugestão" e precisam de aprovação.

---

## 3. Onboarding e upload do acervo

### 3.1 Princípio do onboarding

O onboarding é guiado, em formato wizard. O objetivo é levar o advogado, em uma única sessão de 30-60 minutos, do cadastro até ter um banco inicial validado e gerar sua primeira peça com o produto.

### 3.2 Lote reduzido no primeiro upload

No onboarding, o sistema limita o upload inicial a um lote pequeno (5 a 10 peças). Essa restrição existe para manter a etapa de revisão tolerável em tempo.

O advogado é instruído a escolher peças **representativas** de seus casos mais comuns — não as mais complicadas, não as mais simples, mas as que refletem o trabalho cotidiano dele.

### 3.3 Formatos suportados

- `.docx` (Microsoft Word)
- `.pdf` nativo (gerado digitalmente, não escaneado)

PDF escaneado com OCR e integração direta com sistemas de tribunal ficam fora do escopo do MVP.

### 3.4 Processamento automático (primeira passada)

Para cada peça submetida, a IA executa em paralelo, usando a configuração da área à qual a peça pertence:

1. **Segmentação** — identifica as partes fixas da peça e, dentro das partes marcadas como "receptoras de teses" na configuração da área, detecta as subpartes candidatas
2. **Agrupamento** — cruza teses com variantes detectadas entre peças. Teses equivalentes viram uma só, com variantes explícitas
3. **Extração de jurisprudência** — detecta citações de fontes autoritativas no texto (a lista de fontes relevantes vem da configuração da área), e vincula cada citação à tese em cuja subparte ela aparece

### 3.5 Tela de revisão (gate obrigatório)

Antes de salvar qualquer coisa no banco do advogado, o sistema apresenta uma **tela de revisão** onde todas as teses extraídas são exibidas. O advogado percorre tese por tese e pode:

- Aprovar como está
- Editar título, fragmento argumentativo, pedido
- Separar variantes que a IA agrupou erroneamente
- Fundir teses que a IA separou erroneamente
- Descartar teses inadequadas
- Editar as jurisprudências vinculadas

A revisão é **obrigatória**. Não é possível seguir para o uso do produto sem ter passado por essa tela. O objetivo não é só qualidade do banco — é calibrar expectativa (a IA erra, você corrige) e transferir propriedade psicológica do banco pro advogado.

### 3.6 Aprendizado progressivo

Em uploads subsequentes ao primeiro, o sistema usa o banco já validado como referência de estilo e estrutura do advogado. Isso significa:

- A segmentação fica mais precisa (aprende os padrões estruturais do escritório)
- O agrupamento fica mais conservador para teses já existentes
- A tela de revisão prioriza teses novas ou variantes potencialmente novas, não pede nova revisão do que já foi validado

A tela de revisão continua existindo em uploads subsequentes, mas com escopo reduzido: em vez de exibir tudo que foi extraído, exibe apenas o que é novo (teses que não existiam no banco) ou suspeito (possíveis variantes novas de teses existentes). O que bate com alta confiança contra o banco validado é aceito sem revisão.

---

## 4. Fluxo de criação de nova peça

### 4.1 Seletor de modo

Ao iniciar a criação de uma nova peça, o advogado escolhe um de três modos:

- **Manual** — controle total, IA como suporte passivo
- **Sugerido** — IA sugere teses, advogado aprova
- **Automático** — IA executa, advogado valida em dois checkpoints

A escolha do modo define a interface da próxima tela. Os três modos compartilham o mesmo motor de geração subjacente; a diferença é no grau de controle do usuário.

### 4.2 Modo Manual

**Interface:** biblioteca de teses à esquerda + canvas de montagem à direita.

**Fluxo:**
1. Advogado seleciona o tipo de peça
2. Preenche dados do caso (partes, números, datas) em formulário estruturado
3. Navega na biblioteca de teses — filtra por tema, busca por texto, ordena por uso recente
4. Arrasta teses para o canvas. Quando uma tese tem variantes, seleciona qual variante usar
5. Pode adicionar jurisprudências específicas a teses selecionadas
6. Clica "gerar" — a IA compõe a peça usando as teses escolhidas, adaptando ao caso
7. Edita o resultado no editor final

A IA no modo manual faz apenas: costura dos fragmentos escolhidos na estrutura da peça, e adaptação de valores/datas/nomes aos fatos do caso. Não decide teses, não reescreve argumentação, não altera estilo.

### 4.3 Modo Sugerido

**Interface:** área de inputs + painel de teses sugeridas + canvas.

**Fluxo:**
1. Advogado seleciona tipo de peça e preenche dados do caso
2. Fornece insumo (o tipo de insumo válido é determinado pela configuração do tipo de peça): gravação da reunião com cliente (áudio), peça adversária (upload), documentos do caso (upload), ou resumo textual
3. Sistema processa o insumo e sugere uma lista de teses aplicáveis ao caso
4. Advogado revê a lista — pode remover teses sugeridas, adicionar outras da biblioteca, trocar variantes
5. Clica "gerar" — IA compõe a peça usando as teses aprovadas, adaptando ao caso
6. Edita no editor final

### 4.4 Modo Automático

**Interface:** inputs do caso + dois checkpoints explícitos + editor final.

**Fluxo:**
1. Advogado seleciona tipo de peça e preenche dados do caso
2. Fornece insumo (mesmo do modo sugerido)
3. Clica "gerar"

**Checkpoint 1 — Lista de teses:**
Sistema apresenta as teses que vai usar, com justificativa breve de cada uma ("horas extras — baseado em jornada de 12h relatada pelo cliente"). Advogado aprova, remove ou adiciona antes de seguir.

**Checkpoint 2 — Revisão do rascunho:**
Sistema gera a peça completa e apresenta no editor final, marcando visualmente qual trecho veio de qual tese. Advogado pode:
- Editar qualquer trecho livremente
- Pedir regeneração de uma tese específica ("regera a parte de dano moral")
- Pedir reescrita de um trecho arbitrário com instrução ("deixa mais enxuto", "cita mais jurisprudência")

Só depois do checkpoint 2 a peça é considerada finalizada.

### 4.5 Motor de geração (compartilhado)

Independente do modo e da área, o núcleo técnico da geração é o mesmo:

1. **Seleção de teses** — no modo manual, o advogado escolhe. Nos demais, a IA faz o match entre o insumo e o banco de teses do advogado/escritório
2. **Retrieval aumentado por estilo** — a IA busca no banco do advogado como teses similares foram redigidas no passado, e usa isso como referência de estilo
3. **Composição** — IA adapta os fragmentos selecionados aos fatos concretos do caso (valores, datas, detalhes), preservando a estrutura argumentativa e o vocabulário do advogado
4. **Montagem** — os fragmentos adaptados são encaixados nas partes fixas da peça, junto com cabeçalho, qualificação, etc

Os prompts específicos do motor vêm da configuração da área. Adicionar uma nova área é adicionar uma nova configuração de prompts; não exige mudar o código do motor.

---

## 5. Colaboração no escritório

### 5.1 Teses compartilhadas

Teses com visibilidade "escritório" aparecem na biblioteca de todos os advogados do escritório. Qualquer advogado pode usá-las para gerar peças.

### 5.2 Edições e aprovações

- Sócios e advogados plenos editam livremente teses do escritório
- Estagiários só conseguem sugerir edições, que ficam pendentes até um sócio ou pleno aprovar
- Toda edição em tese de escritório gera uma nova versão e fica registrada com autor e timestamp

### 5.3 Comentários em teses

Fora do escopo do MVP. Pode entrar em fase 2.

---

## 6. Analytics para o sócio

### 6.1 Dashboard

Acessível apenas ao papel "sócio". Contém:

- Peças geradas no período (filtros: tipo de peça, advogado, área do direito)
- Teses mais usadas no escritório
- Advogados mais produtivos (peças geradas / tempo)
- Taxa de edição pós-geração — quanto cada advogado edita o que a IA gera (métrica de qualidade percebida)
- Estimativa de horas economizadas no período (base para justificar valor da assinatura)

### 6.2 Exportação

Relatórios exportáveis em PDF para uso em reuniões de gestão do escritório.

---

## 7. Escopo fora do MVP

Explicitamente fora deste MVP. Divididos em dois grupos:

**Funcionalidades que entram em fases futuras do produto:**

- Banco curado de teses oferecido pela plataforma
- Integração com bases externas de jurisprudência (Jusbrasil, Escavador, etc)
- Integração com sistemas de tribunal (PJe, e-Proc, etc)
- Suporte a PDF escaneado (OCR)
- Comentários em teses
- Marketplace de teses entre escritórios
- App mobile

**Áreas do direito adicionais:**

- Previdenciário, consumidor, civil, família, tributário, etc — fazem parte do roadmap natural do produto. A arquitetura do MVP já prevê essa expansão. A ordem e o timing de entrada de cada área serão decididos com base em validação de mercado e demanda de clientes.

---

## 8. Pilares arquiteturais (breves, para o plano de implementação)

Estes pontos não são especificação de arquitetura técnica — ficam pro plano de implementação — mas precisam ser registrados aqui para orientar as decisões:

- **Área do direito como configuração, nunca como hard-code.** Esta é a constraint arquitetural mais importante. Qualquer lógica específica de trabalhista que for acidentalmente codificada fora da configuração da área é dívida técnica crítica, a ser tratada imediatamente. Vale um checklist de revisão periódica: "isso aqui seria verdadeiro para previdenciário? para família? para tributário?".
- **Reutilização máxima de código entre tipos de peça.** O motor de geração, o retrieval, o modelo de estilo e a costura de partes são compartilhados. O que varia entre tipos é configuração.
- **Reutilização máxima de código entre os três modos.** As três UIs são distintas, mas chamam o mesmo backend. A diferença é o que o usuário controla, não o que o sistema faz.
- **Construção com Claude Code como ferramenta principal.** Impõe disciplina em clareza de escopo por módulo, testes automatizados, e documentação explícita de cada interface interna.
- **Orçamento de tempo apertado.** Cada funcionalidade deste MVP precisa ser construída com foco em "o que é o mínimo viável que entrega o valor", não "o que seria o ideal".
- **Vocabulário neutro na UI.** A interface do produto não usa jargão específico de trabalhista como se fosse universal. Termos específicos de uma área ficam visíveis apenas quando o usuário está trabalhando numa peça daquela área, e vêm da configuração.

---

## 9. Decisões em aberto para próximas conversas

Estes pontos precisam ser definidos antes ou durante a implementação, mas não são pré-requisito para aprovar este spec:

- Stack técnico concreto (framework, banco de dados, modelo de IA, infra)
- Arquitetura detalhada (serviços, APIs internas, persistência, schema da configuração de área)
- Design visual (cores, tipografia, branding) — alinhado com identidade de plataforma ampla
- Nome da empresa e do produto
- Preço e modelo comercial
- Plano de go-to-market (focado em trabalhista no lançamento, mas com comunicação institucional ampla)
- Compliance LGPD e segurança de dados do cliente
- Roadmap pós-MVP — ordem de entrada das próximas áreas do direito e das próximas funcionalidades
