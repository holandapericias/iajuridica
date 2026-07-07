from .corpus import (
    CorpusError,
    FixturePiece,
    GabaritoPeca,
    GabaritoTese,
    check_corpus_consistency,
    load_corpus,
    load_gabaritos,
)
from .matcher import (
    ExtractedThesis,
    MatcherError,
    MatchResult,
    load_alias_map,
    match_theses,
)
from .metrics import PieceMetrics, RunReport, compute_report
from .runner import run_eval

__all__ = [
    "CorpusError",
    "ExtractedThesis",
    "FixturePiece",
    "GabaritoPeca",
    "GabaritoTese",
    "MatchResult",
    "MatcherError",
    "PieceMetrics",
    "RunReport",
    "check_corpus_consistency",
    "compute_report",
    "load_alias_map",
    "load_corpus",
    "load_gabaritos",
    "match_theses",
    "run_eval",
]
