from __future__ import annotations

import pytest

from iajuridica_api.area_config import (
    AreaConfig,
    Courts,
    FixedPart,
    GenerationConfig,
    Party,
    PieceType,
)
from iajuridica_api.ingestion import IngestionError, Segmento, segment_piece
from iajuridica_api.llm import FakeProvider, LLMResponse

# Módulo genérico: nenhuma referência a qualquer área real do direito nem a
# literais da config real. Área e partes fixas sintéticas, só pra exercitar o
# contrato de segment_piece.

_TEMPLATE_EXTRACT_PIECE_STRUCTURE = (
    "Partes fixas:\n<<partes_fixas>>\n\nTexto completo:\n<<texto>>\n\n"
    'Responda com JSON {"segmentos": [{"fixed_part_id": "...", "marcador": "..."}]}.'
)


def _piece_type(*fixed_part_ids: str) -> PieceType:
    return PieceType(
        id="tipo_x",
        label="Tipo X",
        fixed_parts=[
            FixedPart(id=pid, label=pid.replace("_", " ").title()) for pid in fixed_part_ids
        ],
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
            else {"extract_piece_structure": _TEMPLATE_EXTRACT_PIECE_STRUCTURE}
        ),
    )


class RecordingProvider:
    """
    Fake de teste que grava o último prompt recebido, pra testes que
    precisam inspecionar o conteúdo exato enviado ao LLM (ex.: ordem das
    partes fixas listadas).
    """

    def __init__(self, response_text: str) -> None:
        self._response_text = response_text
        self.last_prompt: str | None = None

    def complete(
        self,
        *,
        prompt: str,
        model_alias: str,
        max_tokens: int = 4096,
        temperature: float = 0.0,
    ) -> LLMResponse:
        self.last_prompt = prompt
        return LLMResponse(text=self._response_text, input_tokens=0, output_tokens=0)


# ---------- segment_piece: caminho feliz ----------


def test_segment_piece_resolve_offsets_exatos_de_tres_partes() -> None:
    piece_type = _piece_type("parte_1", "parte_2", "parte_3")
    area = _area_sintetica(piece_type=piece_type)

    cabecalho = "texto de cabecalho antes do primeiro marcador\n"
    marcador_a = "MARCADOR A"
    corpo_a = "\nconteudo da parte a\n"
    marcador_b = "MARCADOR B"
    corpo_b = "\nconteudo da parte b\n"
    marcador_c = "MARCADOR C"
    corpo_c = "\nconteudo da parte c"
    texto = cabecalho + marcador_a + corpo_a + marcador_b + corpo_b + marcador_c + corpo_c

    start_a = len(cabecalho)
    start_b = start_a + len(marcador_a) + len(corpo_a)
    start_c = start_b + len(marcador_b) + len(corpo_b)
    end_c = len(texto)

    fake = FakeProvider(
        {
            "Partes fixas:": (
                '{"segmentos": ['
                '{"fixed_part_id": "parte_1", "marcador": "MARCADOR A"}, '
                '{"fixed_part_id": "parte_2", "marcador": "MARCADOR B"}, '
                '{"fixed_part_id": "parte_3", "marcador": "MARCADOR C"}'
                "]}"
            )
        }
    )

    resultado = segment_piece(texto, piece_type, area, fake)

    assert resultado == [
        Segmento(fixed_part_id="parte_1", start=start_a, end=start_b),
        Segmento(fixed_part_id="parte_2", start=start_b, end=start_c),
        Segmento(fixed_part_id="parte_3", start=start_c, end=end_c),
    ]


def test_segment_piece_marcador_inventado_levanta_ingestion_error_nomeando_marcador() -> None:
    piece_type = _piece_type("parte_1")
    area = _area_sintetica(piece_type=piece_type)
    texto = "texto qualquer sem o marcador esperado"

    fake = FakeProvider(
        {
            "Partes fixas:": (
                '{"segmentos": [{"fixed_part_id": "parte_1", "marcador": "MARCADOR_INEXISTENTE"}]}'
            )
        }
    )

    with pytest.raises(IngestionError, match="MARCADOR_INEXISTENTE") as exc_info:
        segment_piece(texto, piece_type, area, fake)
    # O marcador não tem nenhuma ocorrência livre no texto (aqui, nenhuma
    # ocorrência de jeito nenhum): a mensagem aponta o diagnóstico.
    assert "inventado" in str(exc_info.value)


def test_segment_piece_resposta_fora_da_ordem_textual_resolve_e_ordena_por_offset() -> None:
    # Modelado no achado real da rodada de avaliação: a parte listada
    # primeiro na config (e portanto primeiro na resposta do LLM) aparece
    # DEPOIS da outra no texto real. A resolução não depende da ordem da
    # resposta: cada marcador é buscado a partir do início do texto e o
    # resultado sai ordenado pelo offset real, não pela ordem da resposta.
    piece_type = _piece_type("parte_1", "parte_2")
    area = _area_sintetica(piece_type=piece_type)

    bloco_b = "MARCADOR B\nconteudo da parte b\n"
    bloco_a = "MARCADOR A\nconteudo da parte a"
    texto = bloco_b + bloco_a

    start_b = 0
    start_a = len(bloco_b)
    end_a = len(texto)

    fake = FakeProvider(
        {
            "Partes fixas:": (
                '{"segmentos": ['
                '{"fixed_part_id": "parte_1", "marcador": "MARCADOR A"}, '
                '{"fixed_part_id": "parte_2", "marcador": "MARCADOR B"}'
                "]}"
            )
        }
    )

    resultado = segment_piece(texto, piece_type, area, fake)

    assert resultado == [
        Segmento(fixed_part_id="parte_2", start=start_b, end=start_a),
        Segmento(fixed_part_id="parte_1", start=start_a, end=end_a),
    ]


def test_segment_piece_fixed_part_id_desconhecido_levanta_ingestion_error() -> None:
    piece_type = _piece_type("parte_1")
    area = _area_sintetica(piece_type=piece_type)
    texto = "MARCADOR X\nconteudo"

    fake = FakeProvider(
        {
            "Partes fixas:": (
                '{"segmentos": [{"fixed_part_id": "parte_bogus", "marcador": "MARCADOR X"}]}'
            )
        }
    )

    with pytest.raises(IngestionError, match="parte_bogus"):
        segment_piece(texto, piece_type, area, fake)


def test_segment_piece_fixed_part_id_duplicado_levanta_ingestion_error() -> None:
    piece_type = _piece_type("parte_1")
    area = _area_sintetica(piece_type=piece_type)
    texto = "MARCADOR X\nconteudo\nMARCADOR X OUTRA VEZ\nmais conteudo"

    fake = FakeProvider(
        {
            "Partes fixas:": (
                '{"segmentos": ['
                '{"fixed_part_id": "parte_1", "marcador": "MARCADOR X"}, '
                '{"fixed_part_id": "parte_1", "marcador": "MARCADOR X OUTRA VEZ"}'
                "]}"
            )
        }
    )

    with pytest.raises(IngestionError, match="parte_1"):
        segment_piece(texto, piece_type, area, fake)


def test_segment_piece_parte_ausente_na_resposta_fica_ausente_no_resultado() -> None:
    piece_type = _piece_type("parte_1", "parte_2", "parte_3")
    area = _area_sintetica(piece_type=piece_type)

    marcador_a = "MARCADOR A"
    corpo_a = "\nconteudo da parte a\n"
    marcador_c = "MARCADOR C"
    corpo_c = "\nconteudo da parte c"
    texto = marcador_a + corpo_a + marcador_c + corpo_c

    start_a = 0
    start_c = len(marcador_a) + len(corpo_a)
    end_c = len(texto)

    fake = FakeProvider(
        {
            "Partes fixas:": (
                '{"segmentos": ['
                '{"fixed_part_id": "parte_1", "marcador": "MARCADOR A"}, '
                '{"fixed_part_id": "parte_3", "marcador": "MARCADOR C"}'
                "]}"
            )
        }
    )

    resultado = segment_piece(texto, piece_type, area, fake)

    assert resultado == [
        Segmento(fixed_part_id="parte_1", start=start_a, end=start_c),
        Segmento(fixed_part_id="parte_3", start=start_c, end=end_c),
    ]


def test_segment_piece_marcador_repetido_resolve_para_primeira_e_segunda_ocorrencia() -> None:
    piece_type = _piece_type("parte_1", "parte_2")
    area = _area_sintetica(piece_type=piece_type)

    marcador = "REPETIDO"
    bloco_1 = marcador + "\ncorpo um\n"
    bloco_2 = marcador + "\ncorpo dois"
    texto = bloco_1 + bloco_2

    start_1 = 0
    start_2 = len(bloco_1)
    end_2 = len(texto)

    fake = FakeProvider(
        {
            "Partes fixas:": (
                '{"segmentos": ['
                '{"fixed_part_id": "parte_1", "marcador": "REPETIDO"}, '
                '{"fixed_part_id": "parte_2", "marcador": "REPETIDO"}'
                "]}"
            )
        }
    )

    resultado = segment_piece(texto, piece_type, area, fake)

    assert resultado == [
        Segmento(fixed_part_id="parte_1", start=start_1, end=start_2),
        Segmento(fixed_part_id="parte_2", start=start_2, end=end_2),
    ]


def test_segment_piece_marcador_identico_com_resposta_invertida_pula_offset_reivindicado() -> None:
    # Duas partes com o MESMO texto de marcador, resposta listando parte_2
    # antes de parte_1. O primeiro item da resposta (parte_2) reivindica a
    # primeira ocorrência; o segundo item (parte_1) encontra a primeira
    # ocorrência já reivindicada, pula pra próxima livre e fica com a
    # segunda. Ambos resolvem sem erro e o resultado sai ordenado por offset.
    piece_type = _piece_type("parte_1", "parte_2")
    area = _area_sintetica(piece_type=piece_type)

    marcador = "REPETIDO"
    bloco_1 = marcador + "\ncorpo um\n"
    bloco_2 = marcador + "\ncorpo dois"
    texto = bloco_1 + bloco_2

    start_1 = 0
    start_2 = len(bloco_1)
    end_2 = len(texto)

    fake = FakeProvider(
        {
            "Partes fixas:": (
                '{"segmentos": ['
                '{"fixed_part_id": "parte_2", "marcador": "REPETIDO"}, '
                '{"fixed_part_id": "parte_1", "marcador": "REPETIDO"}'
                "]}"
            )
        }
    )

    resultado = segment_piece(texto, piece_type, area, fake)

    # parte_2 veio primeiro na resposta, então reivindicou a primeira
    # ocorrência (offset menor); parte_1 ficou com a segunda.
    assert resultado == [
        Segmento(fixed_part_id="parte_2", start=start_1, end=start_2),
        Segmento(fixed_part_id="parte_1", start=start_2, end=end_2),
    ]


def test_segment_piece_lista_vazia_retorna_lista_vazia() -> None:
    piece_type = _piece_type("parte_1")
    area = _area_sintetica(piece_type=piece_type)
    texto = "texto qualquer"

    fake = FakeProvider({"Partes fixas:": '{"segmentos": []}'})

    resultado = segment_piece(texto, piece_type, area, fake)

    assert resultado == []


def test_segment_piece_sem_prompt_configurado_levanta_ingestion_error_antes_de_chamar_llm() -> None:
    piece_type = _piece_type("parte_1")
    area = _area_sintetica(piece_type=piece_type, prompts={})
    fake = FakeProvider({})

    with pytest.raises(IngestionError, match="extract_piece_structure"):
        segment_piece("texto qualquer", piece_type, area, fake)


def test_segment_piece_prompt_partes_fixas_em_ordem_declarada() -> None:
    piece_type = _piece_type("parte_z", "parte_a", "parte_m")
    area = _area_sintetica(piece_type=piece_type)
    recorder = RecordingProvider('{"segmentos": []}')

    segment_piece("texto qualquer", piece_type, area, recorder)

    assert recorder.last_prompt is not None
    posicao_z = recorder.last_prompt.index("parte_z:")
    posicao_a = recorder.last_prompt.index("parte_a:")
    posicao_m = recorder.last_prompt.index("parte_m:")
    # Ordem declarada (z, a, m), não alfabética: prova que não há sort.
    assert posicao_z < posicao_a < posicao_m


def test_segment_piece_usa_modelo_de_extracao_da_area_e_temperatura_zero() -> None:
    piece_type = _piece_type("parte_1")
    area = _area_sintetica(piece_type=piece_type)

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
            assert temperature == 0.0
            return LLMResponse(text='{"segmentos": []}', input_tokens=0, output_tokens=0)

    segment_piece("texto qualquer", piece_type, area, _ProviderQueVerificaModelo())


# ---------- segment_piece: respostas malformadas ----------


def test_segment_piece_json_malformado_levanta_ingestion_error_encadeado() -> None:
    piece_type = _piece_type("parte_1")
    area = _area_sintetica(piece_type=piece_type)
    fake = FakeProvider({"Partes fixas:": "isto não é json de jeito nenhum"})

    with pytest.raises(IngestionError) as exc_info:
        segment_piece("texto qualquer", piece_type, area, fake)
    assert exc_info.value.__cause__ is not None


def test_segment_piece_falta_chave_segmentos_levanta_ingestion_error() -> None:
    piece_type = _piece_type("parte_1")
    area = _area_sintetica(piece_type=piece_type)
    fake = FakeProvider({"Partes fixas:": '{"outra_chave": []}'})

    with pytest.raises(IngestionError, match="segmentos"):
        segment_piece("texto qualquer", piece_type, area, fake)


def test_segment_piece_segmentos_nao_lista_levanta_ingestion_error() -> None:
    piece_type = _piece_type("parte_1")
    area = _area_sintetica(piece_type=piece_type)
    fake = FakeProvider({"Partes fixas:": '{"segmentos": "nao sou lista"}'})

    with pytest.raises(IngestionError, match="lista"):
        segment_piece("texto qualquer", piece_type, area, fake)


def test_segment_piece_item_malformado_levanta_ingestion_error() -> None:
    piece_type = _piece_type("parte_1")
    area = _area_sintetica(piece_type=piece_type)
    # Item sem "marcador" string (marcador numérico) e item sem dict.
    fake = FakeProvider(
        {"Partes fixas:": '{"segmentos": [{"fixed_part_id": "parte_1", "marcador": 123}]}'}
    )

    with pytest.raises(IngestionError, match="malformado"):
        segment_piece("texto qualquer", piece_type, area, fake)


def test_segment_piece_item_nao_dict_levanta_ingestion_error() -> None:
    piece_type = _piece_type("parte_1")
    area = _area_sintetica(piece_type=piece_type)
    fake = FakeProvider({"Partes fixas:": '{"segmentos": ["nao sou dict"]}'})

    with pytest.raises(IngestionError, match="malformado"):
        segment_piece("texto qualquer", piece_type, area, fake)
