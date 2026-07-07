"""
Matcher em dois estágios entre teses extraídas pelo pipeline e teses do
gabarito de avaliação (ADR-003).

Estágio 1 (determinístico, sem custo): normaliza os títulos dos dois lados
(minúsculas, sem acento, sem pontuação, espaços colapsados) e aplica uma
tabela de aliases (`aliases.yaml`); títulos normalizados iguais casam.
A correspondência é 1:1 gulosa em ordem de índice: empates (duas extraídas
normalizando igual a um único item do gabarito) pareiam a primeira e
deixam o resto para o estágio 2.

Estágio 2 (judge via LLM, uma chamada por invocação quando sobra resíduo
dos dois lados): pede ao LLM um pareamento 1:1 estrito das listas
residuais, com justificativa por par. A resposta é validada estritamente
(índice fora de faixa, fora do resíduo ou reutilizado levanta erro): essas
validações protegem a métrica de avaliação, que depende do pareamento
estar correto.

Este módulo não importa nada do pipeline de ingestão: define seu próprio
tipo leve `ExtractedThesis`. O runner de medição (Tarefa 12) é responsável
por converter `TeseCandidata` do pipeline para `ExtractedThesis` antes de
chamar `match_theses`. Ver `.superpowers/sdd/interfaces.md`, seção
"Decisão da Tarefa 6".

O prompt do judge vive hard-coded neste módulo (não em `config/areas/`):
é ferramenta de avaliação do harness, não comportamento do produto.
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError

from ..llm import LLMJsonError, LLMProvider, parse_json_block, render_prompt
from .corpus import GabaritoTese


class MatcherError(Exception):
    """
    Erro do matcher de avaliação.

    Cobre dois casos: falha ao carregar `aliases.yaml` (arquivo ausente,
    YAML inválido, schema errado) e resposta do judge fora do contrato
    (índice fora de faixa, fora do resíduo ou reutilizado, violando a
    restrição 1:1).
    """


class ExtractedThesis(BaseModel):
    """
    Tese extraída pelo pipeline, na forma leve que o matcher consome.

    Definido aqui em vez de importado de `ingestion` de propósito: o
    evalharness não depende dos modelos internos do pipeline (ver docstring
    do módulo).
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    titulo: str
    fundamentos: list[str] = []


class MatchResult(BaseModel):
    """
    Resultado do pareamento entre teses extraídas e teses do gabarito.

    `origem` e `justificativas` usam chave string `"i:j"` (índice da
    extraída : índice do gabarito) em vez de tupla como chave de dict:
    tupla não é serializável como chave de JSON/pydantic.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    pares: list[tuple[int, int]]
    extraidas_sem_par: list[int]
    gabarito_sem_par: list[int]
    origem: dict[str, str]
    justificativas: dict[str, str]


# ---------------------------------------------------------------------------
# Estágio 1: normalização e aliases
# ---------------------------------------------------------------------------

_PONTUACAO_RE = re.compile(r"[^\w\s]", re.UNICODE)
_ESPACOS_RE = re.compile(r"\s+")


def _norm(texto: str) -> str:
    """
    Normaliza `texto` para comparação no estágio determinístico: minúsculas,
    remoção de acentos (decomposição NFD seguida de remoção das marcas de
    combinação), remoção de pontuação e colapso de espaços.
    """
    minusculo = texto.lower()
    decomposto = unicodedata.normalize("NFD", minusculo)
    sem_acento = "".join(ch for ch in decomposto if unicodedata.category(ch) != "Mn")
    sem_pontuacao = _PONTUACAO_RE.sub(" ", sem_acento)
    return _ESPACOS_RE.sub(" ", sem_pontuacao).strip()


class _AliasEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    canonico: str
    variantes: list[str] = []


def _default_aliases_path() -> Path:
    return Path(__file__).resolve().with_name("aliases.yaml")


def load_alias_map(path: Path | None = None) -> dict[str, str]:
    """
    Carrega a tabela de aliases e devolve um mapa forma normalizada da
    variante -> forma normalizada do nome canônico, usado pelo estágio 1.

    Sem `path`, resolve `evalharness/aliases.yaml` (empacotado junto deste
    módulo). Levanta `MatcherError` nomeando o arquivo se o YAML for
    inválido ou não seguir o schema esperado (chave `aliases` com lista de
    `{canonico, variantes}`).
    """
    aliases_path = path if path is not None else _default_aliases_path()
    if not aliases_path.is_file():
        raise MatcherError(f"arquivo de aliases não encontrado: {aliases_path}")

    try:
        with aliases_path.open("r", encoding="utf-8") as fp:
            dados = yaml.safe_load(fp)
    except yaml.YAMLError as exc:
        raise MatcherError(f"aliases.yaml inválido em {aliases_path}: {exc}") from exc

    if dados is None:
        return {}
    if not isinstance(dados, dict) or "aliases" not in dados:
        raise MatcherError(f"{aliases_path} precisa ser um mapeamento com a chave 'aliases'")

    entradas_data = dados["aliases"]
    if not isinstance(entradas_data, list):
        raise MatcherError(
            f"'aliases' em {aliases_path} precisa ser uma lista, veio "
            f"{type(entradas_data).__name__}"
        )

    try:
        entradas = [_AliasEntry.model_validate(item) for item in entradas_data]
    except ValidationError as exc:
        raise MatcherError(f"entrada de alias inválida em {aliases_path}:\n{exc}") from exc

    alias_map: dict[str, str] = {}
    for entrada in entradas:
        canon_norm = _norm(entrada.canonico)
        for variante in entrada.variantes:
            alias_map[_norm(variante)] = canon_norm
    return alias_map


def _norm_com_alias(texto: str, alias_map: dict[str, str]) -> str:
    normalizado = _norm(texto)
    return alias_map.get(normalizado, normalizado)


def _stage1_match(
    extraidas: list[ExtractedThesis],
    gabarito: list[GabaritoTese],
    alias_map: dict[str, str],
) -> tuple[list[tuple[int, int]], list[int], list[int]]:
    """
    Casamento 1:1 guloso em ordem de índice das extraídas. Empates (duas
    extraídas normalizando igual a um único item do gabarito) pareiam a
    primeira em ordem de índice; a(s) demais ficam sem par.
    """
    norm_extraidas = [_norm_com_alias(t.titulo, alias_map) for t in extraidas]
    norm_gabarito = [_norm_com_alias(g.nome, alias_map) for g in gabarito]

    pares: list[tuple[int, int]] = []
    gabarito_usado: set[int] = set()
    extraida_usada: set[int] = set()

    for i, norm_e in enumerate(norm_extraidas):
        for j, norm_g in enumerate(norm_gabarito):
            if j in gabarito_usado:
                continue
            if norm_e == norm_g:
                pares.append((i, j))
                gabarito_usado.add(j)
                extraida_usada.add(i)
                break

    extraidas_sem_par = [i for i in range(len(extraidas)) if i not in extraida_usada]
    gabarito_sem_par = [j for j in range(len(gabarito)) if j not in gabarito_usado]
    return pares, extraidas_sem_par, gabarito_sem_par


# ---------------------------------------------------------------------------
# Estágio 2: judge via LLM
# ---------------------------------------------------------------------------

_JUDGE_MAX_TOKENS = 2000

_JUDGE_PROMPT_TEMPLATE = """\
Você é um juiz jurídico avaliando se teses extraídas automaticamente de \
uma peça processual correspondem às teses de um gabarito de referência.

Teses extraídas (resíduo do estágio determinístico, cada linha no \
formato "índice: título (fundamentos: ...)"):
<<extraidas>>

Teses do gabarito (resíduo do estágio determinístico, cada linha no \
formato "índice: nome (fundamento_legal: ...)"):
<<gabarito>>

Tarefa: identifique pares (extraída, gabarito) que representam A MESMA \
tese jurídica -- o mesmo pedido ou fundamento jurídico central -- mesmo \
que redigidos de formas diferentes.

Regras estritas:
- Cada índice de extraída e cada índice de gabarito pode aparecer em NO \
MÁXIMO um par (correspondência 1:1). Nunca reutilize um índice.
- Se mais de uma tese extraída corresponder ao MESMO item do gabarito \
(por exemplo, teses fragmentadas em subitens de um mesmo dispositivo \
legal), escolha APENAS a que melhor representa o item (a mais completa \
ou central) e deixe as demais SEM par. O mesmo vale na direção oposta: \
se uma extraída corresponder a vários itens do gabarito, escolha apenas \
o melhor item. NUNCA repita um índice, de nenhum dos lados.
- Se não houver certeza de que duas teses são a mesma, NÃO as pareie. \
Prefira deixar teses sem par (falso negativo) a parear teses diferentes \
(falso positivo): a auditoria humana penaliza generosidade.
- Nem toda extraída precisa ter par, nem todo item do gabarito precisa \
ter par.
- Para cada par identificado, escreva uma justificativa de uma linha \
explicando por que são a mesma tese.

Responda apenas com um bloco JSON no formato exato:
{"pares": [{"extraida": <indice inteiro>, "gabarito": <indice inteiro>, \
"justificativa": "..."}]}

Se nenhum par for identificado, responda {"pares": []}.
"""


def _formata_extraidas_residuais(
    extraidas: list[ExtractedThesis], indices: list[int]
) -> str:
    linhas = []
    for i in indices:
        tese = extraidas[i]
        fundamentos = ", ".join(tese.fundamentos) if tese.fundamentos else "nenhum"
        linhas.append(f"{i}: {tese.titulo} (fundamentos: {fundamentos})")
    return "\n".join(linhas)


def _formata_gabarito_residual(gabarito: list[GabaritoTese], indices: list[int]) -> str:
    linhas = []
    for j in indices:
        tese = gabarito[j]
        fundamentos = ", ".join(tese.fundamento_legal) if tese.fundamento_legal else "nenhum"
        linhas.append(f"{j}: {tese.nome} (fundamento_legal: {fundamentos})")
    return "\n".join(linhas)


def _build_judge_prompt(
    extraidas: list[ExtractedThesis],
    gabarito: list[GabaritoTese],
    extraidas_sem_par: list[int],
    gabarito_sem_par: list[int],
) -> str:
    return render_prompt(
        _JUDGE_PROMPT_TEMPLATE,
        extraidas=_formata_extraidas_residuais(extraidas, extraidas_sem_par),
        gabarito=_formata_gabarito_residual(gabarito, gabarito_sem_par),
    )


def _parse_judge_response(
    text: str, extraidas_sem_par: list[int], gabarito_sem_par: list[int]
) -> list[tuple[int, int, str]]:
    try:
        parsed = parse_json_block(text)
    except LLMJsonError as exc:
        raise MatcherError(f"resposta do judge não é JSON válido: {exc}") from exc

    if not isinstance(parsed, dict) or "pares" not in parsed:
        raise MatcherError(
            f"resposta do judge não tem o formato esperado (chave 'pares'): {parsed!r}"
        )
    pares_data = parsed["pares"]
    if not isinstance(pares_data, list):
        raise MatcherError(f"'pares' na resposta do judge precisa ser uma lista: {parsed!r}")

    residuo_extraidas = set(extraidas_sem_par)
    residuo_gabarito = set(gabarito_sem_par)
    extraidas_usadas: set[int] = set()
    gabarito_usadas: set[int] = set()
    resultado: list[tuple[int, int, str]] = []

    for item in pares_data:
        if not isinstance(item, dict) or "extraida" not in item or "gabarito" not in item:
            raise MatcherError(
                f"par malformado na resposta do judge: {item!r}. resposta completa: {parsed!r}"
            )
        i = item["extraida"]
        j = item["gabarito"]
        justificativa = str(item.get("justificativa", ""))

        if isinstance(i, bool) or not isinstance(i, int) or i not in residuo_extraidas:
            raise MatcherError(
                f"judge devolveu índice de extraída inválido ou fora do resíduo: {item!r}. "
                f"resíduo válido: {sorted(residuo_extraidas)}. resposta completa: {parsed!r}"
            )
        if isinstance(j, bool) or not isinstance(j, int) or j not in residuo_gabarito:
            raise MatcherError(
                f"judge devolveu índice de gabarito inválido ou fora do resíduo: {item!r}. "
                f"resíduo válido: {sorted(residuo_gabarito)}. resposta completa: {parsed!r}"
            )
        if i in extraidas_usadas or j in gabarito_usadas:
            raise MatcherError(
                "judge reutilizou um índice já pareado (violação da restrição 1:1): "
                f"{item!r}. resposta completa: {parsed!r}"
            )

        extraidas_usadas.add(i)
        gabarito_usadas.add(j)
        resultado.append((i, j, justificativa))

    return resultado


# ---------------------------------------------------------------------------
# Entrada pública
# ---------------------------------------------------------------------------


def match_theses(
    extraidas: list[ExtractedThesis],
    gabarito: list[GabaritoTese],
    llm: LLMProvider,
    model_alias: str = "claude-sonnet",
) -> MatchResult:
    """
    Pareia teses extraídas contra o gabarito em dois estágios (ver docstring
    do módulo). Chama o LLM no máximo uma vez, e só quando sobra resíduo dos
    dois lados após o estágio determinístico.
    """
    alias_map = load_alias_map()
    pares_stage1, extraidas_sem_par, gabarito_sem_par = _stage1_match(
        extraidas, gabarito, alias_map
    )

    pares: list[tuple[int, int]] = list(pares_stage1)
    origem: dict[str, str] = {f"{i}:{j}": "deterministico" for i, j in pares_stage1}
    justificativas: dict[str, str] = {}

    if extraidas_sem_par and gabarito_sem_par:
        prompt = _build_judge_prompt(extraidas, gabarito, extraidas_sem_par, gabarito_sem_par)
        resposta = llm.complete(
            prompt=prompt,
            model_alias=model_alias,
            max_tokens=_JUDGE_MAX_TOKENS,
            temperature=0.0,
        )
        pares_judge = _parse_judge_response(resposta.text, extraidas_sem_par, gabarito_sem_par)

        extraidas_pareadas_judge = {i for i, _, _ in pares_judge}
        gabarito_pareados_judge = {j for _, j, _ in pares_judge}

        for i, j, justificativa in pares_judge:
            pares.append((i, j))
            origem[f"{i}:{j}"] = "judge"
            justificativas[f"{i}:{j}"] = justificativa

        extraidas_sem_par = [i for i in extraidas_sem_par if i not in extraidas_pareadas_judge]
        gabarito_sem_par = [j for j in gabarito_sem_par if j not in gabarito_pareados_judge]

    return MatchResult(
        pares=pares,
        extraidas_sem_par=extraidas_sem_par,
        gabarito_sem_par=gabarito_sem_par,
        origem=origem,
        justificativas=justificativas,
    )
