"""
Segmentação de uma peça processual em partes fixas (Tarefa 8).

O LLM devolve apenas marcadores textuais (a primeira linha exata de cada
parte, copiada do texto). Este módulo nunca pede offsets ao LLM: a resolução
de marcador para offset de caractere é feita aqui, em código, por busca exata
com `str.find`. Isso evita o erro comum de LLM "contando" posições de
caractere, que é sistematicamente impreciso.
"""

from __future__ import annotations

from ..area_config import AreaConfig, PieceType
from ..llm import LLMJsonError, LLMProvider, parse_json_block, render_prompt
from .errors import IngestionError
from .models import Segmento

_NOME_PROMPT = "extract_piece_structure"
_MAX_TOKENS_RESPOSTA = 2000


def segment_piece(
    text: str,
    piece_type: PieceType,
    area: AreaConfig,
    llm: LLMProvider,
) -> list[Segmento]:
    """
    Segmenta `text` nas partes fixas de `piece_type`, usando o LLM configurado
    pela área.

    Renderiza o prompt `extract_piece_structure` da área com a lista de
    partes fixas esperadas (uma linha "id: label" por parte, em
    `piece_type.fixed_parts`, na ordem DECLARADA na config, não ordenada
    alfabeticamente: a ordem carrega significado editorial pro prompt) e o
    texto completo da peça. Chama `llm.complete` com o modelo de extração da
    área, temperatura 0 e um limite de tokens de resposta generoso o
    suficiente pra listar todas as partes.

    O LLM devolve, para cada parte que conseguiu localizar, um "marcador":
    a linha exata copiada do texto que marca o início daquela parte. Este
    código resolve cada marcador pra um offset de caractere com `str.find`,
    buscando SEMPRE a partir do início do texto. A ordem da resposta NÃO
    carrega significado de posição: peças reais têm partes fora da ordem
    declarada na config (achado da rodada de avaliação), então a posição no
    texto é a autoridade, não a ordem em que o LLM listou as partes. A ordem
    da resposta só serve de desempate quando duas partes usam a mesma linha
    de marcador: cada offset resolvido fica "reivindicado", e um marcador
    cuja primeira ocorrência já foi reivindicada continua a busca a partir
    do offset reivindicado + 1 até achar uma ocorrência livre.

    Depois de resolver todas as partes, o resultado é ordenado pelo offset
    real de início. O fim de cada segmento é o início do próximo segmento na
    ordem do texto; o último segmento vai até o fim do texto. Texto antes do
    primeiro marcador não pertence a nenhum segmento (tipicamente cabeçalho,
    é descartado).

    Partes fixas ausentes na resposta do LLM simplesmente não aparecem no
    resultado: peças reais nem sempre têm todas as partes, e isso não é erro.
    Uma resposta com lista de segmentos vazia é válida e devolve lista vazia.

    Levanta `IngestionError` se:
    - a área não tiver o prompt obrigatório `extract_piece_structure`
      configurado;
    - a resposta do LLM não puder ser interpretada como um bloco JSON válido;
    - o JSON não tiver a chave "segmentos" com valor lista, ou algum item da
      lista estiver malformado (sem "fixed_part_id" ou "marcador" string);
    - o `fixed_part_id` devolvido não estiver entre as partes fixas
      conhecidas de `piece_type`;
    - o mesmo `fixed_part_id` aparecer mais de uma vez na resposta;
    - o `marcador` devolvido não tiver nenhuma ocorrência livre no texto:
      ou o marcador não existe em lugar nenhum (o LLM o inventou), ou todas
      as suas ocorrências já foram reivindicadas por partes anteriores da
      resposta (ocorrências insuficientes). Falha alta e clara, nunca um
      segmento inventado em silêncio; ou
    - a resolução produzir um segmento com início maior ou igual ao fim
      (checagem defensiva contra marcadores degenerados).
    """
    template = area.prompts.get(_NOME_PROMPT)
    if template is None:
        raise IngestionError(
            f"a área '{area.slug}' não tem o prompt obrigatório '{_NOME_PROMPT}' configurado "
            f"(prompts disponíveis: {sorted(area.prompts)})"
        )

    partes_fixas = "\n".join(
        f"{parte.id}: {parte.label}" for parte in piece_type.fixed_parts
    )
    prompt = render_prompt(template, partes_fixas=partes_fixas, texto=text)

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
            f"não foi possível interpretar a resposta do LLM ao segmentar a peça: {exc}"
        ) from exc

    if not isinstance(dados, dict) or "segmentos" not in dados:
        raise IngestionError(
            "resposta do LLM ao segmentar a peça não contém a chave 'segmentos': "
            f"{dados!r}"
        )

    itens = dados["segmentos"]
    if not isinstance(itens, list):
        raise IngestionError(
            "resposta do LLM ao segmentar a peça tem 'segmentos' que não é uma lista: "
            f"{itens!r}"
        )

    ids_validos = {parte.id for parte in piece_type.fixed_parts}
    ids_vistos: set[str] = set()
    resolvidos: list[tuple[str, int]] = []
    offsets_reivindicados: set[int] = set()

    for item in itens:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("fixed_part_id"), str)
            or not isinstance(item.get("marcador"), str)
        ):
            raise IngestionError(
                "item da resposta do LLM ao segmentar a peça está malformado (esperado "
                f"{{'fixed_part_id': str, 'marcador': str}}): {item!r}"
            )
        fixed_part_id = item["fixed_part_id"]
        marcador = item["marcador"]

        if fixed_part_id not in ids_validos:
            raise IngestionError(
                f"o LLM devolveu o id de parte fixa '{fixed_part_id}', que não está entre as "
                f"partes fixas esperadas do tipo de peça '{piece_type.id}': {sorted(ids_validos)}"
            )
        if fixed_part_id in ids_vistos:
            raise IngestionError(
                f"o LLM devolveu a parte fixa '{fixed_part_id}' mais de uma vez na resposta de "
                "segmentação"
            )
        ids_vistos.add(fixed_part_id)

        # Busca do início do texto, pulando offsets já reivindicados por
        # partes anteriores da resposta. A ordem da resposta não posiciona
        # nada; só desempata ocorrências idênticas do mesmo marcador.
        posicao = 0
        while True:
            start = text.find(marcador, posicao)
            if start == -1:
                raise IngestionError(
                    f"o marcador '{marcador}' devolvido pelo LLM para a parte "
                    f"'{fixed_part_id}' não tem nenhuma ocorrência livre no texto da peça "
                    "(marcador inventado pelo LLM, ou com ocorrências insuficientes para "
                    "todas as partes que o usam)"
                )
            if start not in offsets_reivindicados:
                break
            posicao = start + 1

        offsets_reivindicados.add(start)
        resolvidos.append((fixed_part_id, start))

    resolvidos.sort(key=lambda par: par[1])

    segmentos: list[Segmento] = []
    for indice, (fixed_part_id, start) in enumerate(resolvidos):
        end = resolvidos[indice + 1][1] if indice + 1 < len(resolvidos) else len(text)
        if start >= end:
            raise IngestionError(
                f"segmento da parte '{fixed_part_id}' teria início >= fim ({start} >= {end}), "
                "resultado de marcadores degenerados na resposta do LLM"
            )
        segmentos.append(Segmento(fixed_part_id=fixed_part_id, start=start, end=end))

    return segmentos
