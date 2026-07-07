from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .provider import LLMProvider, LLMResponse


class CachingProvider:
    """
    Envolve outro `LLMProvider` com um cache em disco (um arquivo JSON por
    chave). A chave é o sha256 de um JSON canônico de
    `{model_alias, prompt, max_tokens, temperature}`. Em um acerto de cache o
    inner não é chamado; em uma falta, o inner é chamado e a resposta é
    persistida.

    `usage_total` conta só chamadas reais ao inner: acerto de cache soma zero
    a `usage_total` -- essa é a razão de existir do cache no relatório de
    custo.
    """

    def __init__(self, inner: LLMProvider, cache_dir: Path) -> None:
        self._inner = inner
        self._cache_dir = cache_dir
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        self.usage_total: dict[str, int] = {"input_tokens": 0, "output_tokens": 0}

    def _cache_key(
        self, *, model_alias: str, prompt: str, max_tokens: int, temperature: float
    ) -> str:
        canonico = json.dumps(
            {
                "model_alias": model_alias,
                "prompt": prompt,
                "max_tokens": max_tokens,
                "temperature": temperature,
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(canonico.encode("utf-8")).hexdigest()

    def _cache_path(self, key: str) -> Path:
        return self._cache_dir / f"{key}.json"

    def complete(
        self,
        *,
        prompt: str,
        model_alias: str,
        max_tokens: int = 4096,
        temperature: float = 0.0,
    ) -> LLMResponse:
        key = self._cache_key(
            model_alias=model_alias,
            prompt=prompt,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        path = self._cache_path(key)
        if path.is_file():
            dados = json.loads(path.read_text(encoding="utf-8"))
            return LLMResponse.model_validate(dados)

        resposta = self._inner.complete(
            prompt=prompt,
            model_alias=model_alias,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        path.write_text(resposta.model_dump_json(), encoding="utf-8")
        self.usage_total["input_tokens"] += resposta.input_tokens
        self.usage_total["output_tokens"] += resposta.output_tokens
        return resposta
