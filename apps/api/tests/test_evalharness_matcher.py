from __future__ import annotations

from pathlib import Path

import pytest

from iajuridica_api.evalharness import matcher as matcher_module
from iajuridica_api.evalharness.corpus import GabaritoTese
from iajuridica_api.evalharness.matcher import (
    ExtractedThesis,
    MatcherError,
    MatchResult,
    load_alias_map,
    match_theses,
)
from iajuridica_api.llm import FakeProvider, LLMResponse

# Chave estável usada em todos os testes de estágio 2: o texto fixo do
# prompt do judge, sempre presente e único por chamada nestes testes (um
# único match_theses por teste chama o LLM no máximo uma vez).
_CHAVE_PROMPT_JUDGE = "Você é um juiz"


def _gabarito(nome: str, **kwargs: object) -> GabaritoTese:
    return GabaritoTese(nome=nome, categoria="categoria de exemplo", **kwargs)  # type: ignore[arg-type]


# ---------- estágio 1 (determinístico) ----------


def test_estagio1_titulos_identicos_casam() -> None:
    extraidas = [ExtractedThesis(titulo="adicional de exemplo x")]
    gabarito = [_gabarito("adicional de exemplo x")]
    llm = FakeProvider({})

    resultado = match_theses(extraidas, gabarito, llm)

    assert resultado.pares == [(0, 0)]
    assert resultado.extraidas_sem_par == []
    assert resultado.gabarito_sem_par == []
    assert resultado.origem == {"0:0": "deterministico"}
    assert resultado.justificativas == {}


def test_estagio1_variacao_acento_caixa_pontuacao_casa() -> None:
    extraidas = [ExtractedThesis(titulo="Adicional de Exemplo, X!")]
    gabarito = [_gabarito("adiCIONAL   de exemplo x")]
    llm = FakeProvider({})

    resultado = match_theses(extraidas, gabarito, llm)

    assert resultado.pares == [(0, 0)]
    assert resultado.origem == {"0:0": "deterministico"}


def test_estagio1_item_sem_correspondente_fica_sem_par(monkeypatch: pytest.MonkeyPatch) -> None:
    # Estágio 1 não casa nada; sem chamada ao LLM, item fica sem par.
    extraidas = [ExtractedThesis(titulo="tese totalmente diferente")]
    gabarito: list[GabaritoTese] = []
    llm = FakeProvider({})

    resultado = match_theses(extraidas, gabarito, llm)

    assert resultado.pares == []
    assert resultado.extraidas_sem_par == [0]
    assert resultado.gabarito_sem_par == []


def test_estagio1_empate_pareia_o_primeiro_e_deixa_o_resto_sem_par() -> None:
    # Duas extraídas normalizam igual a um único item do gabarito: a
    # primeira em ordem de índice ganha o par; a segunda fica sem par
    # (não há segundo item do gabarito residual, então o judge nem é
    # chamado).
    extraidas = [
        ExtractedThesis(titulo="tese repetida"),
        ExtractedThesis(titulo="Tese Repetida"),
    ]
    gabarito = [_gabarito("tese repetida")]
    llm = FakeProvider({})

    resultado = match_theses(extraidas, gabarito, llm)

    assert resultado.pares == [(0, 0)]
    assert resultado.extraidas_sem_par == [1]
    assert resultado.gabarito_sem_par == []
    assert resultado.origem == {"0:0": "deterministico"}


# ---------- estágio 1 com aliases ----------


def test_aliases_yaml_variante_bate_via_estagio1(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    aliases_path = tmp_path / "aliases.yaml"
    aliases_path.write_text(
        "aliases:\n"
        '  - canonico: "verba de exemplo x"\n'
        '    variantes: ["adicional de exemplo x", "verba x extraordinaria"]\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(matcher_module, "_default_aliases_path", lambda: aliases_path)

    extraidas = [ExtractedThesis(titulo="Adicional de Exemplo X")]
    gabarito = [_gabarito("verba de exemplo x")]
    llm = FakeProvider({})

    resultado = match_theses(extraidas, gabarito, llm)

    assert resultado.pares == [(0, 0)]
    assert resultado.origem == {"0:0": "deterministico"}


def test_aliases_yaml_padrao_carrega_sem_erro() -> None:
    # O aliases.yaml que acompanha o pacote precisa ser válido (mesmo que
    # quase vazio).
    alias_map = load_alias_map()
    assert isinstance(alias_map, dict)


def test_aliases_yaml_malformado_levanta_matchererror_nomeando_arquivo(tmp_path: Path) -> None:
    aliases_path = tmp_path / "aliases-quebrado.yaml"
    aliases_path.write_text("isto nao e um mapeamento valido: [1, 2\n", encoding="utf-8")

    with pytest.raises(MatcherError, match="aliases-quebrado.yaml"):
        load_alias_map(aliases_path)


def test_aliases_yaml_sem_chave_aliases_levanta_matchererror(tmp_path: Path) -> None:
    aliases_path = tmp_path / "aliases-sem-chave.yaml"
    aliases_path.write_text("outra_chave: []\n", encoding="utf-8")

    with pytest.raises(MatcherError, match="aliases-sem-chave.yaml"):
        load_alias_map(aliases_path)


# ---------- estágio 2 (judge via LLM) ----------


def test_estagio2_par_residual_e_marcado_como_judge() -> None:
    extraidas = [ExtractedThesis(titulo="adicional de exemplo x", fundamentos=["art. 1 lei x"])]
    gabarito = [
        _gabarito(
            "verba de exemplo y completamente distinta", fundamento_legal=["art. 2 lei y"]
        )
    ]
    resposta_json = (
        '{"pares": [{"extraida": 0, "gabarito": 0, '
        '"justificativa": "mesma tese, redacao diferente"}]}'
    )
    llm = FakeProvider({_CHAVE_PROMPT_JUDGE: resposta_json})

    resultado = match_theses(extraidas, gabarito, llm)

    assert resultado.pares == [(0, 0)]
    assert resultado.extraidas_sem_par == []
    assert resultado.gabarito_sem_par == []
    assert resultado.origem == {"0:0": "judge"}
    assert resultado.justificativas == {"0:0": "mesma tese, redacao diferente"}


def test_estagio2_indice_reutilizado_levanta_matchererror() -> None:
    extraidas = [
        ExtractedThesis(titulo="tese residual a"),
        ExtractedThesis(titulo="tese residual b"),
    ]
    gabarito = [
        _gabarito("tese gabarito a"),
        _gabarito("tese gabarito b"),
    ]
    resposta_json = (
        '{"pares": ['
        '{"extraida": 0, "gabarito": 0, "justificativa": "j1"}, '
        '{"extraida": 0, "gabarito": 1, "justificativa": "j2"}'
        "]}"
    )
    llm = FakeProvider({_CHAVE_PROMPT_JUDGE: resposta_json})

    with pytest.raises(MatcherError):
        match_theses(extraidas, gabarito, llm)


def test_estagio2_indice_fora_do_range_levanta_matchererror() -> None:
    extraidas = [ExtractedThesis(titulo="tese residual a")]
    gabarito = [_gabarito("tese gabarito a")]
    resposta_json = '{"pares": [{"extraida": 0, "gabarito": 5, "justificativa": "j1"}]}'
    llm = FakeProvider({_CHAVE_PROMPT_JUDGE: resposta_json})

    with pytest.raises(MatcherError):
        match_theses(extraidas, gabarito, llm)


def test_estagio2_indice_nao_residual_levanta_matchererror() -> None:
    # Estágio 1 já resolve o par (0, 0); o judge tentando reutilizar o
    # índice 0 do lado do gabarito (que não está mais residual) deve
    # falhar, mesmo sendo um índice "válido" em termos absolutos.
    extraidas = [
        ExtractedThesis(titulo="tese identica"),
        ExtractedThesis(titulo="tese residual a"),
    ]
    gabarito = [
        _gabarito("tese identica"),
        _gabarito("tese gabarito residual"),
    ]
    resposta_json = '{"pares": [{"extraida": 1, "gabarito": 0, "justificativa": "j1"}]}'
    llm = FakeProvider({_CHAVE_PROMPT_JUDGE: resposta_json})

    with pytest.raises(MatcherError):
        match_theses(extraidas, gabarito, llm)


class _RecordingProvider:
    """Provider de teste que grava os prompts recebidos e devolve sempre a
    mesma resposta canned. Usado para inspecionar o texto do prompt do judge."""

    def __init__(self, resposta: str) -> None:
        self._resposta = resposta
        self.prompts: list[str] = []

    def complete(
        self,
        *,
        prompt: str,
        model_alias: str,
        max_tokens: int = 4096,
        temperature: float = 0.0,
    ) -> LLMResponse:
        self.prompts.append(prompt)
        return LLMResponse(text=self._resposta, input_tokens=1, output_tokens=1)


def test_prompt_do_judge_contem_regra_de_muitos_pra_um() -> None:
    # Caso real observado: várias extraídas finas correspondendo a UM item
    # consolidado do gabarito. O prompt precisa instruir o judge a escolher
    # só o melhor par e deixar as demais sem par, nas duas direções, sem
    # nunca repetir índice. A validação 1:1 continua sendo a rede de
    # segurança; esta é a instrução de comportamento.
    llm = _RecordingProvider('{"pares": []}')
    extraidas = [ExtractedThesis(titulo="tese residual a")]
    gabarito = [_gabarito("tese gabarito completamente distinta")]

    match_theses(extraidas, gabarito, llm)

    assert len(llm.prompts) == 1
    prompt = llm.prompts[0]
    assert "melhor representa" in prompt
    assert "SEM par" in prompt
    assert "NUNCA repita um" in prompt


def test_estagio2_judge_deixa_item_sem_par() -> None:
    extraidas = [ExtractedThesis(titulo="tese residual a")]
    gabarito = [_gabarito("tese gabarito completamente distinta")]
    resposta_json = '{"pares": []}'
    llm = FakeProvider({_CHAVE_PROMPT_JUDGE: resposta_json})

    resultado = match_theses(extraidas, gabarito, llm)

    assert resultado.pares == []
    assert resultado.extraidas_sem_par == [0]
    assert resultado.gabarito_sem_par == [0]
    assert resultado.origem == {}
    assert resultado.justificativas == {}


# ---------- casos de borda sem chamada ao LLM ----------


def test_ambos_vazios_nao_chama_llm() -> None:
    llm = FakeProvider({})
    resultado = match_theses([], [], llm)

    assert resultado == MatchResult(
        pares=[], extraidas_sem_par=[], gabarito_sem_par=[], origem={}, justificativas={}
    )


def test_extraidas_vazias_gabarito_nao_vazio_nao_chama_llm() -> None:
    llm = FakeProvider({})
    gabarito = [_gabarito("tese gabarito a")]

    resultado = match_theses([], gabarito, llm)

    assert resultado.pares == []
    assert resultado.gabarito_sem_par == [0]


def test_tudo_resolvido_no_estagio1_nao_chama_llm() -> None:
    # FakeProvider sem respostas: qualquer chamada levantaria AssertionError.
    # O teste passar prova que o estágio 2 nunca foi acionado.
    extraidas = [
        ExtractedThesis(titulo="tese a"),
        ExtractedThesis(titulo="tese b"),
    ]
    gabarito = [
        _gabarito("tese a"),
        _gabarito("tese b"),
    ]
    llm = FakeProvider({})

    resultado = match_theses(extraidas, gabarito, llm)

    assert set(resultado.pares) == {(0, 0), (1, 1)}
    assert resultado.extraidas_sem_par == []
    assert resultado.gabarito_sem_par == []
