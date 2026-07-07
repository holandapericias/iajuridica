"""
Classificação do tipo de uma peça processual (Tarefa 7).

A identificação de qual tipo de peça é um documento (petição inicial,
contestação, etc.) está sempre no início do texto: o cabeçalho, o
endereçamento e os verbos de abertura ("vem requerer", "vem contestar",
"interpor recurso", "julgo") bastam para classificar. Por isso só os
primeiros `inicio_chars` caracteres vão para o LLM, mantendo a chamada
barata.

Nada aqui é hard-coded por área: a lista de tipos de peça possíveis vem
inteira de `area.piece_types`.
"""

from __future__ import annotations

from ..area_config import AreaConfig
from ..llm import LLMJsonError, LLMProvider, parse_json_block, render_prompt
from .errors import IngestionError

_NOME_PROMPT = "classify_piece"
_MAX_TOKENS_RESPOSTA = 100


def classify_piece(
    text: str,
    area: AreaConfig,
    llm: LLMProvider,
    *,
    inicio_chars: int = 4000,
) -> str:
    """
    Classifica o tipo de peça de `text` usando o LLM configurado pela área.

    Renderiza o prompt `classify_piece` da área com a lista de tipos de peça
    possíveis (uma linha "id: label" por tipo, em `area.piece_types`, em
    ordem determinística por id) e os primeiros `inicio_chars` caracteres do
    texto. Chama `llm.complete` com o modelo de extração da área,
    temperatura 0 e um limite pequeno de tokens de resposta (a resposta é só
    um id).

    Levanta `IngestionError` se:
    - a área não tiver o prompt `classify_piece` configurado;
    - a resposta do LLM não puder ser interpretada como um bloco JSON válido;
    - o JSON não tiver a chave "piece_type_id" com valor string; ou
    - o id devolvido não estiver entre os tipos de peça conhecidos da área.

    Nunca escolhe um id por conta própria como fallback: um id desconhecido
    ou uma resposta malformada sempre vira erro, nunca uma adivinhação
    silenciosa.
    """
    template = area.prompts.get(_NOME_PROMPT)
    if template is None:
        raise IngestionError(
            f"a área '{area.slug}' não tem o prompt obrigatório '{_NOME_PROMPT}' configurado "
            f"(prompts disponíveis: {sorted(area.prompts)})"
        )

    tipos_de_peca = "\n".join(
        f"{piece_type.id}: {piece_type.label}"
        for piece_type in sorted(area.piece_types.values(), key=lambda pt: pt.id)
    )
    prompt = render_prompt(
        template,
        tipos_de_peca=tipos_de_peca,
        inicio_do_texto=text[:inicio_chars],
    )

    resposta = llm.complete(
        prompt=prompt,
        model_alias=area.generation.extraction_model,
        temperature=0,
        max_tokens=_MAX_TOKENS_RESPOSTA,
    )

    try:
        dados = parse_json_block(resposta.text)
    except LLMJsonError as exc:
        raise IngestionError(
            f"não foi possível interpretar a resposta do LLM ao classificar a peça: {exc}"
        ) from exc

    if not isinstance(dados, dict) or "piece_type_id" not in dados:
        raise IngestionError(
            "resposta do LLM ao classificar a peça não contém a chave 'piece_type_id': "
            f"{dados!r}"
        )

    piece_type_id = dados["piece_type_id"]
    if not isinstance(piece_type_id, str):
        raise IngestionError(
            "resposta do LLM ao classificar a peça tem 'piece_type_id' que não é uma string: "
            f"{piece_type_id!r}"
        )

    if piece_type_id not in area.piece_types:
        raise IngestionError(
            f"o LLM devolveu o id de tipo de peça '{piece_type_id}', que não está entre os "
            f"tipos de peça conhecidos da área '{area.slug}': {sorted(area.piece_types)}"
        )

    return piece_type_id
