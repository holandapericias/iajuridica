"""
Contratos de dados do pipeline de ingestão (seção 2.3 de
`.superpowers/sdd/contratos-de-dados.md`).

Definidos aqui e consumidos por todas as etapas seguintes do pipeline
(classificação, segmentação, extração de teses, extração de jurisprudência e
agrupamento de teses). Os nomes e campos são interface congelada entre
tarefas: mudar aqui exige atualizar o documento de contratos.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class Citacao(BaseModel):
    """
    Uma citação de jurisprudência ou norma extraída de uma peça.

    `fonte_id` referencia um id declarado em `jurisprudence_sources.yaml` da
    área (ex.: "fonte_sumular"); `referencia` é a forma normalizada da
    citação (ex.: "Súmula 9 do Tribunal X").
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    fonte_id: str
    referencia: str
    trecho: str | None = None


class TeseCandidata(BaseModel):
    """
    Uma tese candidata extraída de um bloco argumentativo de uma peça.

    `fixed_part_id` identifica de qual parte fixa da peça (ex.: "parte_x")
    a tese foi extraída.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    titulo: str
    fragmento: str
    pedido: str | None = None
    fixed_part_id: str
    fundamentos: list[str] = []
    citacoes: list[Citacao] = []


class Segmento(BaseModel):
    """
    Um segmento do texto de uma peça correspondente a uma parte fixa.

    `start` e `end` são offsets de caractere no texto original da peça.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    fixed_part_id: str
    start: int
    end: int


class ResultadoIngestao(BaseModel):
    """
    Resultado da ingestão completa de uma peça processual.

    `authorship` é "advogado" ou "juizo". `teses` vem sempre vazia quando
    `authorship == "juizo"` (peças de juízo, como sentenças, não têm teses de
    parte a extrair).
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    piece_type_id: str
    authorship: str
    segmentos: list[Segmento]
    teses: list[TeseCandidata]


class GrupoDeTeses(BaseModel):
    """
    Um agrupamento de teses candidatas de peças diferentes consideradas a
    mesma tese jurídica.

    `membros` guarda pares (índice da peça no lote, índice da tese dentro
    dessa peça).
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    membros: list[tuple[int, int]]
    titulo_canonico: str
