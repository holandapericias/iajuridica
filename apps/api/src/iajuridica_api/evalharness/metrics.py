"""
Métricas de classificação e extração do runner de avaliação (Tarefa 12
antecipada).

Duas etapas: `runner.py` monta uma `PieceMetrics` por peça processada (tp,
fp, fn vindos do `MatchResult` do matcher); este módulo só agrega essa lista
num `RunReport`, sem falar com LLM nem tocar o corpus.

ADR-004 (denominador de extração): peças cujo tipo ESPERADO mapeia pra
autoria "juizo" (sentenças) ficam de fora de `precision_global`,
`recall_global`, `por_qualidade` e `por_tipo` -- o universo de extração é só
as peças autorais. Essas peças continuam contando em
`classificacao_acertos` / `classificacao_total`: elas passam pelo
classificador normalmente, só não geram tese candidata.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class PieceMetrics(BaseModel):
    """
    Métricas de uma única peça processada pelo runner de avaliação.

    `tipo_predito` é `None` quando o pipeline falhou antes (ou durante) a
    classificação -- não há tipo predito pra registrar. `erro`, quando
    presente, é a mensagem da exceção que interrompeu o processamento desta
    peça especificamente (a peça falha, o lote continua).
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    piece_id: str
    tipo_esperado: str
    tipo_predito: str | None
    classificacao_correta: bool
    n_extraidas: int
    n_gabarito: int
    tp: int
    fp: int
    fn: int
    precision: float
    recall: float
    erro: str | None = None
    pares_judge: int = 0
    pares_deterministicos: int = 0


class RunReport(BaseModel):
    """
    Relatório agregado de uma execução do runner de avaliação.

    `precision_global` e `recall_global` são micro-médias (soma de tp, fp,
    fn de todas as peças autorais, não média das precisions por peça) sobre
    as peças autorais apenas (ADR-004). `por_qualidade` e `por_tipo` são a
    mesma micro-média, particionada por qualidade redacional e por tipo de
    peça esperado, também só sobre peças autorais.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    por_peca: list[PieceMetrics]
    classificacao_acertos: int
    classificacao_total: int
    precision_global: float
    recall_global: float
    por_qualidade: dict[str, tuple[float, float]]
    por_tipo: dict[str, tuple[float, float]]
    input_tokens: int
    output_tokens: int


def _micro(pecas: list[PieceMetrics]) -> tuple[float, float]:
    """Micro-média de precision/recall sobre `pecas`: soma tp/fp/fn antes de dividir."""
    soma_tp = sum(p.tp for p in pecas)
    soma_fp = sum(p.fp for p in pecas)
    soma_fn = sum(p.fn for p in pecas)
    precision = soma_tp / (soma_tp + soma_fp) if (soma_tp + soma_fp) > 0 else 0.0
    recall = soma_tp / (soma_tp + soma_fn) if (soma_tp + soma_fn) > 0 else 0.0
    return precision, recall


def compute_report(
    resultados: list[PieceMetrics],
    qualidades: dict[str, str],
    authorship_por_tipo: dict[str, str],
    input_tokens: int,
    output_tokens: int,
) -> RunReport:
    """
    Agrega `resultados` (uma `PieceMetrics` por peça processada) num
    `RunReport`.

    `qualidades` mapeia piece_id -> qualidade redacional (ex.: "boa",
    "ruim"), usado só pra particionar `por_qualidade`. `authorship_por_tipo`
    mapeia `tipo_esperado` -> autoria ("advogado" ou "juizo"), usado pra
    aplicar a exclusão do ADR-004: peças cujo tipo esperado mapeia pra
    "juizo" ficam de fora de `precision_global`, `recall_global`,
    `por_qualidade` e `por_tipo`, mas continuam contando em
    `classificacao_acertos` / `classificacao_total`.

    Lista vazia devolve um relatório com todos os agregados neutros (0 ou
    dicionário vazio), sem levantar `ZeroDivisionError`.
    """
    classificacao_total = len(resultados)
    classificacao_acertos = sum(1 for p in resultados if p.classificacao_correta)

    autorais = [p for p in resultados if authorship_por_tipo.get(p.tipo_esperado) != "juizo"]

    precision_global, recall_global = _micro(autorais)

    por_qualidade: dict[str, tuple[float, float]] = {}
    qualidades_presentes = {qualidades[p.piece_id] for p in autorais if p.piece_id in qualidades}
    for qualidade in sorted(qualidades_presentes):
        pecas_da_qualidade = [p for p in autorais if qualidades.get(p.piece_id) == qualidade]
        por_qualidade[qualidade] = _micro(pecas_da_qualidade)

    por_tipo: dict[str, tuple[float, float]] = {}
    tipos_presentes = {p.tipo_esperado for p in autorais}
    for tipo in sorted(tipos_presentes):
        pecas_do_tipo = [p for p in autorais if p.tipo_esperado == tipo]
        por_tipo[tipo] = _micro(pecas_do_tipo)

    return RunReport(
        por_peca=resultados,
        classificacao_acertos=classificacao_acertos,
        classificacao_total=classificacao_total,
        precision_global=precision_global,
        recall_global=recall_global,
        por_qualidade=por_qualidade,
        por_tipo=por_tipo,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )
