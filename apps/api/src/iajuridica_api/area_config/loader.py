from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from .schema import AreaConfig, JurisprudenceSource, PieceType


class AreaConfigError(Exception):
    """Erro ao carregar ou validar a configuração de uma área."""


def _read_yaml(path: Path) -> dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8") as fp:
            data = yaml.safe_load(fp)
    except yaml.YAMLError as exc:
        raise AreaConfigError(f"YAML inválido em {path}: {exc}") from exc
    if data is None:
        raise AreaConfigError(f"YAML vazio em {path}")
    if not isinstance(data, dict):
        raise AreaConfigError(
            f"YAML em {path} precisa ser um mapeamento, veio {type(data).__name__}"
        )
    return data


def _load_prompts(prompts_dir: Path) -> dict[str, str]:
    """
    Lê todo `*.md` em `prompts_dir` (se o diretório existir). Chave = stem do
    arquivo, valor = conteúdo. Prompt vazio é erro de configuração (indica
    arquivo esquecido pela metade), não valor válido.
    """
    prompts: dict[str, str] = {}
    if not prompts_dir.is_dir():
        return prompts
    for md_file in sorted(prompts_dir.glob("*.md")):
        content = md_file.read_text(encoding="utf-8")
        if not content.strip():
            raise AreaConfigError(f"prompt vazio em {md_file}")
        prompts[md_file.stem] = content
    return prompts


def _load_jurisprudence_sources(path: Path) -> list[JurisprudenceSource]:
    """
    Lê `jurisprudence_sources.yaml` (se existir). Formato esperado:

        sources:
          - { id: ..., label: ..., patterns: [...] }

    Regex inválida em `patterns` falha aqui (via validação do Pydantic), não
    em runtime do pipeline.
    """
    if not path.is_file():
        return []
    data = _read_yaml(path)
    if "sources" not in data:
        raise AreaConfigError(f"{path} precisa ter a chave 'sources'")
    sources_data = data["sources"]
    if not isinstance(sources_data, list):
        raise AreaConfigError(
            f"'sources' em {path} precisa ser uma lista, veio {type(sources_data).__name__}"
        )
    try:
        sources = [JurisprudenceSource.model_validate(item) for item in sources_data]
    except ValidationError as exc:
        raise AreaConfigError(f"fonte de jurisprudência inválida em {path}:\n{exc}") from exc

    seen_ids: set[str] = set()
    for source in sources:
        if source.id in seen_ids:
            raise AreaConfigError(
                f"fonte de jurisprudência duplicada: '{source.id}' aparece mais de uma vez"
                f" em {path}"
            )
        seen_ids.add(source.id)
    return sources


def _project_root() -> Path:
    # Este arquivo vive em <raiz>/apps/api/src/iajuridica_api/area_config/loader.py.
    # parents[0]=area_config, [1]=iajuridica_api, [2]=src, [3]=api, [4]=apps,
    # [5]=<raiz do repo> (onde fica config/areas).
    return Path(__file__).resolve().parents[5]


def _default_areas_root() -> Path:
    return _project_root() / "config" / "areas"


def load_area(area_root: Path) -> AreaConfig:
    """
    Carrega uma área a partir de um diretório com a estrutura:

        <area_root>/area.yaml
        <area_root>/piece_types/*.yaml   (opcional, mas esperado)

    Valida tudo via Pydantic. Falhas têm mensagem indicando o arquivo culpado.
    """
    if not area_root.is_dir():
        raise AreaConfigError(f"diretório de área não encontrado: {area_root}")

    area_yaml = area_root / "area.yaml"
    if not area_yaml.is_file():
        raise AreaConfigError(f"area.yaml não encontrado em {area_root}")

    area_data = _read_yaml(area_yaml)
    if "piece_types" in area_data:
        raise AreaConfigError(
            f"{area_yaml} não deve conter 'piece_types' — cada tipo de peça vive em um arquivo "
            "próprio em piece_types/."
        )
    if "prompts" in area_data:
        raise AreaConfigError(
            f"{area_yaml} não deve conter 'prompts': cada prompt vive em um arquivo "
            "próprio em prompts/*.md."
        )
    if "jurisprudence_sources" in area_data:
        raise AreaConfigError(
            f"{area_yaml} não deve conter 'jurisprudence_sources': as fontes vivem "
            "em jurisprudence_sources.yaml."
        )

    piece_types_dir = area_root / "piece_types"
    piece_types: dict[str, PieceType] = {}
    if piece_types_dir.is_dir():
        for yaml_file in sorted(piece_types_dir.glob("*.yaml")):
            pt_data = _read_yaml(yaml_file)
            try:
                pt = PieceType.model_validate(pt_data)
            except ValidationError as exc:
                raise AreaConfigError(f"piece_type inválido em {yaml_file}:\n{exc}") from exc
            if pt.id in piece_types:
                raise AreaConfigError(
                    f"piece_type duplicado: '{pt.id}' aparece em {yaml_file} e em outro arquivo"
                )
            piece_types[pt.id] = pt

    area_data["piece_types"] = piece_types
    area_data["prompts"] = _load_prompts(area_root / "prompts")
    area_data["jurisprudence_sources"] = _load_jurisprudence_sources(
        area_root / "jurisprudence_sources.yaml"
    )

    try:
        return AreaConfig.model_validate(area_data)
    except ValidationError as exc:
        raise AreaConfigError(f"area.yaml inválido em {area_yaml}:\n{exc}") from exc


@lru_cache(maxsize=32)
def load_area_by_slug(slug: str, *, areas_root: Path | None = None) -> AreaConfig:
    """
    Carrega uma área pelo slug. Faz cache em memória — a config não muda em runtime
    no MVP; hot-reload só em testes, que podem passar `areas_root` explícito e não
    dependem do cache (cada path diferente tem entrada própria).
    """
    root = areas_root if areas_root is not None else _default_areas_root()
    area_dir = root / slug
    return load_area(area_dir)


def clear_cache() -> None:
    """Uso em testes; não deve ser chamado em produção."""
    load_area_by_slug.cache_clear()
