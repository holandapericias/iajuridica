from __future__ import annotations

import pytest
from pydantic import ValidationError

from iajuridica_api.area_config import (
    AreaConfig,
    Courts,
    FixedPart,
    GenerationConfig,
    Party,
    PieceType,
)
from iajuridica_api.ingestion import (
    Citacao,
    GrupoDeTeses,
    IngestionError,
    ResultadoIngestao,
    Segmento,
    TeseCandidata,
    classify_piece,
)
from iajuridica_api.llm import FakeProvider, LLMResponse

# Módulo genérico: nenhuma referência a qualquer área real do direito nem a
# literais da config real. A área usada nos testes é sintética, com dois tipos
# de peça fictícios (tipo_x / tipo_y), só pra exercitar o contrato de
# classify_piece.

_TEMPLATE_CLASSIFY_PIECE = (
    "Tipos de peça possíveis:\n<<tipos_de_peca>>\n\n"
    "Início do texto:\n<<inicio_do_texto>>\n\n"
    "Responda com JSON {\"piece_type_id\": \"...\"}."
)


def _piece_type(piece_type_id: str, label: str) -> PieceType:
    return PieceType(
        id=piece_type_id,
        label=label,
        fixed_parts=[FixedPart(id="cabecalho", label="Cabeçalho")],
    )


def _area_sintetica(*, prompts: dict[str, str] | None = None) -> AreaConfig:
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
        piece_types={
            "tipo_x": _piece_type("tipo_x", "Tipo X"),
            "tipo_y": _piece_type("tipo_y", "Tipo Y"),
        },
        prompts=prompts if prompts is not None else {"classify_piece": _TEMPLATE_CLASSIFY_PIECE},
    )


class RecordingProvider:
    """
    Fake de teste que grava o último prompt recebido, pra testes que
    precisam inspecionar o conteúdo exato enviado ao LLM (ex.: truncamento).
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


# ---------- classify_piece ----------


def test_classify_piece_retorna_id_devolvido_pelo_llm() -> None:
    area = _area_sintetica()
    fake = FakeProvider({"Tipos de peça possíveis": '{"piece_type_id": "tipo_x"}'})

    resultado = classify_piece("Excelentíssimo Senhor Doutor Juiz...", area, fake)

    assert resultado == "tipo_x"


def test_classify_piece_id_desconhecido_levanta_ingestion_error_nomeando_id() -> None:
    area = _area_sintetica()
    fake = FakeProvider({"Tipos de peça possíveis": '{"piece_type_id": "tipo_bogus"}'})

    with pytest.raises(IngestionError, match="tipo_bogus") as exc_info:
        classify_piece("texto qualquer", area, fake)
    # A mensagem precisa nomear o id inválido E os ids válidos da área.
    mensagem = str(exc_info.value)
    assert "tipo_x" in mensagem
    assert "tipo_y" in mensagem


def test_classify_piece_json_malformado_levanta_ingestion_error_encadeado() -> None:
    area = _area_sintetica()
    fake = FakeProvider({"Tipos de peça possíveis": "isto não é json de jeito nenhum"})

    with pytest.raises(IngestionError) as exc_info:
        classify_piece("texto qualquer", area, fake)
    assert exc_info.value.__cause__ is not None


def test_classify_piece_falta_chave_piece_type_id_levanta_ingestion_error() -> None:
    area = _area_sintetica()
    fake = FakeProvider({"Tipos de peça possíveis": '{"outra_chave": "tipo_x"}'})

    with pytest.raises(IngestionError, match="piece_type_id"):
        classify_piece("texto qualquer", area, fake)


def test_classify_piece_piece_type_id_nao_string_levanta_ingestion_error() -> None:
    area = _area_sintetica()
    fake = FakeProvider({"Tipos de peça possíveis": '{"piece_type_id": 123}'})

    with pytest.raises(IngestionError, match="piece_type_id"):
        classify_piece("texto qualquer", area, fake)


def test_classify_piece_sem_prompt_classify_piece_configurado_levanta_ingestion_error() -> None:
    area = _area_sintetica(prompts={})
    fake = FakeProvider({"nao deveria ser chamado": '{"piece_type_id": "tipo_x"}'})

    with pytest.raises(IngestionError, match="classify_piece"):
        classify_piece("texto qualquer", area, fake)


def test_classify_piece_trunca_no_inicio_chars_default() -> None:
    area = _area_sintetica()
    texto = ("a" * 4000) + "MARCADOR_ALEM_DO_CORTE"
    recorder = RecordingProvider('{"piece_type_id": "tipo_x"}')

    classify_piece(texto, area, recorder)

    assert recorder.last_prompt is not None
    assert "MARCADOR_ALEM_DO_CORTE" not in recorder.last_prompt
    assert "a" * 4000 in recorder.last_prompt


def test_classify_piece_inicio_chars_customizado() -> None:
    area = _area_sintetica()
    texto = "0123456789" + "MARCADOR_ALEM_DO_CORTE"
    recorder = RecordingProvider('{"piece_type_id": "tipo_x"}')

    classify_piece(texto, area, recorder, inicio_chars=10)

    assert recorder.last_prompt is not None
    assert "MARCADOR_ALEM_DO_CORTE" not in recorder.last_prompt
    assert "0123456789" in recorder.last_prompt


def test_classify_piece_lista_tipos_de_peca_ordenada_e_no_formato_id_label() -> None:
    area = _area_sintetica()
    recorder = RecordingProvider('{"piece_type_id": "tipo_x"}')

    classify_piece("texto qualquer", area, recorder)

    assert recorder.last_prompt is not None
    posicao_x = recorder.last_prompt.index("tipo_x: Tipo X")
    posicao_y = recorder.last_prompt.index("tipo_y: Tipo Y")
    assert posicao_x < posicao_y


def test_classify_piece_usa_modelo_de_extracao_da_area() -> None:
    area = _area_sintetica()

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
            return LLMResponse(text='{"piece_type_id": "tipo_x"}', input_tokens=0, output_tokens=0)

    classify_piece("texto qualquer", area, _ProviderQueVerificaModelo())


# ---------- modelos (contratos de dados) ----------


def test_citacao_construcao_valida() -> None:
    c = Citacao(fonte_id="sumula_x", referencia="Súmula 1 X", trecho="trecho citado")
    assert c.fonte_id == "sumula_x"
    assert c.trecho == "trecho citado"


def test_citacao_trecho_opcional() -> None:
    c = Citacao(fonte_id="sumula_x", referencia="Súmula 1 X")
    assert c.trecho is None


def test_citacao_campo_extra_rejeitado() -> None:
    with pytest.raises(ValidationError):
        Citacao(fonte_id="sumula_x", referencia="Súmula 1 X", campo_inventado="x")


def test_citacao_e_congelada() -> None:
    c = Citacao(fonte_id="sumula_x", referencia="Súmula 1 X")
    with pytest.raises(ValidationError):
        c.fonte_id = "outra_fonte"


def test_tese_candidata_construcao_valida() -> None:
    t = TeseCandidata(
        titulo="Título da tese",
        fragmento="Texto do bloco argumentativo",
        pedido="Pedido correspondente",
        fixed_part_id="parte_x",
        fundamentos=["art. 1 da Lei X"],
        citacoes=[Citacao(fonte_id="sumula_x", referencia="Súmula 1 X")],
    )
    assert t.fundamentos == ["art. 1 da Lei X"]
    assert t.citacoes[0].fonte_id == "sumula_x"


def test_tese_candidata_defaults() -> None:
    t = TeseCandidata(titulo="Título", fragmento="Fragmento", fixed_part_id="parte_x")
    assert t.pedido is None
    assert t.fundamentos == []
    assert t.citacoes == []


def test_tese_candidata_campo_extra_rejeitado() -> None:
    with pytest.raises(ValidationError):
        TeseCandidata(
            titulo="T",
            fragmento="F",
            fixed_part_id="parte_x",
            campo_inventado="x",
        )


def test_tese_candidata_e_congelada() -> None:
    t = TeseCandidata(titulo="Título", fragmento="Fragmento", fixed_part_id="parte_x")
    with pytest.raises(ValidationError):
        t.titulo = "Outro título"


def test_segmento_construcao_valida() -> None:
    s = Segmento(fixed_part_id="parte_x", start=10, end=100)
    assert s.start == 10
    assert s.end == 100


def test_segmento_campo_extra_rejeitado() -> None:
    with pytest.raises(ValidationError):
        Segmento(fixed_part_id="parte_x", start=0, end=1, campo_inventado="x")


def test_segmento_e_congelado() -> None:
    s = Segmento(fixed_part_id="parte_x", start=0, end=1)
    with pytest.raises(ValidationError):
        s.start = 5


def test_resultado_ingestao_construcao_valida() -> None:
    r = ResultadoIngestao(
        piece_type_id="tipo_x",
        authorship="advogado",
        segmentos=[Segmento(fixed_part_id="parte_x", start=0, end=10)],
        teses=[TeseCandidata(titulo="T", fragmento="F", fixed_part_id="parte_x")],
    )
    assert r.piece_type_id == "tipo_x"
    assert len(r.segmentos) == 1
    assert len(r.teses) == 1


def test_resultado_ingestao_teses_vazio_para_authorship_juizo() -> None:
    r = ResultadoIngestao(
        piece_type_id="tipo_y",
        authorship="juizo",
        segmentos=[Segmento(fixed_part_id="parte_y", start=0, end=10)],
        teses=[],
    )
    assert r.teses == []


def test_resultado_ingestao_campo_extra_rejeitado() -> None:
    with pytest.raises(ValidationError):
        ResultadoIngestao(
            piece_type_id="tipo_x",
            authorship="advogado",
            segmentos=[],
            teses=[],
            campo_inventado="x",
        )


def test_resultado_ingestao_e_congelado() -> None:
    r = ResultadoIngestao(
        piece_type_id="tipo_x", authorship="advogado", segmentos=[], teses=[]
    )
    with pytest.raises(ValidationError):
        r.authorship = "juizo"


def test_grupo_de_teses_construcao_valida() -> None:
    g = GrupoDeTeses(membros=[(0, 1), (2, 0)], titulo_canonico="Tese Canônica X")
    assert g.membros == [(0, 1), (2, 0)]
    assert g.titulo_canonico == "Tese Canônica X"


def test_grupo_de_teses_campo_extra_rejeitado() -> None:
    with pytest.raises(ValidationError):
        GrupoDeTeses(membros=[(0, 0)], titulo_canonico="X", campo_inventado="x")


def test_grupo_de_teses_e_congelado() -> None:
    g = GrupoDeTeses(membros=[(0, 0)], titulo_canonico="X")
    with pytest.raises(ValidationError):
        g.titulo_canonico = "Outro"
