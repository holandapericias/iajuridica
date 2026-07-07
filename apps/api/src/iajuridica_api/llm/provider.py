from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict


class LLMResponse(BaseModel):
    """Resposta normalizada de qualquer provider de LLM."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    text: str
    input_tokens: int
    output_tokens: int


class LLMProvider(Protocol):
    """Contrato genérico de provider de LLM. Toda a stack de geração fala com
    isto, nunca com um SDK de provider específico diretamente."""

    def complete(
        self,
        *,
        prompt: str,
        model_alias: str,
        max_tokens: int = 4096,
        temperature: float = 0.0,
    ) -> LLMResponse: ...


class FakeProvider:
    """
    Provider de teste. Construído com um dicionário chave -> resposta; `complete`
    devolve o valor cuja chave aparece como substring do prompt recebido.

    Ambiguidade (nenhuma chave casa, ou mais de uma casa) levanta erro alto e
    claro: um teste que depende de uma correspondência única precisa quebrar
    ruidosamente, não escolher em silêncio.
    """

    def __init__(self, responses: dict[str, str]) -> None:
        self._responses = responses
        self.usage_total: dict[str, int] = {"input_tokens": 0, "output_tokens": 0}

    def complete(
        self,
        *,
        prompt: str,
        model_alias: str,
        max_tokens: int = 4096,
        temperature: float = 0.0,
    ) -> LLMResponse:
        casadas = [chave for chave in self._responses if chave in prompt]
        if len(casadas) == 0:
            raise AssertionError(
                "FakeProvider: nenhuma chave casou com o prompt. Chaves disponíveis: "
                f"{sorted(self._responses)}. Início do prompt: {prompt[:200]!r}"
            )
        if len(casadas) > 1:
            raise AssertionError(
                "FakeProvider: mais de uma chave casou com o prompt (ambiguidade): "
                f"{sorted(casadas)}. Início do prompt: {prompt[:200]!r}"
            )

        text = self._responses[casadas[0]]
        input_tokens = len(prompt) // 4
        output_tokens = len(text) // 4
        self.usage_total["input_tokens"] += input_tokens
        self.usage_total["output_tokens"] += output_tokens
        return LLMResponse(text=text, input_tokens=input_tokens, output_tokens=output_tokens)
