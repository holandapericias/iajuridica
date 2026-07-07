import re
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

Slug = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$", min_length=1, max_length=64)]


class ThesisComponent(StrEnum):
    FRAGMENTO_ARGUMENTATIVO = "fragmento_argumentativo"
    PEDIDO = "pedido"


class Authorship(StrEnum):
    ADVOGADO = "advogado"
    JUIZO = "juizo"


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Party(_Base):
    id: Slug
    label_singular: str
    label_plural: str


class Courts(_Base):
    hierarchy: list[str] = Field(min_length=1)


class GenerationConfig(_Base):
    default_compose_model: str
    default_retrieval_model: str
    extraction_model: str


class RetrievalConfig(_Base):
    style_examples_per_thesis: int = Field(default=3, ge=0, le=20)
    top_k_theses: int = Field(default=20, ge=1, le=200)


class FixedPart(_Base):
    id: Slug
    label: str
    receives_theses: bool = False
    thesis_component: ThesisComponent | None = None
    prompt_key: str | None = None


class PieceType(_Base):
    id: Slug
    label: str
    accepted_inputs: list[str] = Field(default_factory=list)
    fixed_parts: list[FixedPart] = Field(min_length=1)
    authorship: Authorship = Authorship.ADVOGADO


class JurisprudenceSource(_Base):
    id: Slug
    label: str
    patterns: list[str] = Field(min_length=1)

    @field_validator("patterns")
    @classmethod
    def _patterns_sao_regex_validas(cls, patterns: list[str]) -> list[str]:
        for pattern in patterns:
            try:
                re.compile(pattern)
            except re.error as exc:
                raise ValueError(f"padrão de regex inválido '{pattern}': {exc}") from exc
        return patterns


class AreaConfig(_Base):
    """
    Contrato declarativo de uma área do direito. Carregado do disco no boot
    e consumido pelo motor genérico.

    Invariante arquitetural: qualquer regra específica de uma área (nomes de
    partes, modelos de IA, rótulos de UI, estrutura de peças) precisa caber
    neste schema — se não couber, provavelmente não é configuração.
    """

    id: Slug
    name: str
    slug: Slug
    locale: str
    parties: list[Party] = Field(min_length=1)
    courts: Courts
    generation: GenerationConfig
    retrieval: RetrievalConfig = Field(default_factory=RetrievalConfig)
    piece_types: dict[str, PieceType] = Field(default_factory=dict)
    jurisprudence_sources: list[JurisprudenceSource] = Field(default_factory=list)
    prompts: dict[str, str] = Field(default_factory=dict)
