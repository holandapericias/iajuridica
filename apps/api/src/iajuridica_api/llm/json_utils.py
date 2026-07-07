from __future__ import annotations

import json
import re
from typing import Any

from .errors import LLMJsonError

_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)
_TRAILING_COMMA_RE = re.compile(r",(\s*[}\]])")
_TAMANHO_TRECHO = 200


def _varredura_balanceada(text: str) -> str:
    """
    Isola o trecho entre o primeiro '{' ou '[' de `text` e seu fechamento
    balanceado (ignorando chaves/colchetes dentro de strings).
    """
    start = None
    for i, ch in enumerate(text):
        if ch in "{[":
            start = i
            break
    if start is None:
        return text.strip()

    abre = text[start]
    fecha = "}" if abre == "{" else "]"
    profundidade = 0
    dentro_de_string = False
    escapando = False
    fim = None
    for i in range(start, len(text)):
        ch = text[i]
        if dentro_de_string:
            if escapando:
                escapando = False
            elif ch == "\\":
                escapando = True
            elif ch == '"':
                dentro_de_string = False
            continue
        if ch == '"':
            dentro_de_string = True
        elif ch == abre:
            profundidade += 1
        elif ch == fecha:
            profundidade -= 1
            if profundidade == 0:
                fim = i
                break
    if fim is None:
        return text[start:].strip()
    return text[start : fim + 1].strip()


def _reparar(candidato: str) -> str:
    """Única tentativa de reparo: remove vírgula pendurada antes de '}' ou ']'."""
    return _TRAILING_COMMA_RE.sub(r"\1", candidato)


def parse_json_block(text: str) -> Any:
    """
    Extrai o primeiro objeto ou array JSON de `text`. Lida com JSON cru, bloco
    dentro de fence ```json e prosa ao redor. Faz uma única tentativa de
    reparo (remoção de vírgula pendurada). Se mesmo assim não for JSON válido,
    levanta `LLMJsonError` com um trecho truncado do texto problemático. Não
    há nova consulta ao LLM aqui -- isso é política de quem chama.

    Ordem dos candidatos: (1) o texto inteiro como JSON cru -- assim JSON cru
    que contenha um fence dentro de um valor de string não é mutilado pelo
    regex de fence; (2) o conteúdo do primeiro fence; (3) a varredura
    balanceada a partir do primeiro '{' ou '['. Só depois de todos falharem
    vem a passada única de reparo sobre os mesmos candidatos.
    """
    candidatos = [text.strip()]
    fence_match = _FENCE_RE.search(text)
    if fence_match:
        candidatos.append(fence_match.group(1).strip())
    candidatos.append(_varredura_balanceada(text))

    ultimo_erro: json.JSONDecodeError | None = None
    for candidato in candidatos:
        try:
            return json.loads(candidato)
        except json.JSONDecodeError as exc:
            ultimo_erro = exc

    for candidato in candidatos:
        try:
            return json.loads(_reparar(candidato))
        except json.JSONDecodeError as exc:
            ultimo_erro = exc

    trecho = text[:_TAMANHO_TRECHO]
    raise LLMJsonError(
        f"não foi possível extrair JSON válido da resposta do LLM: {ultimo_erro}. "
        f"Trecho (primeiros {_TAMANHO_TRECHO} caracteres): {trecho!r}"
    ) from ultimo_erro
