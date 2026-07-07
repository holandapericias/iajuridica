"""
Runner de medição do pipeline de ingestão contra o corpus sintético de
avaliação (Tarefa 12 antecipada).

Pra cada peça do corpus: classifica, segmenta com o tipo PREDITO (não o
esperado -- este runner mede o pipeline honesto, do jeito que ele vê a
peça), extrai teses, e pareia o resultado contra o gabarito via
`match_theses`. Uma peça que falha no meio do caminho (`IngestionError` do
pipeline de ingestão ou `MatcherError` do matcher) não derruba o lote
inteiro: o erro fica registrado em `PieceMetrics.erro` e o runner segue pras
próximas peças (Decisão C, robustez). Qualquer outra exceção propaga.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from ..area_config import AreaConfig, Authorship, load_area_by_slug
from ..ingestion import IngestionError, TeseCandidata, classify_piece, extract_theses, segment_piece
from ..llm import AnthropicProvider, CachingProvider, LLMProvider
from .corpus import (
    CorpusError,
    FixturePiece,
    GabaritoPeca,
    check_corpus_consistency,
    load_corpus,
    load_gabaritos,
)
from .matcher import ExtractedThesis, MatcherError, match_theses
from .metrics import PieceMetrics, RunReport, compute_report

_CACHE_DIRNAME = "llm_cache"

# Vocabulário do gabarito -> id de tipo de peça da config da área.
#
# O corpus sintético (frontmatter e gabaritos.json) usa nomes curtos
# históricos (ex.: "inicial"), enquanto a config da área usa ids completos
# (ex.: "peticao_inicial"). O mapeamento vive aqui no runner, e não nos
# fixtures nem na config: o evalharness é ferramenta específica deste
# corpus, e editar 13 arquivos de ground truth pra alinhar vocabulário
# seria pior (decisão do controller na revisão de 2026-07-07).
#
# Os VALORES são ids de tipo de peça da config real de trabalhista: esses
# literais são sancionados aqui porque este dict é o ponto de junção
# corpus <-> config (ids estruturais, não teses nem fundamentos jurídicos;
# ver AVISO PERMANENTE em .superpowers/sdd/interfaces.md).
#
# Tipo de gabarito ausente deste mapa vira erro contido da peça (campo
# `erro` em PieceMetrics), nunca crash da run inteira. Tudo que depende do
# tipo esperado (acerto de classificação e exclusão ADR-004 por autoria)
# passa por este mapa.
TIPO_GABARITO_PARA_PIECE_TYPE: dict[str, str] = {
    "inicial": "peticao_inicial",
    "contestacao": "contestacao",
    "recurso_ordinario": "recurso_ordinario",
    "sentenca": "sentenca",
}


def _api_root() -> Path:
    # runner.py vive em apps/api/src/iajuridica_api/evalharness/runner.py;
    # parents[0]=evalharness, [1]=iajuridica_api, [2]=src, [3]=api.
    return Path(__file__).resolve().parents[3]


def _default_eval_out_dir() -> Path:
    return _api_root() / ".eval_out"


def _build_provider(*, no_cache: bool) -> LLMProvider:
    provider: LLMProvider = AnthropicProvider()
    if no_cache:
        return provider
    cache_dir = _default_eval_out_dir() / _CACHE_DIRNAME
    return CachingProvider(provider, cache_dir)


def _extraidas_leves(candidatas: list[TeseCandidata]) -> list[ExtractedThesis]:
    return [ExtractedThesis(titulo=t.titulo, fundamentos=t.fundamentos) for t in candidatas]


def _metrics_de_erro(
    *,
    piece_id: str,
    tipo_esperado: str,
    tipo_predito: str | None,
    classificacao_correta: bool,
    n_extraidas: int,
    n_gabarito: int,
    erro: str,
) -> PieceMetrics:
    """
    Métricas de uma peça que falhou no meio do pipeline.

    Contabilidade honesta de falha: `tp = fp = 0` (a contribuição de
    precisão fica neutra: a peça não afirma nada que possa estar errado),
    mas `fn = n_gabarito` -- toda tese do gabarito que o pipeline nunca
    chegou a processar conta como não recuperada. Sem isso, um lote com
    muitas peças quebradas e poucas perfeitas reportaria recall global
    inflado (as quebradas somariam zero ao denominador do recall),
    mascarando exatamente o tipo de perda que a avaliação existe pra medir.
    """
    return PieceMetrics(
        piece_id=piece_id,
        tipo_esperado=tipo_esperado,
        tipo_predito=tipo_predito,
        classificacao_correta=classificacao_correta,
        n_extraidas=n_extraidas,
        n_gabarito=n_gabarito,
        tp=0,
        fp=0,
        fn=n_gabarito,
        precision=0.0,
        recall=0.0,
        erro=erro,
    )


def _process_piece(
    piece: FixturePiece,
    gabarito: GabaritoPeca,
    area: AreaConfig,
    llm: LLMProvider,
) -> PieceMetrics:
    n_gabarito = len(gabarito.teses)

    # Todo uso do tipo esperado (acerto de classificação, exclusão ADR-004
    # via autoria, agrupamento por tipo) passa pelo mapa de vocabulário.
    tipo_esperado = TIPO_GABARITO_PARA_PIECE_TYPE.get(gabarito.tipo)
    if tipo_esperado is None:
        return _metrics_de_erro(
            piece_id=piece.id,
            tipo_esperado=gabarito.tipo,
            tipo_predito=None,
            classificacao_correta=False,
            n_extraidas=0,
            n_gabarito=n_gabarito,
            erro=(
                f"tipo de gabarito '{gabarito.tipo}' sem entrada em "
                "TIPO_GABARITO_PARA_PIECE_TYPE (mapeamento de vocabulário do runner)"
            ),
        )

    try:
        tipo_predito = classify_piece(piece.body, area, llm)
    except IngestionError as exc:
        return _metrics_de_erro(
            piece_id=piece.id,
            tipo_esperado=tipo_esperado,
            tipo_predito=None,
            classificacao_correta=False,
            n_extraidas=0,
            n_gabarito=n_gabarito,
            erro=str(exc),
        )

    classificacao_correta = tipo_predito == tipo_esperado

    try:
        piece_type = area.piece_types[tipo_predito]
        segmentos = segment_piece(piece.body, piece_type, area, llm)
        extraidas = extract_theses(piece.body, segmentos, piece_type, area, llm)
        if piece_type.authorship == Authorship.JUIZO and extraidas:
            # Decisão B do ADR-004: peça de autoria do juízo nunca gera
            # tese. Isto é uma checagem de invariante do pipeline (bug real
            # se disparar), não um "erro de peça" recuperável -- por isso
            # levanta RuntimeError (não contido pelo except abaixo) em vez
            # de assert (que sumiria sob python -O).
            raise RuntimeError(
                f"peça '{piece.id}' classificada como '{tipo_predito}' (autoria juizo) mas "
                f"extract_theses devolveu teses: {extraidas!r}"
            )
    except IngestionError as exc:
        return _metrics_de_erro(
            piece_id=piece.id,
            tipo_esperado=tipo_esperado,
            tipo_predito=tipo_predito,
            classificacao_correta=classificacao_correta,
            n_extraidas=0,
            n_gabarito=n_gabarito,
            erro=str(exc),
        )

    try:
        resultado_match = match_theses(
            _extraidas_leves(extraidas),
            gabarito.teses,
            llm,
            model_alias=area.generation.extraction_model,
        )
    except MatcherError as exc:
        return _metrics_de_erro(
            piece_id=piece.id,
            tipo_esperado=tipo_esperado,
            tipo_predito=tipo_predito,
            classificacao_correta=classificacao_correta,
            n_extraidas=len(extraidas),
            n_gabarito=n_gabarito,
            erro=str(exc),
        )

    tp = len(resultado_match.pares)
    fp = len(resultado_match.extraidas_sem_par)
    fn = len(resultado_match.gabarito_sem_par)
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    pares_judge = sum(1 for origem in resultado_match.origem.values() if origem == "judge")
    pares_deterministicos = sum(
        1 for origem in resultado_match.origem.values() if origem == "deterministico"
    )

    return PieceMetrics(
        piece_id=piece.id,
        tipo_esperado=tipo_esperado,
        tipo_predito=tipo_predito,
        classificacao_correta=classificacao_correta,
        n_extraidas=len(extraidas),
        n_gabarito=n_gabarito,
        tp=tp,
        fp=fp,
        fn=fn,
        precision=precision,
        recall=recall,
        pares_judge=pares_judge,
        pares_deterministicos=pares_deterministicos,
    )


def run_eval(
    *,
    only: set[str] | None = None,
    no_cache: bool = False,
    corpus_root: Path | None = None,
    area_slug: str = "trabalhista",
    llm: LLMProvider | None = None,
    out_dir: Path | None = None,
) -> RunReport:
    """
    Roda o pipeline de ingestão (classificação, segmentação, extração de
    teses) pra cada peça do corpus sintético e mede o resultado contra o
    gabarito.

    `llm=None` (caminho de produção): usa `AnthropicProvider`, envolvido em
    `CachingProvider` com cache em disco em `apps/api/.eval_out/llm_cache`,
    a menos que `no_cache=True`, que pula o cache inteiramente. Testes
    injetam um provider fake via `llm`.

    `only`, se fornecido, restringe a execução aos ids de peça informados.

    Antes de processar qualquer peça, valida a consistência entre corpus e
    gabaritos (`check_corpus_consistency`) e levanta `CorpusError` listando
    as divergências: corpus inconsistente é erro de fixture, não de pipeline,
    e falhar cedo evita um `KeyError` opaco no meio da run.

    Contenção de erro por peça (Decisão C): `IngestionError` e `MatcherError`
    ficam contidos na peça (campo `erro`, com `fn = n_gabarito`, ver
    `_metrics_de_erro`). `LLMConfigError` deliberadamente NÃO é contido:
    uma variável de ambiente errada falha todas as peças de forma idêntica,
    e queimar o lote inteiro pra reportar N erros iguais não ajuda ninguém --
    crash imediato é o comportamento correto (desvio ratificado pelo
    controller na revisão de 2026-07-07).

    Imprime uma tabela compacta por peça e o bloco de métricas globais no
    stdout, e grava o `RunReport` completo em JSON em
    `<out_dir>/run-<timestamp UTC>.json` (`out_dir` default:
    `apps/api/.eval_out/`).
    """
    provider = llm if llm is not None else _build_provider(no_cache=no_cache)

    area = load_area_by_slug(area_slug)
    pieces = load_corpus(corpus_root)
    gabaritos_path = corpus_root / "gabaritos.json" if corpus_root is not None else None
    gabaritos = load_gabaritos(gabaritos_path)

    divergencias = check_corpus_consistency(pieces, gabaritos)
    if divergencias:
        raise CorpusError(
            "corpus inconsistente com os gabaritos: " + "; ".join(divergencias)
        )

    pecas_ordenadas = sorted(pieces, key=lambda p: p.id)
    if only is not None:
        pecas_ordenadas = [p for p in pecas_ordenadas if p.id in only]

    resultados: list[PieceMetrics] = []
    qualidades: dict[str, str] = {}
    authorship_por_tipo: dict[str, str] = {
        pt.id: pt.authorship.value for pt in area.piece_types.values()
    }

    for piece in pecas_ordenadas:
        qualidades[piece.id] = piece.qualidade
        gabarito = gabaritos[piece.id]
        resultados.append(_process_piece(piece, gabarito, area, provider))

    usage_total: dict[str, int] = getattr(provider, "usage_total", {})
    input_tokens = usage_total.get("input_tokens", 0)
    output_tokens = usage_total.get("output_tokens", 0)

    report = compute_report(
        resultados, qualidades, authorship_por_tipo, input_tokens, output_tokens
    )

    _print_report(report)
    _write_report(report, out_dir if out_dir is not None else _default_eval_out_dir())

    return report


# ---------------------------------------------------------------------------
# Saída (stdout + arquivo)
# ---------------------------------------------------------------------------


def _formata_origem(pares_deterministicos: int, pares_judge: int) -> str:
    return f"det={pares_deterministicos}/judge={pares_judge}"


def _print_report(report: RunReport) -> None:
    cabecalho = (
        f"{'id':<6}{'esperado->predito':<32}{'gab':>4}{'tp':>4}{'fp':>4}{'fn':>4}"
        f"{'P':>7}{'R':>7}  origem"
    )
    print(cabecalho)
    print("-" * len(cabecalho))
    for peca in report.por_peca:
        tipo = f"{peca.tipo_esperado}->{peca.tipo_predito if peca.tipo_predito else '(erro)'}"
        linha = (
            f"{peca.piece_id:<6}{tipo:<32}{peca.n_gabarito:>4}{peca.tp:>4}{peca.fp:>4}"
            f"{peca.fn:>4}{peca.precision:>7.2f}{peca.recall:>7.2f}  "
            f"{_formata_origem(peca.pares_deterministicos, peca.pares_judge)}"
        )
        if peca.erro is not None:
            linha += f"  ERRO: {peca.erro}"
        print(linha)

    print()
    print(
        f"Classificação: {report.classificacao_acertos}/{report.classificacao_total} corretas"
    )
    print(f"Precisão global (autoral): {report.precision_global:.3f}")
    print(f"Cobertura global (autoral): {report.recall_global:.3f}")

    print("Por qualidade redacional:")
    for qualidade in sorted(report.por_qualidade):
        precision, recall = report.por_qualidade[qualidade]
        print(f"  {qualidade}: P={precision:.3f} R={recall:.3f}")

    print("Por tipo de peça:")
    for tipo in sorted(report.por_tipo):
        precision, recall = report.por_tipo[tipo]
        print(f"  {tipo}: P={precision:.3f} R={recall:.3f}")

    print(
        f"Tokens: entrada={report.input_tokens} saída={report.output_tokens}"
    )


def _write_report(report: RunReport, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")  # noqa: UP017
    out_path = out_dir / f"run-{timestamp}.json"
    out_path.write_text(
        json.dumps(report.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return out_path
