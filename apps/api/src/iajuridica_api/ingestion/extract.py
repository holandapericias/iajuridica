"""
Extração de teses candidatas de uma peça processual (Tarefa 9).

Para cada parte fixa que recebe teses (marcada com `receives_theses=True` e
`thesis_component == ThesisComponent.FRAGMENTO_ARGUMENTATIVO`) e que tem um
segmento correspondente no resultado da segmentação, este módulo faz uma
chamada ao LLM (prompt `extract_theses`) pedindo as teses (argumentos
jurídicos distintos) presentes naquele trecho do texto. `fundamentos` são
extraídos na mesma chamada: como o LLM já está lendo o fragmento inteiro
pra identificar a tese, separar essa extração numa segunda chamada dobraria
o custo sem ganho de qualidade.

Partes-alvo que não têm segmento correspondente são simplesmente ignoradas
(nenhuma chamada é feita pra elas): a segmentação pode legitimamente não ter
localizado aquela parte na peça real, e isso não é erro deste módulo -- o
custo de recall é medido depois, na avaliação.

Depois de extrair as teses de todas as partes-alvo, se o tipo de peça tiver
uma parte de componente `ThesisComponent.PEDIDO` com segmento correspondente
e pelo menos uma tese tiver sido extraída, uma chamada extra (prompt
`pair_pedidos`) pareia cada tese ao trecho de pedido correspondente, quando
existir um. Teses sem pedido pareado mantêm `pedido=None`.

Peças de autoria do juízo (`piece_type.authorship == Authorship.JUIZO`, ex.:
sentenças) não têm teses de parte a extrair: `extract_theses` devolve lista
vazia imediatamente, sem nenhuma chamada ao LLM (Decisão B do ADR-004).

`citacoes` de jurisprudência ficam pra Tarefa 10; aqui `citacoes` é sempre
vazia em cada tese candidata devolvida.
"""

from __future__ import annotations

from ..area_config import AreaConfig, Authorship, FixedPart, PieceType, ThesisComponent
from ..llm import LLMJsonError, LLMProvider, parse_json_block, render_prompt
from .errors import IngestionError
from .models import Segmento, TeseCandidata

_NOME_PROMPT_TESES = "extract_theses"
_NOME_PROMPT_PAREAMENTO = "pair_pedidos"
_MAX_TOKENS_RESPOSTA = 8000


def extract_theses(
    text: str,
    segmentos: list[Segmento],
    piece_type: PieceType,
    area: AreaConfig,
    llm: LLMProvider,
) -> list[TeseCandidata]:
    """
    Extrai teses candidatas de `text`, usando os segmentos já resolvidos por
    `segment_piece` e o LLM configurado pela área.

    Devolve lista vazia imediatamente, sem nenhuma chamada ao LLM, se
    `piece_type.authorship == Authorship.JUIZO` (peças de juízo não têm
    teses de parte a extrair).

    Para cada parte fixa de `piece_type` com `receives_theses=True` e
    `thesis_component == ThesisComponent.FRAGMENTO_ARGUMENTATIVO`, que
    também tenha um segmento correspondente em `segmentos` (casamento por
    `fixed_part_id`), faz uma chamada ao LLM com o prompt `extract_theses`,
    passando o rótulo da parte e o trecho `text[segmento.start:segmento.end]`.
    Partes-alvo sem segmento correspondente são ignoradas em silêncio.

    Em seguida, se `piece_type` tiver uma parte com
    `thesis_component == ThesisComponent.PEDIDO` que também tenha um
    segmento correspondente, e pelo menos uma tese tiver sido extraída,
    faz uma chamada extra com o prompt `pair_pedidos` pra parear cada tese
    (pelo título) a um trecho verbatim do texto de pedidos, quando houver
    correspondência clara. Teses sem pedido pareado mantêm `pedido=None`.

    Cada chamada ao LLM usa o modelo de extração da área
    (`area.generation.extraction_model`), temperatura 0 e um limite de
    tokens de resposta generoso (fragmentos de tese podem ser longos).

    Levanta `IngestionError` se:
    - a área não tiver o prompt `extract_theses` configurado, quando ao
      menos uma chamada de extração seria necessária;
    - a área não tiver o prompt `pair_pedidos` configurado, quando o
      pareamento de pedidos seria necessário;
    - qualquer resposta do LLM não puder ser interpretada como um bloco
      JSON válido;
    - a resposta de extração não tiver a chave "teses" com valor lista, ou
      algum item da lista estiver malformado (sem "titulo" ou "fragmento"
      string, ou com "fundamentos" que não seja lista de strings);
    - a resposta de pareamento não tiver a chave "pareamentos" com valor
      lista, ou algum item estiver malformado (sem "tese" inteiro ou
      "pedido" string);
    - um índice de tese devolvido no pareamento estiver fora do intervalo
      válido (0 a `len(teses) - 1`) ou aparecer repetido na resposta.
    """
    if piece_type.authorship == Authorship.JUIZO:
        return []

    segmento_por_parte = {segmento.fixed_part_id: segmento for segmento in segmentos}

    fragmento = ThesisComponent.FRAGMENTO_ARGUMENTATIVO
    partes_alvo = [
        parte
        for parte in piece_type.fixed_parts
        if parte.receives_theses and parte.thesis_component == fragmento
    ]

    teses: list[TeseCandidata] = []
    for parte in partes_alvo:
        segmento = segmento_por_parte.get(parte.id)
        if segmento is None:
            continue
        texto_da_parte = text[segmento.start : segmento.end]
        teses.extend(_extrair_teses_da_parte(texto_da_parte, parte, area, llm))

    parte_pedido = next(
        (
            parte
            for parte in piece_type.fixed_parts
            if parte.thesis_component == ThesisComponent.PEDIDO
        ),
        None,
    )
    if parte_pedido is None or not teses:
        return teses

    segmento_pedido = segmento_por_parte.get(parte_pedido.id)
    if segmento_pedido is None:
        return teses

    texto_pedido = text[segmento_pedido.start : segmento_pedido.end]
    return _parear_pedidos(teses, texto_pedido, area, llm)


def _extrair_teses_da_parte(
    texto_da_parte: str,
    parte: FixedPart,
    area: AreaConfig,
    llm: LLMProvider,
) -> list[TeseCandidata]:
    template = area.prompts.get(_NOME_PROMPT_TESES)
    if template is None:
        raise IngestionError(
            f"a área '{area.slug}' não tem o prompt obrigatório '{_NOME_PROMPT_TESES}' configurado "
            f"(prompts disponíveis: {sorted(area.prompts)})"
        )

    prompt = render_prompt(template, rotulo_da_parte=parte.label, texto_da_parte=texto_da_parte)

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
            "não foi possível interpretar a resposta do LLM ao extrair teses da parte "
            f"'{parte.id}': {exc}"
        ) from exc

    if not isinstance(dados, dict) or "teses" not in dados:
        raise IngestionError(
            f"resposta do LLM ao extrair teses da parte '{parte.id}' não contém a chave 'teses': "
            f"{dados!r}"
        )

    itens = dados["teses"]
    if not isinstance(itens, list):
        raise IngestionError(
            f"resposta do LLM ao extrair teses da parte '{parte.id}' tem 'teses' que não é uma "
            f"lista: {itens!r}"
        )

    teses: list[TeseCandidata] = []
    for item in itens:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("titulo"), str)
            or not isinstance(item.get("fragmento"), str)
        ):
            raise IngestionError(
                f"item da resposta do LLM ao extrair teses da parte '{parte.id}' está malformado "
                f"(esperado {{'titulo': str, 'fragmento': str}}): {item!r}"
            )
        fundamentos = item.get("fundamentos", [])
        if not isinstance(fundamentos, list) or not all(isinstance(f, str) for f in fundamentos):
            raise IngestionError(
                f"item da resposta do LLM ao extrair teses da parte '{parte.id}' tem 'fundamentos' "
                f"que não é uma lista de strings: {fundamentos!r}"
            )
        teses.append(
            TeseCandidata(
                titulo=item["titulo"],
                fragmento=item["fragmento"],
                fixed_part_id=parte.id,
                fundamentos=fundamentos,
            )
        )
    return teses


def _parear_pedidos(
    teses: list[TeseCandidata],
    texto_pedido: str,
    area: AreaConfig,
    llm: LLMProvider,
) -> list[TeseCandidata]:
    template = area.prompts.get(_NOME_PROMPT_PAREAMENTO)
    if template is None:
        raise IngestionError(
            f"a área '{area.slug}' não tem o prompt obrigatório '{_NOME_PROMPT_PAREAMENTO}' "
            f"configurado (prompts disponíveis: {sorted(area.prompts)})"
        )

    titulos_das_teses = "\n".join(f"{indice}: {tese.titulo}" for indice, tese in enumerate(teses))
    prompt = render_prompt(
        template, titulos_das_teses=titulos_das_teses, texto_da_parte=texto_pedido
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
            f"não foi possível interpretar a resposta do LLM ao parear pedidos a teses: {exc}"
        ) from exc

    if not isinstance(dados, dict) or "pareamentos" not in dados:
        raise IngestionError(
            f"resposta do LLM ao parear pedidos a teses não contém a chave 'pareamentos': {dados!r}"
        )

    itens = dados["pareamentos"]
    if not isinstance(itens, list):
        raise IngestionError(
            f"resposta do LLM ao parear pedidos a teses tem 'pareamentos' que não é uma lista: "
            f"{itens!r}"
        )

    pedido_por_indice: dict[int, str] = {}
    for item in itens:
        indice_bruto = item.get("tese") if isinstance(item, dict) else None
        if (
            not isinstance(item, dict)
            or not isinstance(indice_bruto, int)
            or isinstance(indice_bruto, bool)
            or not isinstance(item.get("pedido"), str)
        ):
            raise IngestionError(
                "item da resposta do LLM ao parear pedidos a teses está malformado (esperado "
                f"{{'tese': int, 'pedido': str}}): {item!r}"
            )
        indice = indice_bruto
        if indice < 0 or indice >= len(teses):
            raise IngestionError(
                f"a resposta do LLM ao parear pedidos a teses devolveu o índice de tese {indice}, "
                f"fora do intervalo válido de teses extraídas (0 a {len(teses) - 1})"
            )
        if indice in pedido_por_indice:
            raise IngestionError(
                f"a resposta do LLM ao parear pedidos a teses devolveu o índice de tese {indice} "
                "mais de uma vez (pareamento repetido)"
            )
        pedido_por_indice[indice] = item["pedido"]

    return [
        tese.model_copy(update={"pedido": pedido_por_indice[indice]})
        if indice in pedido_por_indice
        else tese
        for indice, tese in enumerate(teses)
    ]
