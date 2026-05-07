# Análise estrutural de peças trabalhistas TRT-7

> Documento de pesquisa pra fixtures sintéticos do iajuridica.
> NÃO contém texto literal de peças reais — só padrões observados.

## Metodologia

Análise de 6 peças do TRT-7 (julho/2024 a abril/2026), via PDPJ.
Composição: 3 iniciais + 1 contestação + 1 sentença + 1 recurso ordinário.
Decisão: parar em 6 peças porque os padrões já se repetiram suficientemente para extrair templates.

## Petição Inicial — esqueleto

1. Cabeçalho institucional (logo, OAB, contato)
2. Endereçamento ao juízo
3. Identificação do tipo de ação (sumaríssimo ou ordinário)
4. Qualificação completa de reclamante e reclamada (CPF, RG, CNPJ, endereços)
5. Múltiplas reclamadas quando há terceirização
6. DAS NOTIFICAÇÕES (opcional, escritórios maiores)
7. DA JUSTIÇA GRATUITA (quase sempre) - arts 98/99 CPC + 790 §4º CLT + Lei 1.060/50 + 7.115/83 + CF/88 art. 5º LXXIV
8. DA LIQUIDAÇÃO DOS PEDIDOS (valores estimativos, não máximos)
9. DO JUÍZO 100% DIGITAL (Resolução 345/2020 CNJ)
10. DO INTERESSE NA CONCILIAÇÃO
11. DO CONTRATO DE TRABALHO / DOS FATOS
12. DO MÉRITO - subseções por tese (CAIXA ALTA), padrão: fato → fundamento legal → jurisprudência → cálculo → pedido com valor
13. DOS HONORÁRIOS ADVOCATÍCIOS (15% do art. 791-A CLT)
14. DOS JUROS E CORREÇÃO (art. 879 CLT + Súmulas 200 e 381 TST)
15. DA EXIBIÇÃO DE DOCUMENTOS (inversão do ônus)
16. DOS PEDIDOS - lista enumerada A, B, C
17. Tabela de cálculo final
18. Valor da causa
19. Protesto por provas
20. Local, data, assinatura digital, OAB

### Padrão de subseção por tese (interno)

```
[NOME DA TESE EM CAIXA ALTA]

[Fato concreto que gera o direito]
[Fundamento legal — CLT, CF/88, súmulas TST]
[Bloco recuado em itálico: jurisprudência transcrita]
[Cálculo monetário detalhado com conta exposta]
[Frase final: "Requer a condenação ao pagamento de R$ X.XXX,XX"]
```

## Contestação — esqueleto

1. Cabeçalho do escritório do reclamado
2. Endereçamento ao juízo
3. Identificação - "vem CONTESTAR a Reclamatória ajuizada por [nome]"
4. PRELIMINARES - juízo digital, limitação dos valores (CLT 840 §1º), impugnação ao valor da causa
5. DO MÉRITO - prescrição quinquenal (art. 7º XXIX CF/88), tese por tese contesta
6. IMPUGNAÇÃO À JUSTIÇA GRATUITA
7. HONORÁRIOS DE SUCUMBÊNCIA (art. 791-A CLT contra autora)
8. PEDIDO DE IMPROCEDÊNCIA TOTAL

### Estratégias defensivas observadas

- Empresa em recuperação judicial: invoca Súmula 388 TST por analogia (não paga multas 467 e 477)
- Limitação dos valores aos pedidos (art. 840 §1º CLT)
- Impugnação genérica de documentos + pedido de inversão do ônus
- Negativa de habitualidade de horas extras + pedido de prova oral
- Pedido de oitiva de testemunhas + pedido de perícia (insalubridade/periculosidade)

## Sentença — esqueleto (rito sumaríssimo)

1. Cabeçalho do tribunal
2. Identificação das partes
3. SENTENÇA
4. 1. RELATÓRIO - "Dispensado. Rito sumaríssimo. Art. 852-I, CLT" ou relatório completo (rito ordinário)
5. 2. FUNDAMENTAÇÃO
   - 2.1 PRELIMINARMENTE - decide impugnações de valor da causa, limitação, justiça gratuita
   - 2.2 PREJUDICIAL DE MÉRITO - decide prescrição
   - 2.3 DO MÉRITO - tese por tese: alegação autor + alegação ré + análise probatória + decisão
6. 3. DISPOSITIVO - "julgo PROCEDENTE/IMPROCEDENTE/PROCEDENTE EM PARTE", lista verba por verba, custas, honorários sucumbenciais
7. Local, data, assinatura digital do magistrado

### Estilo de magistrado

- Linguagem formal, impessoal, técnica
- Cita súmulas e jurisprudência consolidada
- Trata partes como "parte autora", "reclamante", "reclamada"
- "Não lhe assiste razão" / "Assiste razão à reclamada"
- Reconhece fato notório
- Aponta fundamento técnico até para impugnações que rejeita

## Recurso Ordinário — esqueleto

1. Cabeçalho do escritório
2. Endereçamento ao juízo (vai em primeiro grau pra subir)
3. Identificação - "não se conformando data venia com a decisão, interpor RECURSO ORDINÁRIO para o Egrégio TRT da __ Região"
4. RAZÕES (peça separada)
5. PRELIMINARMENTE - tempestividade (8 dias úteis art. 895 CLT), preparo (depósito + custas ou isenção), gratuidade
6. DO MÉRITO - tópico por tópico, "data venia, merece reforma"
7. DOS PEDIDOS - "conhecimento e provimento", "reforma para julgar improcedente", "em sucessão, redução do quantum"

### Estilo defensivo

- Tom respeitoso ("data venia", "respeitosamente", "com a devida vênia")
- Reconhece argumentos da sentença antes de discordar
- Pedido subsidiário "em sucessão" / "em caso de não acolhimento"

## Catálogo de teses

### Verbas Rescisórias
- Aviso prévio indenizado, proporcional ao tempo (art. 487 CLT, Lei 12.506/2011, Súmula 380 TST)
- Saldo de salário (art. 462 CLT)
- Férias proporcionais + 1/3 (arts 129/130 CLT, art. 7º XVII CF/88)
- 13º salário proporcional (Lei 4.090/1962, art. 7º VIII CF/88)
- FGTS contratual (Lei 8.036/90, art. 15)
- Multa 40% sobre FGTS (Lei 8.036/90, art. 18 §1º)
- Multa art. 467 CLT (50% sobre incontroverso)
- Multa art. 477 CLT (1 salário, atraso > 10 dias)
- Liberação guias FGTS e seguro-desemprego (Súmula 389 TST como indenização substitutiva)

### Jornada e Horas Extras
- Horas extras com adicional 50% (art. 7º XIII CF/88, art. 59 CLT)
- Reflexos em DSR, aviso prévio, 13º, férias, FGTS+40%, multa 477
- DSR em dobro (Súmulas 146 e 147 TST)
- Intervalo intrajornada (art. 71 §4º CLT)
- Intervalo interjornadas (art. 66 CLT)
- Banco de horas irregular - descaracterização (Súmula 85 TST)
- Cálculo: salário/220 (44h) ou /200 (40h)

### Adicionais
- Periculosidade 30% (art. 193 CLT, NR-16)
  - Tese clássica do tanque suplementar >200L em motorista
  - Tese de inflamáveis, eletricidade, segurança patrimonial
- Insalubridade 10/20/40% (art. 192 CLT, NR-15)
  - Súmula 289 TST - simples fornecimento de EPI não exime
  - Pedido subsidiário "em caso de não acolhimento da periculosidade"
  - Não-cumulação - escolhe o mais benéfico
- Adicional noturno 20% (art. 73 CLT) - hora reduzida 52'30"
- Reflexos em todas as verbas

### Vínculo e Enquadramento
- Reconhecimento de vínculo (art. 3º CLT - 4 elementos: pessoalidade, habitualidade, subordinação, onerosidade)
- Anotação CTPS sob multa diária
- Equiparação salarial (art. 461 CLT)
- Acúmulo de função (art. 456 §único CLT)

### Rescisão
- Rescisão indireta (art. 483 CLT - alíneas a-g)
  - Alínea a: serviços superiores às forças
  - Alínea c: perigo manifesto
  - Alínea d: não cumprimento de obrigações
  - Alínea e: rigor excessivo, ofensas à honra
- Reversão de justa causa (art. 482 CLT)
- Dispensa discriminatória (Lei 9.029/95, Súmula 443 TST) - dobro de remuneração

### Dano Moral
- Assédio moral ambiental ou pessoal
- In re ipsa - dano presumido pela gravidade
- Fundamento: art. 5º X CF/88, arts 186, 187, 927 CC
- Quantum típico: R$ 5k a R$ 30k
- Tipos: alojamento precário, alimentação imprópria, mora salarial, uso indevido de imagem

### Variáveis Salariais
- Diferenças de comissões (Lei 3.207/57)
- Reflexos de comissões (média)
- Gratificação por tempo de serviço (anuênios, quinquênios)
- Gratificação ajustada (verbal ou tácita)
- Prêmio assiduidade

### Responsabilidade
- Subsidiária - Súmula 331 IV TST (terceirização)
- Solidária - art. 2º §2º CLT (grupo econômico)
- Sucessão trabalhista - arts. 10 e 448 CLT

### Inconstitucionalidades pleiteadas
- Art. 790-B caput e §4º CLT (custas periciais para JG)
- Art. 791-A §4º CLT (sucumbência para JG)
- Fundamento: CF/88 art. 5º LXXIV + Enunciado 100 Anamatra

### Pedidos Acessórios
- Retificação do PPP
- Inversão do ônus (CDC 6º VIII por analogia)
- Expedição de ofícios (MTb, INSS, CEF, MPT)
- Multa diária por descumprimento
- Tutela antecipada para anotação CTPS

## Padrões de citação jurisprudencial

```
[Frase introdutória] "Vejamos:"
[CABEÇALHO DA SÚMULA EM CAIXA ALTA]
[Texto recuado em itálico]
[Identificação: tribunal, processo, relator, data]
```

### Fontes mais citadas

- TST súmulas: 146, 147, 200, 289, 331, 380, 381, 388, 389, 443
- TST RR (jurisprudência específica)
- TRT-7 e outros TRTs
- OJs da SBDI-1
- Enunciados da Anamatra
- STF: ARE 709212 (FGTS prescrição), ADIs trabalhistas

## Tabelas de cálculo (padrão)

```
| DESCRIÇÃO DAS VERBAS | VALOR R$ |
| Aviso Prévio (XX dias) | R$ X.XXX,XX |
| Saldo de Salário | R$ XXX,XX |
| Férias prop + 1/3 | R$ X.XXX,XX |
| 13º Proporcional | R$ X.XXX,XX |
| FGTS + Multa 40% | R$ X.XXX,XX |
| Multa Art. 467 | R$ X.XXX,XX |
| Multa Art. 477 | R$ X.XXX,XX |
| --- HORAS EXTRAS --- |  |
| HE período laborado | R$ XX.XXX,XX |
| Reflexos (vários) | R$ X.XXX,XX |
| --- PERICULOSIDADE --- |  |
| Periculosidade todo período | R$ XX.XXX,XX |
| Reflexos (vários) | R$ X.XXX,XX |
| Honorários 15% | R$ X.XXX,XX |
| TOTAL | R$ XXX.XXX,XX |
```

## Variações de estilo entre escritórios

### Escritório solo (advogado individual)
- Cabeçalho simples (nome + OAB + endereço + email)
- Peças enxutas (9-15 páginas)
- Foco em teses essenciais
- Cálculos simples
- Linguagem direta

### Escritório com timbre (porte médio)
- Cabeçalho elaborado (logo, marca)
- Peças densas (15-30 páginas)
- Subseções numeradas (V.1, VI.1, VI.2)
- Kitchen sink (muitas teses)
- Citação jurisprudencial farta
- "Juízo 100% digital" sempre presente

### Escritório de defesa empresarial
- Foco em preliminares fortes
- Súmulas favoráveis ao reclamado
- Pedidos subsidiários estruturados
- Tom combativo na contestação, respeitoso no recurso

## Peças analisadas (registro)

1. **0000118-28.2026.5.07.0039** (São Gonçalo do Amarante) - Inicial sumaríssimo verbas rescisórias / Paquetá Calçados em recuperação judicial / escritório solo
2. **0000495-60.2025.5.07.0030** (Caucaia) - Inicial ordinário periculosidade + HE + DSR / B&C Logística / motorista carreteiro / tese tanque suplementar
3. **0001113-05.2025.5.07.0030** (Caucaia) - Inicial ordinário vínculo + rescisão indireta + adicionais + dano moral / Construtora Manaira + Condomínio / Wolf Advogados
4. **0000118-28** - Contestação (KW Adv defendendo Paquetá) / padrão defesa empresarial em recuperação
5. **0000118-28** - Sentença (Magistrada Daiana Gomes Almeida, Vara Única SGA) / procedência parcial
6. **0000118-28** - Recurso Ordinário (KW Adv recorrendo) / foco em isenção de multas por recuperação
