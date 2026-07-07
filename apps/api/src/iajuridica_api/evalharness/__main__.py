"""
CLI do evalharness (Tarefa 12 antecipada).

Uso: `python -m iajuridica_api.evalharness run [--only 001,002] [--no-cache]`

Estrutura de subcomandos preparada pra crescer nas próximas tarefas (10, 11)
sem quebrar o subcomando `run`. Código de saída sempre 0 quando o runner
termina (a métrica pode ser ruim, o julgamento é humano); só crasha
(código diferente de zero) em erro de fato, não coberto pela robustez por
peça do runner.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from .runner import run_eval


def _parse_only(valor: str | None) -> set[str] | None:
    if valor is None:
        return None
    return {item.strip() for item in valor.split(",") if item.strip()}


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m iajuridica_api.evalharness")
    subparsers = parser.add_subparsers(dest="comando", required=True)

    run_parser = subparsers.add_parser(
        "run", help="roda o pipeline de ingestão contra o corpus sintético e mede o resultado"
    )
    run_parser.add_argument(
        "--only",
        default=None,
        help="lista de ids de peça separados por vírgula (ex.: 001,002); sem isto, roda tudo",
    )
    run_parser.add_argument(
        "--no-cache",
        action="store_true",
        help="pula o cache em disco de respostas do LLM",
    )

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.comando == "run":
        run_eval(only=_parse_only(args.only), no_cache=args.no_cache)
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
