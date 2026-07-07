from __future__ import annotations

import json
import re
from typing import Any

from .errors import LLMJsonError

_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)
_TRAILING_COMMA_RE = re.compile(r",(\s*[}\]])")
_TAMANHO_TRECHO = 200


def _extrair_candidato(text: str) -> str:
    """
    Isola o trecho de `text` mais provável de conter JSON: o conteúdo de um
    bloco cercado por crase tripla (```json ... ```), se existir; senão, o
    trecho entre o primeiro '{' ou '[' e seu fechamento balanceado (ignorando
    chaves/colchetes dentro de strings).
    """
    fence_match = _FENCE_RE.search(text)
    if fence_match:
        return fence_match.group(1).strip()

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
    """
    candidato = _extrair_candidato(text)
    try:
        return json.loads(candidato)
    except json.JSONDecodeError:
        pass

    reparado = _reparar(candidato)
    try:
        return json.loads(reparado)
    except json.JSONDecodeError as exc:
        trecho = text[:_TAMANHO_TRECHO]
        raise LLMJsonError(
            f"não foi possível extrair JSON válido da resposta do LLM: {exc}. "
            f"Trecho (primeiros {_TAMANHO_TRECHO} caracteres): {trecho!r}"
        ) from exc
