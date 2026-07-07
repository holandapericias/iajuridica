from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from iajuridica_api.llm import (
    AnthropicProvider,
    CachingProvider,
    FakeProvider,
    LLMConfigError,
    LLMJsonError,
    LLMResponse,
    PromptRenderError,
    parse_json_block,
    render_prompt,
)

# ---------- FakeProvider ----------


def test_fake_provider_retorna_resposta_da_chave_que_casa() -> None:
    fake = FakeProvider({"classifique": "resposta a", "resuma": "resposta b"})
    resp = fake.complete(prompt="por favor classifique este texto", model_alias="qualquer")
    assert isinstance(resp, LLMResponse)
    assert resp.text == "resposta a"


def test_fake_provider_sem_chave_casando_levanta_erro() -> None:
    fake = FakeProvider({"classifique": "resposta a"})
    with pytest.raises(AssertionError):
        fake.complete(prompt="texto sem nenhuma chave conhecida", model_alias="qualquer")


def test_fake_provider_chave_ambigua_levanta_erro() -> None:
    fake = FakeProvider({"foo": "a", "foobar": "b"})
    with pytest.raises(AssertionError):
        fake.complete(prompt="texto contem foo e foobar", model_alias="qualquer")


def test_fake_provider_contagem_de_tokens_deterministica() -> None:
    fake = FakeProvider({"oi": "tudo bem"})
    resp = fake.complete(prompt="oi", model_alias="qualquer")
    assert resp.input_tokens == len("oi") // 4
    assert resp.output_tokens == len("tudo bem") // 4
    assert fake.usage_total == {
        "input_tokens": resp.input_tokens,
        "output_tokens": resp.output_tokens,
    }


# ---------- CachingProvider ----------


def test_caching_provider_segunda_chamada_identica_nao_chama_inner(tmp_path: Path) -> None:
    fake = FakeProvider({"classifique": "resultado"})
    cache = CachingProvider(fake, cache_dir=tmp_path / "cache")

    resp1 = cache.complete(prompt="classifique isto", model_alias="modelo-x")
    usage_apos_primeira = dict(fake.usage_total)
    resp2 = cache.complete(prompt="classifique isto", model_alias="modelo-x")

    assert resp1 == resp2
    # inner não deve ter sido chamado de novo: contador de uso não muda
    assert fake.usage_total == usage_apos_primeira


def test_caching_provider_prompt_diferente_gera_chave_diferente(tmp_path: Path) -> None:
    fake = FakeProvider({"classifique": "resultado a", "resuma": "resultado b"})
    cache_dir = tmp_path / "cache"
    cache = CachingProvider(fake, cache_dir=cache_dir)

    cache.complete(prompt="classifique isto", model_alias="modelo-x")
    cache.complete(prompt="resuma isto", model_alias="modelo-x")

    arquivos = list(cache_dir.glob("*.json"))
    assert len(arquivos) == 2


def test_caching_provider_escreve_arquivo_no_cache_dir(tmp_path: Path) -> None:
    fake = FakeProvider({"classifique": "resultado"})
    cache_dir = tmp_path / "cache"
    cache = CachingProvider(fake, cache_dir=cache_dir)

    cache.complete(prompt="classifique isto", model_alias="modelo-x")

    arquivos = list(cache_dir.glob("*.json"))
    assert len(arquivos) == 1
    conteudo = json.loads(arquivos[0].read_text(encoding="utf-8"))
    assert conteudo["text"] == "resultado"


def test_caching_provider_usage_total_conta_so_chamadas_reais(tmp_path: Path) -> None:
    fake = FakeProvider({"classifique": "resultado"})
    cache = CachingProvider(fake, cache_dir=tmp_path / "cache")

    cache.complete(prompt="classifique isto", model_alias="modelo-x")
    cache.complete(prompt="classifique isto", model_alias="modelo-x")  # cache hit

    esperado_input = len("classifique isto") // 4
    esperado_output = len("resultado") // 4
    assert cache.usage_total == {"input_tokens": esperado_input, "output_tokens": esperado_output}


def test_caching_provider_cria_cache_dir_se_nao_existir(tmp_path: Path) -> None:
    cache_dir = tmp_path / "nao_existe_ainda" / "cache"
    fake = FakeProvider({"classifique": "resultado"})
    CachingProvider(fake, cache_dir=cache_dir)
    assert cache_dir.is_dir()


def test_caching_provider_arquivo_corrompido_vira_miss_e_e_reparado(tmp_path: Path) -> None:
    fake = FakeProvider({"classifique": "resultado"})
    cache_dir = tmp_path / "cache"
    cache = CachingProvider(fake, cache_dir=cache_dir)

    cache.complete(prompt="classifique isto", model_alias="modelo-x")
    arquivos = list(cache_dir.glob("*.json"))
    assert len(arquivos) == 1
    arquivo = arquivos[0]

    # JSON inválido (ex.: crash no meio da escrita) deve virar cache miss
    arquivo.write_text("{lixo corrompido sem fechar", encoding="utf-8")
    usage_antes = dict(fake.usage_total)
    resp = cache.complete(prompt="classifique isto", model_alias="modelo-x")
    assert resp.text == "resultado"
    assert fake.usage_total != usage_antes  # inner foi chamado de novo
    conteudo = json.loads(arquivo.read_text(encoding="utf-8"))
    assert conteudo["text"] == "resultado"  # arquivo consertado

    # JSON válido mas com schema errado (ex.: LLMResponse mudou) também é miss
    arquivo.write_text('{"campo_que_nao_existe": 1}', encoding="utf-8")
    usage_antes = dict(fake.usage_total)
    resp = cache.complete(prompt="classifique isto", model_alias="modelo-x")
    assert resp.text == "resultado"
    assert fake.usage_total != usage_antes
    conteudo = json.loads(arquivo.read_text(encoding="utf-8"))
    assert conteudo["text"] == "resultado"


def test_caching_provider_temperatura_int_e_float_geram_mesma_chave(tmp_path: Path) -> None:
    fake = FakeProvider({"classifique": "resultado"})
    cache_dir = tmp_path / "cache"
    cache = CachingProvider(fake, cache_dir=cache_dir)

    cache.complete(prompt="classifique isto", model_alias="modelo-x", temperature=0)
    usage_apos_primeira = dict(fake.usage_total)
    cache.complete(prompt="classifique isto", model_alias="modelo-x", temperature=0.0)

    assert fake.usage_total == usage_apos_primeira  # segunda foi cache hit
    assert len(list(cache_dir.glob("*.json"))) == 1


# ---------- AnthropicProvider ----------


class _ClienteEspiao:
    """Dublê do cliente da Anthropic: captura os kwargs passados a messages.create."""

    def __init__(self) -> None:
        self.kwargs_recebidos: dict[str, Any] | None = None
        self.messages = self  # permite provider chamar client.messages.create(...)

    def create(self, **kwargs: Any) -> Any:
        self.kwargs_recebidos = kwargs
        return SimpleNamespace(
            content=[
                SimpleNamespace(type="thinking", thinking=""),
                SimpleNamespace(type="text", text="resposta "),
                SimpleNamespace(type="text", text="ok"),
            ],
            usage=SimpleNamespace(input_tokens=5, output_tokens=2),
        )


def test_anthropic_provider_alias_sem_env_var_levanta_llmconfigerror(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("LLM_MODEL_CLAUDE_SONNET", raising=False)
    provider = AnthropicProvider()
    with pytest.raises(LLMConfigError, match="LLM_MODEL_CLAUDE_SONNET"):
        provider.complete(prompt="oi", model_alias="claude-sonnet")


def test_anthropic_provider_nao_envia_temperature_e_desliga_thinking(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LLM_MODEL_MODELO_TESTE", "modelo-concreto-de-teste")
    espiao = _ClienteEspiao()
    provider = AnthropicProvider(client=espiao)  # type: ignore[arg-type]

    provider.complete(prompt="oi", model_alias="modelo-teste", temperature=0.7)

    kwargs = espiao.kwargs_recebidos
    assert kwargs is not None
    # Modelos atuais (Sonnet 5, Opus 4.7+) removeram sampling params: enviar
    # temperature retorna 400. O argumento fica na assinatura, mas nao vai pro fio.
    assert "temperature" not in kwargs
    # Sem thinking explicito, claude-sonnet-5 roda adaptive thinking por padrao
    # e o thinking consome max_tokens; este pipeline precisa de texto puro.
    assert kwargs["thinking"] == {"type": "disabled"}
    assert kwargs["model"] == "modelo-concreto-de-teste"


def test_anthropic_provider_concatena_so_blocos_de_texto(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LLM_MODEL_MODELO_TESTE", "modelo-concreto-de-teste")
    provider = AnthropicProvider(client=_ClienteEspiao())  # type: ignore[arg-type]

    resp = provider.complete(prompt="oi", model_alias="modelo-teste")

    # bloco thinking (mesmo vindo primeiro) e ignorado; blocos text concatenam
    assert resp.text == "resposta ok"
    assert resp.input_tokens == 5
    assert resp.output_tokens == 2
    assert provider.usage_total == {"input_tokens": 5, "output_tokens": 2}


# ---------- parse_json_block ----------


def test_parse_json_block_objeto_cru() -> None:
    assert parse_json_block('{"a": 1}') == {"a": 1}


def test_parse_json_block_bloco_com_fence() -> None:
    texto = 'Aqui está:\n```json\n{"a": 1, "b": [1, 2]}\n```\nObrigado.'
    assert parse_json_block(texto) == {"a": 1, "b": [1, 2]}


def test_parse_json_block_com_prosa_ao_redor() -> None:
    texto = (
        "O resultado da análise é o seguinte objeto: "
        '{"piece_type_id": "tipo_x"} conforme solicitado.'
    )
    assert parse_json_block(texto) == {"piece_type_id": "tipo_x"}


def test_parse_json_block_fence_dentro_de_string_nao_engana() -> None:
    # JSON cru cujo valor de string contém um fence: o objeto inteiro deve
    # vencer, não o conteúdo do fence embutido.
    texto = '{"md": "veja ```json {} ``` acima", "a": 1}'
    assert parse_json_block(texto) == {"md": "veja ```json {} ``` acima", "a": 1}


def test_parse_json_block_repara_virgula_pendurada() -> None:
    texto = '{"a": 1, "b": 2,}'
    assert parse_json_block(texto) == {"a": 1, "b": 2}


def test_parse_json_block_texto_sem_conserto_levanta_erro() -> None:
    with pytest.raises(LLMJsonError):
        parse_json_block("isto não é json de jeito nenhum, só prosa solta.")


# ---------- render_prompt ----------


def test_render_prompt_substitui_tokens() -> None:
    template = "Classifique: <<inicio_do_texto>>. Tipos: <<tipos_de_peca>>."
    resultado = render_prompt(
        template, inicio_do_texto="Excelentíssimo", tipos_de_peca="a: A\nb: B"
    )
    assert resultado == "Classifique: Excelentíssimo. Tipos: a: A\nb: B."
    assert "<<" not in resultado


def test_render_prompt_token_sobrando_levanta_erro() -> None:
    template = "Classifique: <<inicio_do_texto>>. Tipos: <<tipos_de_peca>>."
    with pytest.raises(PromptRenderError):
        render_prompt(template, inicio_do_texto="Excelentíssimo")


def test_render_prompt_kwarg_desconhecido_levanta_erro() -> None:
    template = "Classifique: <<inicio_do_texto>>."
    with pytest.raises(PromptRenderError):
        render_prompt(template, inicio_do_texto="Excelentíssimo", extra="nao existe no template")


# ---------- smoke real (não roda no CI) ----------


@pytest.mark.llm
@pytest.mark.skipif(
    not os.environ.get("ANTHROPIC_API_KEY") or not os.environ.get("LLM_MODEL_CLAUDE_SONNET"),
    reason="requer ANTHROPIC_API_KEY e LLM_MODEL_CLAUDE_SONNET",
)
def test_anthropic_provider_smoke_real() -> None:
    provider = AnthropicProvider()
    resp = provider.complete(
        prompt="Responda apenas com a palavra: ok", model_alias="claude-sonnet", max_tokens=50
    )
    assert resp.text.strip() != ""
    assert resp.input_tokens > 0
    assert resp.output_tokens > 0
