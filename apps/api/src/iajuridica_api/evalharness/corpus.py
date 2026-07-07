"""
Carregador do corpus sintético de avaliação (25 peças trabalhistas + gabaritos).

Este é o único módulo do pipeline autorizado a ler
`tests/fixtures/ingestion/synthetic/`. Ele separa o frontmatter YAML (metadados
de teste, ground truth indireto) do corpo em markdown: o pipeline de ingestão
nunca deve enxergar o frontmatter nem o `gabaritos.json`: só `FixturePiece.body`
chega até ele. Ver `.superpowers/sdd/global-constraints.md`.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError


class CorpusError(Exception):
    """Erro ao carregar o corpus sintético de peças ou os gabaritos correspondentes."""


class FixturePiece(BaseModel):
    """
    Uma peça sintética do corpus de avaliação, já sem o frontmatter.

    `body` é a única parte que o pipeline de ingestão pode consumir. O
    frontmatter (id, tipo, qualidade, orfa) existe só para o harness comparar
    contra o gabarito.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    tipo: str
    qualidade: str
    orfa: bool
    body: str


class _GabaritoBase(BaseModel):
    """
    Base permissiva para os modelos de gabarito.

    `extra="ignore"`: o gabarito é editado manualmente e traz campos ad hoc
    conforme o tipo de peça (ex.: `natureza` em teses de contestação/recurso,
    `_observacao_qualidade` em algumas entradas). Nenhum desses campos é
    consumido pela Fase 2a, e o gabarito nunca chega ao pipeline (só o
    harness o lê). Por isso não há razão para `extra="forbid"` travar o loader
    a cada campo novo que alguém anotar manualmente no JSON. `FixturePiece`,
    que representa o que o pipeline efetivamente recebe, continua estrita.
    """

    model_config = ConfigDict(extra="ignore", frozen=True)


class GabaritoTese(_GabaritoBase):
    """Uma tese esperada (ground truth) para uma peça de inicial/contestação/recurso."""

    nome: str
    categoria: str
    natureza: str | None = None
    fundamento_legal: list[str] = []
    jurisprudencia_citada: list[str] = []
    tem_calculo_monetario: bool | None = None


class GabaritoPeca(_GabaritoBase):
    """
    Ground truth de uma peça inteira.

    Para iniciais, contestações e recursos, `teses` vem de `teses_esperadas`.
    Para sentenças (005 e 025), o gabarito usa `decisoes_esperadas`, cujo
    schema é irregular (campos ad hoc como `valor_deferido`,
    `percentual_autora`, `razao_indeferimento`) e que a Fase 2a não consome.
    Por isso ficam em `decisoes_brutas`, sem validação estrita, e `teses`
    fica vazio.
    """

    id: str
    tipo: str
    teses: list[GabaritoTese] = []
    decisoes_brutas: list[dict[str, Any]] | None = None


# Frontmatter: linha 1 é "---", e o parser para no primeiro "---" subsequente
# que aparecer sozinho numa linha (non-greedy). Peças reais usam "---" de novo
# como separador visual dentro do corpo (ex.: peça 001), e o parser não pode
# se confundir com isso.
_FRONTMATTER_RE = re.compile(r"\A---\r?\n(.*?\r?\n)---\r?\n", re.DOTALL)

# Só arquivos "NNN-*.md" são peças do corpus. README.md, gabaritos.json e
# qualquer outro arquivo são ignorados por load_corpus.
_PIECE_FILENAME_RE = re.compile(r"^\d{3}-.+\.md$")


def _default_corpus_root() -> Path:
    # apps/api/src/iajuridica_api/evalharness/corpus.py -> subir 5 níveis até
    # a raiz do repositório (mesmo padrão de apps/api/tests/conftest.py, que
    # sobe 3 níveis a partir de apps/api/tests/).
    return Path(__file__).resolve().parents[5] / "tests" / "fixtures" / "ingestion" / "synthetic"


def _parse_frontmatter(text: str, filename: str) -> tuple[dict[str, Any], str]:
    match = _FRONTMATTER_RE.match(text)
    if match is None:
        raise CorpusError(f"frontmatter ausente ou malformado em {filename}")
    try:
        frontmatter = yaml.safe_load(match.group(1))
    except yaml.YAMLError as exc:
        raise CorpusError(f"frontmatter YAML inválido em {filename}: {exc}") from exc
    if not isinstance(frontmatter, dict):
        raise CorpusError(
            f"frontmatter de {filename} precisa ser um mapeamento, veio "
            f"{type(frontmatter).__name__}"
        )
    body = text[match.end() :].lstrip()
    return frontmatter, body


def load_corpus(root: Path | None = None) -> list[FixturePiece]:
    """
    Carrega as peças sintéticas de `root`.

    Sem `root`, resolve o diretório padrão `tests/fixtures/ingestion/synthetic/`
    na raiz do repositório. Ignora `README.md`, `gabaritos.json` e qualquer
    arquivo que não siga o padrão de nome `NNN-*.md`.
    """
    corpus_root = root if root is not None else _default_corpus_root()
    if not corpus_root.is_dir():
        raise CorpusError(f"diretório de corpus não encontrado: {corpus_root}")

    pieces: list[FixturePiece] = []
    for md_file in sorted(corpus_root.glob("*.md")):
        if not _PIECE_FILENAME_RE.match(md_file.name):
            continue
        text = md_file.read_text(encoding="utf-8")
        frontmatter, body = _parse_frontmatter(text, md_file.name)
        try:
            piece_id = frontmatter["id"]
            tipo = frontmatter["tipo"]
            qualidade = frontmatter["qualidade_redacional"]
        except KeyError as exc:
            raise CorpusError(
                f"campo obrigatório {exc} ausente no frontmatter de {md_file.name}"
            ) from exc
        orfa = bool(frontmatter.get("peca_orfa", False))
        try:
            piece = FixturePiece(
                id=str(piece_id), tipo=str(tipo), qualidade=str(qualidade), orfa=orfa, body=body
            )
        except ValidationError as exc:
            raise CorpusError(f"peça inválida em {md_file.name}:\n{exc}") from exc
        pieces.append(piece)
    return pieces


def load_gabaritos(path: Path | None = None) -> dict[str, GabaritoPeca]:
    """
    Carrega `gabaritos.json`.

    Sem `path`, resolve `<corpus_root_padrão>/gabaritos.json`. Ignora a chave
    `_meta`. Peças com `decisoes_esperadas` (sentenças) ficam com `teses`
    vazio; ver docstring de `GabaritoPeca`.
    """
    gabaritos_path = path if path is not None else _default_corpus_root() / "gabaritos.json"
    if not gabaritos_path.is_file():
        raise CorpusError(f"arquivo de gabaritos não encontrado: {gabaritos_path}")

    try:
        raw = json.loads(gabaritos_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CorpusError(f"gabaritos.json inválido em {gabaritos_path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise CorpusError(f"gabaritos.json em {gabaritos_path} precisa ser um mapeamento")

    gabaritos: dict[str, GabaritoPeca] = {}
    for peca_id, entry in raw.items():
        if peca_id == "_meta":
            continue
        if not isinstance(entry, dict):
            raise CorpusError(f"entrada '{peca_id}' em {gabaritos_path} precisa ser um mapeamento")
        try:
            tipo = entry["tipo"]
        except KeyError as exc:
            raise CorpusError(
                f"campo obrigatório {exc} ausente no gabarito '{peca_id}' em {gabaritos_path}"
            ) from exc

        teses_data = entry.get("teses_esperadas")
        decisoes_data = entry.get("decisoes_esperadas")

        teses: list[GabaritoTese] = []
        if teses_data is not None:
            try:
                teses = [GabaritoTese.model_validate(item) for item in teses_data]
            except ValidationError as exc:
                raise CorpusError(f"tese inválida no gabarito '{peca_id}':\n{exc}") from exc

        decisoes_brutas: list[dict[str, Any]] | None = None
        if decisoes_data is not None:
            decisoes_brutas = list(decisoes_data)

        try:
            gabarito = GabaritoPeca(
                id=str(peca_id), tipo=str(tipo), teses=teses, decisoes_brutas=decisoes_brutas
            )
        except ValidationError as exc:
            raise CorpusError(f"gabarito inválido para '{peca_id}':\n{exc}") from exc
        gabaritos[str(peca_id)] = gabarito

    return gabaritos


def check_corpus_consistency(
    pieces: list[FixturePiece], gabaritos: dict[str, GabaritoPeca]
) -> list[str]:
    """
    Compara os ids das peças carregadas com os ids dos gabaritos.

    Retorna uma lista de mensagens legíveis descrevendo cada divergência
    (peça sem gabarito, gabarito sem peça correspondente, tipo divergente
    entre peça e gabarito). Lista vazia significa corpus consistente: é o
    invariante que o resto do harness assume ao cruzar peça com gabarito
    pelo id.
    """
    divergencias: list[str] = []
    pieces_by_id = {piece.id: piece for piece in pieces}
    piece_ids = set(pieces_by_id)
    gabarito_ids = set(gabaritos)

    for piece_id in sorted(piece_ids - gabarito_ids):
        divergencias.append(f"peça '{piece_id}' não tem gabarito correspondente")

    for gabarito_id in sorted(gabarito_ids - piece_ids):
        divergencias.append(f"gabarito '{gabarito_id}' não corresponde a nenhuma peça carregada")

    for peca_id in sorted(piece_ids & gabarito_ids):
        piece = pieces_by_id[peca_id]
        gabarito = gabaritos[peca_id]
        if piece.tipo != gabarito.tipo:
            divergencias.append(
                f"peça '{peca_id}' tem tipo '{piece.tipo}' mas gabarito tem tipo "
                f"'{gabarito.tipo}'"
            )

    return divergencias
