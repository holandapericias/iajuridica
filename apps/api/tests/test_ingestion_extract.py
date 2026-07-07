from __future__ import annotations

import pytest

from iajuridica_api.area_config import (
    AreaConfig,
    Authorship,
    Courts,
    FixedPart,
    GenerationConfig,
    Party,
    PieceType,
    ThesisComponent,
)
from iajuridica_api.ingestion import IngestionError, Segmento, TeseCandidata, extract_theses
from iajuridica_api.llm import FakeProvider, LLMResponse

# Módulo genérico: nenhuma referência a qualquer área real do direito nem a
# literais da config real. Área e partes fixas sintéticas, só pra exercitar o
# contrato de extract_theses.

_TEMPLATE_EXTRACT_THESES = (
    "Rotulo da parte:\n<<rotulo_da_parte>>\n\nTexto da parte:\n<<texto_da_parte>>\n\n"
    'Responda com JSON {"teses": [...]}.'
)
_TEMPLATE_PAIR_PEDIDOS = (
    "Titulos das teses:\n<<titulos_das_teses>>\n\nTexto da parte:\n<<texto_da_parte>>\n\n"
    'Responda com JSON {"pareamentos": [...]}.'
)


def _piece_type(
    *fixed_parts: FixedPart, authorship: Authorship = Authorship.ADVOGADO
) -> PieceType:
    return PieceType(
        id="tipo_x", label="Tipo X", fixed_parts=list(fixed_parts), authorship=authorship
    )


def _area_sintetica(*, piece_type: PieceType, prompts: dict[str, str] | None = None) -> AreaConfig:
    return AreaConfig(
        id="sintetica",
        name="Área Sintética",
        slug="sintetica",
        locale="pt-BR",
        parties=[Party(id="parte_a", label_singular="Parte A", label_plural="Partes A")],
        courts=Courts(hierarchy=["Instância Única"]),
        generation=GenerationConfig(
            default_compose_model="modelo-composicao",
            default_retrieval_model="modelo-retrieval",
            extraction_model="modelo-extracao",
        ),
        piece_types={piece_type.id: piece_type},
        prompts=(
            prompts
            if prompts is not None
            else {
                "extract_theses": _TEMPLATE_EXTRACT_THESES,
                "pair_pedidos": _TEMPLATE_PAIR_PEDIDOS,
            }
        ),
    )


class CountingProvider:
    """
    Fake de teste que combina o casamento por substring do FakeProvider com
    contagem de chamadas e gravação dos prompts recebidos, pra testes que
    precisam provar quantas vezes o LLM foi (ou não foi) chamado e com que
    conteúdo exato.
    """

    def __init__(self, responses: dict[str, str]) -> None:
        self._fake = FakeProvider(responses)
        self.call_count = 0
        self.prompts: list[str] = []

    def complete(
        self,
        *,
        prompt: str,
        model_alias: str,
        max_tokens: int = 4096,
        temperature: float = 0.0,
    ) -> LLMResponse:
        self.call_count += 1
        self.prompts.append(prompt)
        return self._fake.complete(
            prompt=prompt, model_alias=model_alias, max_tokens=max_tokens, temperature=temperature
        )


def _parte_fragmento(part_id: str, label: str) -> FixedPart:
    return FixedPart(
        id=part_id,
        label=label,
        receives_theses=True,
        thesis_component=ThesisComponent.FRAGMENTO_ARGUMENTATIVO,
    )


def _parte_pedido(part_id: str, label: str) -> FixedPart:
    return FixedPart(
        id=part_id,
        label=label,
        receives_theses=True,
        thesis_component=ThesisComponent.PEDIDO,
    )


# ---------- extract_theses: autoria do juízo ----------


def test_extract_theses_juizo_retorna_lista_vazia_sem_chamar_llm() -> None:
    parte = _parte_fragmento("parte_1", "Rotulo 1")
    piece_type = _piece_type(parte, authorship=Authorship.JUIZO)
    area = _area_sintetica(piece_type=piece_type)
    fake = FakeProvider({})

    resultado = extract_theses("texto qualquer", [], piece_type, area, fake)

    assert resultado == []


# ---------- extract_theses: caminho feliz ----------


def test_extract_theses_duas_partes_fragmento_atribui_fixed_part_id_e_fundamentos() -> None:
    parte_a = _parte_fragmento("parte_a", "Rotulo A")
    parte_b = _parte_fragmento("parte_b", "Rotulo B")
    piece_type = _piece_type(parte_a, parte_b)
    area = _area_sintetica(piece_type=piece_type)

    texto = "cabecalho\nCONTEUDO A\nmais texto a\nCONTEUDO B\nmais texto b"
    start_a = texto.index("CONTEUDO A")
    end_a = texto.index("CONTEUDO B")
    start_b = end_a
    end_b = len(texto)
    segmentos = [
        Segmento(fixed_part_id="parte_a", start=start_a, end=end_a),
        Segmento(fixed_part_id="parte_b", start=start_b, end=end_b),
    ]

    resposta_a = (
        '{"teses": ['
        '{"titulo": "Tese A1", "fragmento": "frag a1"}, '
        '{"titulo": "Tese A2", "fragmento": "frag a2", "fundamentos": ["art. 1 da Lei X"]}'
        "]}"
    )
    resposta_b = '{"teses": [{"titulo": "Tese B1", "fragmento": "frag b1"}]}'

    fake = FakeProvider({"Rotulo A": resposta_a, "Rotulo B": resposta_b})

    resultado = extract_theses(texto, segmentos, piece_type, area, fake)

    assert len(resultado) == 3
    assert resultado[0].fixed_part_id == "parte_a"
    assert resultado[0].titulo == "Tese A1"
    assert resultado[0].fundamentos == []
    assert resultado[0].pedido is None
    assert resultado[1].fixed_part_id == "parte_a"
    assert resultado[1].fundamentos == ["art. 1 da Lei X"]
    assert resultado[2].fixed_part_id == "parte_b"
    assert resultado[2].titulo == "Tese B1"
    assert resultado[2].pedido is None
    assert all(t.citacoes == [] for t in resultado)


def test_extract_theses_parte_alvo_sem_segmento_e_ignorada_sem_chamada() -> None:
    parte_a = _parte_fragmento("parte_a", "Rotulo A")
    parte_b = _parte_fragmento("parte_b", "Rotulo B")
    piece_type = _piece_type(parte_a, parte_b)
    area = _area_sintetica(piece_type=piece_type)

    texto = "CONTEUDO A only"
    segmentos = [Segmento(fixed_part_id="parte_a", start=0, end=len(texto))]

    counting = CountingProvider({"Rotulo A": '{"teses": []}'})

    resultado = extract_theses(texto, segmentos, piece_type, area, counting)

    assert resultado == []
    assert counting.call_count == 1


def test_extract_theses_texto_da_parte_e_exatamente_a_fatia_do_segmento() -> None:
    parte_a = _parte_fragmento("parte_a", "Rotulo A")
    piece_type = _piece_type(parte_a)
    area = _area_sintetica(piece_type=piece_type)

    texto = "ANTES_DO_SEGMENTO\nCONTEUDO_DENTRO\nDEPOIS_DO_SEGMENTO"
    start = texto.index("CONTEUDO_DENTRO")
    end = start + len("CONTEUDO_DENTRO")
    segmentos = [Segmento(fixed_part_id="parte_a", start=start, end=end)]

    counting = CountingProvider({"Rotulo A": '{"teses": []}'})

    extract_theses(texto, segmentos, piece_type, area, counting)

    assert counting.call_count == 1
    prompt = counting.prompts[0]
    assert "CONTEUDO_DENTRO" in prompt
    assert "ANTES_DO_SEGMENTO" not in prompt
    assert "DEPOIS_DO_SEGMENTO" not in prompt


def test_extract_theses_usa_modelo_de_extracao_da_area_temperatura_zero_e_max_tokens() -> None:
    parte_a = _parte_fragmento("parte_a", "Rotulo A")
    piece_type = _piece_type(parte_a)
    area = _area_sintetica(piece_type=piece_type)
    segmentos = [Segmento(fixed_part_id="parte_a", start=0, end=5)]

    class _ProviderQueVerificaModelo:
        def complete(
            self,
            *,
            prompt: str,
            model_alias: str,
            max_tokens: int = 4096,
            temperature: float = 0.0,
        ) -> LLMResponse:
            assert model_alias == "modelo-extracao"
            assert temperature == 0
            assert max_tokens == 8000
            return LLMResponse(text='{"teses": []}', input_tokens=0, output_tokens=0)

    extract_theses("12345", segmentos, piece_type, area, _ProviderQueVerificaModelo())


# ---------- extract_theses: pareamento de pedidos ----------


def test_extract_theses_pareia_pedido_a_tese_por_indice() -> None:
    parte_frag = _parte_fragmento("parte_frag", "Rotulo Frag")
    parte_pedido = _parte_pedido("parte_pedido", "Rotulo Pedido")
    piece_type = _piece_type(parte_frag, parte_pedido)
    area = _area_sintetica(piece_type=piece_type)

    texto_frag = "CONTEUDO FRAG"
    texto_pedido = "condenacao ao pagamento do pedido verbatim aqui"
    texto = texto_frag + "\n" + texto_pedido
    start_frag, end_frag = 0, len(texto_frag)
    start_pedido = end_frag + 1
    end_pedido = len(texto)

    segmentos = [
        Segmento(fixed_part_id="parte_frag", start=start_frag, end=end_frag),
        Segmento(fixed_part_id="parte_pedido", start=start_pedido, end=end_pedido),
    ]

    resposta_teses = (
        '{"teses": ['
        '{"titulo": "Tese 0", "fragmento": "f0"}, '
        '{"titulo": "Tese 1", "fragmento": "f1"}'
        "]}"
    )
    resposta_pareamento = (
        '{"pareamentos": [{"tese": 0, '
        '"pedido": "condenacao ao pagamento do pedido verbatim aqui"}]}'
    )

    fake = FakeProvider({"Rotulo Frag": resposta_teses, "Titulos das teses:": resposta_pareamento})

    resultado = extract_theses(texto, segmentos, piece_type, area, fake)

    assert len(resultado) == 2
    assert resultado[0].pedido == "condenacao ao pagamento do pedido verbatim aqui"
    assert resultado[1].pedido is None


def test_extract_theses_pareamento_indice_fora_do_alcance_levanta_ingestion_error() -> None:
    parte_frag = _parte_fragmento("parte_frag", "Rotulo Frag")
    parte_pedido = _parte_pedido("parte_pedido", "Rotulo Pedido")
    piece_type = _piece_type(parte_frag, parte_pedido)
    area = _area_sintetica(piece_type=piece_type)

    texto = "CONTEUDO FRAG\ntexto de pedido"
    segmentos = [
        Segmento(fixed_part_id="parte_frag", start=0, end=13),
        Segmento(fixed_part_id="parte_pedido", start=14, end=len(texto)),
    ]

    resposta_teses = '{"teses": [{"titulo": "Tese 0", "fragmento": "f0"}]}'
    resposta_pareamento = '{"pareamentos": [{"tese": 5, "pedido": "x"}]}'

    fake = FakeProvider({"Rotulo Frag": resposta_teses, "Titulos das teses:": resposta_pareamento})

    with pytest.raises(IngestionError, match="5"):
        extract_theses(texto, segmentos, piece_type, area, fake)


def test_extract_theses_pareamento_indice_reutilizado_levanta_ingestion_error() -> None:
    parte_frag = _parte_fragmento("parte_frag", "Rotulo Frag")
    parte_pedido = _parte_pedido("parte_pedido", "Rotulo Pedido")
    piece_type = _piece_type(parte_frag, parte_pedido)
    area = _area_sintetica(piece_type=piece_type)

    texto = "CONTEUDO FRAG\ntexto de pedido"
    segmentos = [
        Segmento(fixed_part_id="parte_frag", start=0, end=13),
        Segmento(fixed_part_id="parte_pedido", start=14, end=len(texto)),
    ]

    resposta_teses = '{"teses": [{"titulo": "Tese 0", "fragmento": "f0"}]}'
    resposta_pareamento = (
        '{"pareamentos": [{"tese": 0, "pedido": "a"}, {"tese": 0, "pedido": "b"}]}'
    )

    fake = FakeProvider({"Rotulo Frag": resposta_teses, "Titulos das teses:": resposta_pareamento})

    with pytest.raises(IngestionError, match="0"):
        extract_theses(texto, segmentos, piece_type, area, fake)


def test_extract_theses_sem_teses_extraidas_nao_chama_pareamento() -> None:
    parte_frag = _parte_fragmento("parte_frag", "Rotulo Frag")
    parte_pedido = _parte_pedido("parte_pedido", "Rotulo Pedido")
    piece_type = _piece_type(parte_frag, parte_pedido)
    area = _area_sintetica(piece_type=piece_type)

    texto = "CONTEUDO FRAG\ntexto de pedido"
    segmentos = [
        Segmento(fixed_part_id="parte_frag", start=0, end=13),
        Segmento(fixed_part_id="parte_pedido", start=14, end=len(texto)),
    ]

    counting = CountingProvider({"Rotulo Frag": '{"teses": []}'})

    resultado = extract_theses(texto, segmentos, piece_type, area, counting)

    assert resultado == []
    assert counting.call_count == 1


def test_extract_theses_parte_pedido_sem_segmento_nao_chama_pareamento() -> None:
    parte_frag = _parte_fragmento("parte_frag", "Rotulo Frag")
    parte_pedido = _parte_pedido("parte_pedido", "Rotulo Pedido")
    piece_type = _piece_type(parte_frag, parte_pedido)
    area = _area_sintetica(piece_type=piece_type)

    texto = "CONTEUDO FRAG"
    segmentos = [Segmento(fixed_part_id="parte_frag", start=0, end=len(texto))]

    resposta_teses = '{"teses": [{"titulo": "Tese 0", "fragmento": "f0"}]}'
    counting = CountingProvider({"Rotulo Frag": resposta_teses})

    resultado = extract_theses(texto, segmentos, piece_type, area, counting)

    assert len(resultado) == 1
    assert resultado[0].pedido is None
    assert counting.call_count == 1


def test_extract_theses_sem_parte_pedido_no_tipo_de_peca_nao_chama_pareamento() -> None:
    parte_frag = _parte_fragmento("parte_frag", "Rotulo Frag")
    piece_type = _piece_type(parte_frag)
    area = _area_sintetica(piece_type=piece_type)

    texto = "CONTEUDO FRAG"
    segmentos = [Segmento(fixed_part_id="parte_frag", start=0, end=len(texto))]

    resposta_teses = '{"teses": [{"titulo": "Tese 0", "fragmento": "f0"}]}'
    counting = CountingProvider({"Rotulo Frag": resposta_teses})

    resultado = extract_theses(texto, segmentos, piece_type, area, counting)

    assert len(resultado) == 1
    assert resultado[0].pedido is None
    assert counting.call_count == 1


# ---------- extract_theses: prompt ausente ----------


def test_extract_theses_sem_prompt_extract_theses_configurado_levanta_ingestion_error() -> None:
    parte_a = _parte_fragmento("parte_a", "Rotulo A")
    piece_type = _piece_type(parte_a)
    area = _area_sintetica(piece_type=piece_type, prompts={"pair_pedidos": _TEMPLATE_PAIR_PEDIDOS})
    segmentos = [Segmento(fixed_part_id="parte_a", start=0, end=5)]
    fake = FakeProvider({})

    with pytest.raises(IngestionError, match="extract_theses"):
        extract_theses("12345", segmentos, piece_type, area, fake)


def test_extract_theses_sem_prompt_pair_pedidos_configurado_levanta_ingestion_error() -> None:
    parte_frag = _parte_fragmento("parte_frag", "Rotulo Frag")
    parte_pedido = _parte_pedido("parte_pedido", "Rotulo Pedido")
    piece_type = _piece_type(parte_frag, parte_pedido)
    area = _area_sintetica(
        piece_type=piece_type, prompts={"extract_theses": _TEMPLATE_EXTRACT_THESES}
    )

    texto = "CONTEUDO FRAG\ntexto de pedido"
    segmentos = [
        Segmento(fixed_part_id="parte_frag", start=0, end=13),
        Segmento(fixed_part_id="parte_pedido", start=14, end=len(texto)),
    ]
    fake = FakeProvider({"Rotulo Frag": '{"teses": [{"titulo": "Tese 0", "fragmento": "f0"}]}'})

    with pytest.raises(IngestionError, match="pair_pedidos"):
        extract_theses(texto, segmentos, piece_type, area, fake)


# ---------- extract_theses: respostas malformadas ----------


def test_extract_theses_json_malformado_levanta_ingestion_error_encadeado() -> None:
    parte_a = _parte_fragmento("parte_a", "Rotulo A")
    piece_type = _piece_type(parte_a)
    area = _area_sintetica(piece_type=piece_type)
    segmentos = [Segmento(fixed_part_id="parte_a", start=0, end=5)]
    fake = FakeProvider({"Rotulo A": "isto não é json de jeito nenhum"})

    with pytest.raises(IngestionError) as exc_info:
        extract_theses("12345", segmentos, piece_type, area, fake)
    assert exc_info.value.__cause__ is not None


def test_extract_theses_falta_chave_teses_levanta_ingestion_error() -> None:
    parte_a = _parte_fragmento("parte_a", "Rotulo A")
    piece_type = _piece_type(parte_a)
    area = _area_sintetica(piece_type=piece_type)
    segmentos = [Segmento(fixed_part_id="parte_a", start=0, end=5)]
    fake = FakeProvider({"Rotulo A": '{"outra_chave": []}'})

    with pytest.raises(IngestionError, match="teses"):
        extract_theses("12345", segmentos, piece_type, area, fake)


def test_extract_theses_teses_nao_lista_levanta_ingestion_error() -> None:
    parte_a = _parte_fragmento("parte_a", "Rotulo A")
    piece_type = _piece_type(parte_a)
    area = _area_sintetica(piece_type=piece_type)
    segmentos = [Segmento(fixed_part_id="parte_a", start=0, end=5)]
    fake = FakeProvider({"Rotulo A": '{"teses": "nao sou lista"}'})

    with pytest.raises(IngestionError, match="lista"):
        extract_theses("12345", segmentos, piece_type, area, fake)


def test_extract_theses_item_sem_titulo_levanta_ingestion_error() -> None:
    parte_a = _parte_fragmento("parte_a", "Rotulo A")
    piece_type = _piece_type(parte_a)
    area = _area_sintetica(piece_type=piece_type)
    segmentos = [Segmento(fixed_part_id="parte_a", start=0, end=5)]
    fake = FakeProvider({"Rotulo A": '{"teses": [{"fragmento": "f0"}]}'})

    with pytest.raises(IngestionError, match="malformado"):
        extract_theses("12345", segmentos, piece_type, area, fake)


def test_extract_theses_item_com_fundamentos_nao_lista_levanta_ingestion_error() -> None:
    parte_a = _parte_fragmento("parte_a", "Rotulo A")
    piece_type = _piece_type(parte_a)
    area = _area_sintetica(piece_type=piece_type)
    segmentos = [Segmento(fixed_part_id="parte_a", start=0, end=5)]
    fake = FakeProvider(
        {"Rotulo A": '{"teses": [{"titulo": "T", "fragmento": "f", "fundamentos": "nao lista"}]}'}
    )

    with pytest.raises(IngestionError, match="fundamentos"):
        extract_theses("12345", segmentos, piece_type, area, fake)


def test_extract_theses_pareamento_json_malformado_levanta_ingestion_error_encadeado() -> None:
    parte_frag = _parte_fragmento("parte_frag", "Rotulo Frag")
    parte_pedido = _parte_pedido("parte_pedido", "Rotulo Pedido")
    piece_type = _piece_type(parte_frag, parte_pedido)
    area = _area_sintetica(piece_type=piece_type)

    texto = "CONTEUDO FRAG\ntexto de pedido"
    segmentos = [
        Segmento(fixed_part_id="parte_frag", start=0, end=13),
        Segmento(fixed_part_id="parte_pedido", start=14, end=len(texto)),
    ]

    fake = FakeProvider(
        {
            "Rotulo Frag": '{"teses": [{"titulo": "Tese 0", "fragmento": "f0"}]}',
            "Titulos das teses:": "isto não é json de jeito nenhum",
        }
    )

    with pytest.raises(IngestionError) as exc_info:
        extract_theses(texto, segmentos, piece_type, area, fake)
    assert exc_info.value.__cause__ is not None


def test_extract_theses_pareamento_falta_chave_pareamentos_levanta_ingestion_error() -> None:
    parte_frag = _parte_fragmento("parte_frag", "Rotulo Frag")
    parte_pedido = _parte_pedido("parte_pedido", "Rotulo Pedido")
    piece_type = _piece_type(parte_frag, parte_pedido)
    area = _area_sintetica(piece_type=piece_type)

    texto = "CONTEUDO FRAG\ntexto de pedido"
    segmentos = [
        Segmento(fixed_part_id="parte_frag", start=0, end=13),
        Segmento(fixed_part_id="parte_pedido", start=14, end=len(texto)),
    ]

    fake = FakeProvider(
        {
            "Rotulo Frag": '{"teses": [{"titulo": "Tese 0", "fragmento": "f0"}]}',
            "Titulos das teses:": '{"outra_chave": []}',
        }
    )

    with pytest.raises(IngestionError, match="pareamentos"):
        extract_theses(texto, segmentos, piece_type, area, fake)


def test_extract_theses_pareamento_item_malformado_levanta_ingestion_error() -> None:
    parte_frag = _parte_fragmento("parte_frag", "Rotulo Frag")
    parte_pedido = _parte_pedido("parte_pedido", "Rotulo Pedido")
    piece_type = _piece_type(parte_frag, parte_pedido)
    area = _area_sintetica(piece_type=piece_type)

    texto = "CONTEUDO FRAG\ntexto de pedido"
    segmentos = [
        Segmento(fixed_part_id="parte_frag", start=0, end=13),
        Segmento(fixed_part_id="parte_pedido", start=14, end=len(texto)),
    ]

    fake = FakeProvider(
        {
            "Rotulo Frag": '{"teses": [{"titulo": "Tese 0", "fragmento": "f0"}]}',
            "Titulos das teses:": '{"pareamentos": [{"tese": "nao inteiro", "pedido": "x"}]}',
        }
    )

    with pytest.raises(IngestionError, match="malformado"):
        extract_theses(texto, segmentos, piece_type, area, fake)


# ---------- modelo: importação e reexportação ----------


def test_tese_candidata_ainda_reexportada_do_pacote_ingestion() -> None:
    t = TeseCandidata(titulo="T", fragmento="F", fixed_part_id="parte_x")
    assert t.pedido is None
