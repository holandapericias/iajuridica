from __future__ import annotations

import re

from .errors import PromptRenderError

_TOKEN_RE = re.compile(r"<<([^<>]+)>>")


def render_prompt(template: str, **valores: str) -> str:
    """
    Substitui tokens `<<nome>>` em `template` pelos valores fornecidos.
    Replace simples em todo o template, sem tratamento especial de
    comentários (comentários de documentação nos prompts devem referenciar
    placeholders sem os delimitadores `<<>>`).

    Levanta `PromptRenderError` se:
    - um valor for passado para um token que não existe no template; ou
    - sobrar algum `<<...>>` não resolvido depois da substituição.
    """
    tokens_no_template = set(_TOKEN_RE.findall(template))

    valores_desconhecidos = set(valores) - tokens_no_template
    if valores_desconhecidos:
        raise PromptRenderError(
            "valor(es) fornecido(s) para token(s) que não existem no template: "
            f"{sorted(valores_desconhecidos)}"
        )

    resultado = template
    for nome, valor in valores.items():
        resultado = resultado.replace(f"<<{nome}>>", valor)

    tokens_restantes = set(_TOKEN_RE.findall(resultado))
    if tokens_restantes:
        raise PromptRenderError(
            f"token(s) não resolvido(s) restante(s) no prompt: {sorted(tokens_restantes)}"
        )

    return resultado
