from __future__ import annotations

import os
from typing import TYPE_CHECKING

import anthropic

from .errors import LLMConfigError
from .provider import LLMResponse

if TYPE_CHECKING:
    from .provider import LLMProvider


def _env_var_name(model_alias: str) -> str:
    return "LLM_MODEL_" + model_alias.upper().replace("-", "_")


class AnthropicProvider:
    """
    Provider real, via SDK oficial da Anthropic. `model_alias` nunca é um id
    de modelo concreto: é resolvido através da variável de ambiente
    `LLM_MODEL_<ALIAS_EM_MAIUSCULAS_COM_UNDERSCORE>` (ex.: alias
    "claude-sonnet" -> `LLM_MODEL_CLAUDE_SONNET`). Nenhum id de modelo é
    hardcoded como fallback: alias sem variável configurada é erro de
    configuração explícito, não escolha silenciosa de modelo.

    Nota sobre `temperature`: os modelos Claude atuais (Sonnet 5+, Opus 4.7+)
    removeram os sampling params; enviar temperature não-default retorna 400.
    O parâmetro continua na assinatura de `complete()` por compatibilidade de
    interface (o Protocol LLMProvider, o FakeProvider e a chave de cache do
    CachingProvider o usam), mas NÃO é repassado à API.

    A política de retry não é escopo deste provider (YAGNI): erros da API da
    Anthropic simplesmente propagam.
    """

    def __init__(self, *, client: anthropic.Anthropic | None = None) -> None:
        self._client = client
        self.usage_total: dict[str, int] = {"input_tokens": 0, "output_tokens": 0}

    def _resolve_model_id(self, model_alias: str) -> str:
        env_var = _env_var_name(model_alias)
        model_id = os.environ.get(env_var)
        if not model_id:
            raise LLMConfigError(
                f"variável de ambiente '{env_var}' não configurada para o alias de "
                f"modelo '{model_alias}'. Defina '{env_var}' com o id concreto do modelo "
                "antes de usar este alias."
            )
        return model_id

    def _get_client(self) -> anthropic.Anthropic:
        # Criado sob demanda (não no __init__) para que a resolução do alias
        # de modelo, que não depende de credenciais, possa falhar antes de
        # exigirmos ANTHROPIC_API_KEY.
        if self._client is None:
            self._client = anthropic.Anthropic()
        return self._client

    def complete(
        self,
        *,
        prompt: str,
        model_alias: str,
        max_tokens: int = 4096,
        temperature: float = 0.0,
    ) -> LLMResponse:
        model_id = self._resolve_model_id(model_alias)
        client = self._get_client()

        # temperature NAO é enviado: modelos atuais (Sonnet 5+, Opus 4.7+)
        # rejeitam sampling params com 400 (ver docstring da classe).
        #
        # thinking desligado explicitamente: no claude-sonnet-5, OMITIR o
        # parâmetro roda adaptive thinking por padrão, e max_tokens conta
        # thinking + texto, o que devoraria orçamentos apertados (ex.:
        # classificação com max_tokens=100). Este pipeline de extração
        # determinística precisa de saída JSON pura.
        # ATENÇÃO: {"type": "disabled"} é aceito em Sonnet 5 / Opus 4.7 / 4.8,
        # mas retorna 400 no claude-fable-5 (lá deve-se omitir o parâmetro).
        # Se algum alias apontar pra esse modelo, esta linha precisa mudar.
        message = client.messages.create(
            model=model_id,
            max_tokens=max_tokens,
            thinking={"type": "disabled"},
            messages=[{"role": "user", "content": prompt}],
        )

        partes_de_texto = [bloco.text for bloco in message.content if bloco.type == "text"]
        text = "".join(partes_de_texto)
        input_tokens = message.usage.input_tokens
        output_tokens = message.usage.output_tokens

        self.usage_total["input_tokens"] += input_tokens
        self.usage_total["output_tokens"] += output_tokens
        return LLMResponse(text=text, input_tokens=input_tokens, output_tokens=output_tokens)


if TYPE_CHECKING:
    # Verificação estática (mypy): AnthropicProvider satisfaz o Protocol LLMProvider.
    def _conformidade_com_protocolo(provider: AnthropicProvider) -> LLMProvider:
        return provider
