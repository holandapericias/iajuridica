from __future__ import annotations

import json
from pathlib import Path

import pytest

import iajuridica_api.evalharness.runner as runner_module
from iajuridica_api.area_config import load_area_by_slug as real_load_area_by_slug
from iajuridica_api.evalharness.corpus import CorpusError
from iajuridica_api.evalharness.runner import run_eval
from iajuridica_api.llm import FakeProvider

# Módulo genérico: nenhuma referência a qualquer área real do direito nem a
# literais da config real (ver AVISO PERMANENTE em .superpowers/sdd/interfaces.md).
# Área, tipos de peça e corpus são todos sintéticos, montados em tmp_path,
# só pra exercitar o runner de ponta a ponta sem chamar LLM de verdade.
# O mapeamento de vocabulário do gabarito pro id de tipo de peça
# (TIPO_GABARITO_PARA_PIECE_TYPE) é monkeypatched em cada teste porque o
# mapeamento real do módulo é específico do corpus real.

_TEMPLATE_CLASSIFICAR = (
    "MARCADOR_TAREFA_CLASSIFICAR\n"
    "Tipos de peca possiveis:\n<<tipos_de_peca>>\n\n"
    "Inicio do texto:\n<<inicio_do_texto>>\n"
)
_TEMPLATE_SEGMENTAR = (
    "MARCADOR_TAREFA_SEGMENTAR\n"
    "Partes fixas:\n<<partes_fixas>>\n\n"
    "Texto completo:\n<<texto>>\n"
)
_TEMPLATE_EXTRAIR_TESES = (
    "MARCADOR_TAREFA_EXTRAIR_TESES\n"
    "Rotulo da parte:\n<<rotulo_da_parte>>\n\n"
    "Texto da parte:\n<<texto_da_parte>>\n"
)
_TEMPLATE_PAREAR_PEDIDOS = (
    "MARCADOR_TAREFA_PAREAR_PEDIDOS\n"
    "Titulos das teses:\n<<titulos_das_teses>>\n\n"
    "Texto da parte:\n<<texto_da_parte>>\n"
)
_TEMPLATE_JURISPRUDENCIA = (
    "MARCADOR_TAREFA_JURISPRUDENCIA\nFontes:\n<<fontes>>\n\nCandidatos:\n<<candidatos>>\n"
)
_TEMPLATE_AGRUPAR = "MARCADOR_TAREFA_AGRUPAR\nPares:\n<<pares>>\n"


def _area_yaml() -> str:
    return (
        "id: sintetica\n"
        "name: Area Sintetica\n"
        "slug: sintetica\n"
        "locale: pt-BR\n"
        "parties:\n"
        "  - { id: parte_a, label_singular: Parte A, label_plural: Partes A }\n"
        "courts:\n"
        "  hierarchy: [Instancia Unica]\n"
        "generation:\n"
        "  default_compose_model: modelo-composicao\n"
        "  default_retrieval_model: modelo-retrieval\n"
        "  extraction_model: modelo-extracao\n"
    )


def _piece_type_advogado_yaml(piece_type_id: str) -> str:
    return (
        f"id: {piece_type_id}\n"
        f"label: Label {piece_type_id}\n"
        "authorship: advogado\n"
        "fixed_parts:\n"
        "  - { id: cabecalho, label: Cabecalho, receives_theses: false }\n"
        "  - { id: corpo, label: Corpo, receives_theses: true,"
        " thesis_component: fragmento_argumentativo }\n"
    )


def _piece_type_juizo_yaml(piece_type_id: str) -> str:
    return (
        f"id: {piece_type_id}\n"
        f"label: Label {piece_type_id}\n"
        "authorship: juizo\n"
        "fixed_parts:\n"
        "  - { id: cabecalho, label: Cabecalho, receives_theses: false }\n"
    )


def _build_area(areas_root: Path, *, id_a: str = "peca_a", id_j: str = "peca_juizo") -> None:
    area_dir = areas_root / "sintetica"
    (area_dir / "piece_types").mkdir(parents=True)
    (area_dir / "prompts").mkdir()

    (area_dir / "area.yaml").write_text(_area_yaml(), encoding="utf-8")
    (area_dir / "piece_types" / f"{id_a}.yaml").write_text(
        _piece_type_advogado_yaml(id_a), encoding="utf-8"
    )
    (area_dir / "piece_types" / f"{id_j}.yaml").write_text(
        _piece_type_juizo_yaml(id_j), encoding="utf-8"
    )

    prompts = {
        "classify_piece.md": _TEMPLATE_CLASSIFICAR,
        "extract_piece_structure.md": _TEMPLATE_SEGMENTAR,
        "extract_theses.md": _TEMPLATE_EXTRAIR_TESES,
        "pair_pedidos.md": _TEMPLATE_PAREAR_PEDIDOS,
        "extract_jurisprudence.md": _TEMPLATE_JURISPRUDENCIA,
        "group_theses.md": _TEMPLATE_AGRUPAR,
    }
    for filename, conteudo in prompts.items():
        (area_dir / "prompts" / filename).write_text(conteudo, encoding="utf-8")


def _peca_001(tipo_a: str) -> str:
    return (
        f'---\nid: "001"\ntipo: {tipo_a}\nqualidade_redacional: boa\n---\n\n'
        "CABECALHO PECA UM\n"
        "Texto do cabecalho da peca um.\n\n"
        "CORPO PECA UM\n"
        "Texto do corpo da peca um, tema principal um.\n"
    )


def _peca_002(tipo_a: str) -> str:
    return (
        f'---\nid: "002"\ntipo: {tipo_a}\nqualidade_redacional: ruim\n---\n\n'
        "CABECALHO PECA DOIS\n"
        "Texto do cabecalho da peca dois.\n\n"
        "CORPO PECA DOIS\n"
        "Texto do corpo da peca dois.\n"
    )


def _peca_003(tipo_j: str) -> str:
    return (
        f'---\nid: "003"\ntipo: {tipo_j}\nqualidade_redacional: boa\n---\n\n'
        "CABECALHO PECA TRES\n"
        "Texto da decisao do juizo peca tres.\n\n"
        "CORPO PECA TRES\n"
        "Texto que nao deveria virar tese de parte.\n"
    )


def _build_corpus(
    corpus_root: Path, *, tipo_a: str = "peca_a", tipo_j: str = "peca_juizo"
) -> None:
    corpus_root.mkdir(parents=True)
    (corpus_root / "001-peca.md").write_text(_peca_001(tipo_a), encoding="utf-8")
    (corpus_root / "002-peca.md").write_text(_peca_002(tipo_a), encoding="utf-8")
    (corpus_root / "003-peca.md").write_text(_peca_003(tipo_j), encoding="utf-8")

    gabaritos = {
        "001": {
            "tipo": tipo_a,
            "teses_esperadas": [
                {
                    "nome": "tese um da peca um",
                    "categoria": "categoria x",
                    "fundamento_legal": ["art 1 lei x"],
                },
                {
                    "nome": "tese gabarito diferente redigida",
                    "categoria": "categoria y",
                    "fundamento_legal": ["art 2 lei y"],
                },
            ],
        },
        "002": {
            "tipo": tipo_a,
            "teses_esperadas": [
                {
                    "nome": "tese fantasma nunca processada",
                    "categoria": "categoria z",
                    "fundamento_legal": ["art 3 lei z"],
                },
            ],
        },
        "003": {"tipo": tipo_j, "teses_esperadas": []},
    }
    (corpus_root / "gabaritos.json").write_text(json.dumps(gabaritos), encoding="utf-8")


def _fake_provider(
    *,
    id_a: str = "peca_a",
    id_j: str = "peca_juizo",
    overrides: dict[str, str] | None = None,
) -> FakeProvider:
    respostas = {
        # classificação: uma chave por peça (o prefixo do texto de cada peça
        # é único, e o literal "Inicio do texto:\n" só existe no template de
        # classificação).
        "Inicio do texto:\nCABECALHO PECA UM": f'{{"piece_type_id": "{id_a}"}}',
        "Inicio do texto:\nCABECALHO PECA DOIS": '{"piece_type_id": "tipo_fantasma"}',
        "Inicio do texto:\nCABECALHO PECA TRES": f'{{"piece_type_id": "{id_j}"}}',
        # segmentação: literal "Texto completo:\n" só existe no template de
        # segmentação (peça 002 nunca chega aqui, classificação falha antes).
        "Texto completo:\nCABECALHO PECA UM": (
            '{"segmentos": ['
            '{"fixed_part_id": "cabecalho", "marcador": "CABECALHO PECA UM"}, '
            '{"fixed_part_id": "corpo", "marcador": "CORPO PECA UM"}'
            "]}"
        ),
        "Texto completo:\nCABECALHO PECA TRES": (
            '{"segmentos": [{"fixed_part_id": "cabecalho", "marcador": "CABECALHO PECA TRES"}]}'
        ),
        # extração de teses: só a peça 001 chega aqui (peça 003 é de autoria
        # do juízo, extract_theses nunca chama o LLM pra ela).
        "Texto da parte:\nCORPO PECA UM": (
            '{"teses": ['
            '{"titulo": "tese um da peca um", "fragmento": "frag 1",'
            ' "fundamentos": ["art 1 lei x"]}, '
            '{"titulo": "tese extra diferente", "fragmento": "frag 2",'
            ' "fundamentos": ["art 2 lei y"]}'
            "]}"
        ),
        # judge do matcher (prompt hard-coded em matcher.py, não usa o
        # helper render_prompt da área): resolve o resíduo da peça 001.
        "Você é um juiz": (
            '{"pares": [{"extraida": 1, "gabarito": 1,'
            ' "justificativa": "mesma tese, redigida diferente"}]}'
        ),
    }
    if overrides is not None:
        respostas.update(overrides)
    return FakeProvider(respostas)


def _patch_ambiente(
    monkeypatch: pytest.MonkeyPatch,
    areas_root: Path,
    mapa_tipos: dict[str, str],
) -> None:
    monkeypatch.setattr(
        runner_module,
        "load_area_by_slug",
        lambda slug: real_load_area_by_slug(slug, areas_root=areas_root),
    )
    monkeypatch.setattr(runner_module, "TIPO_GABARITO_PARA_PIECE_TYPE", mapa_tipos)


@pytest.fixture
def _corpus_e_area(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    areas_root = tmp_path / "areas"
    corpus_root = tmp_path / "corpus"
    _build_area(areas_root)
    _build_corpus(corpus_root)
    _patch_ambiente(
        monkeypatch, areas_root, {"peca_a": "peca_a", "peca_juizo": "peca_juizo"}
    )
    return corpus_root


def test_run_eval_relatorio_bate_o_calculo_a_mao(_corpus_e_area: Path, tmp_path: Path) -> None:
    corpus_root = _corpus_e_area
    out_dir = tmp_path / "saida"
    fake = _fake_provider()

    report = run_eval(corpus_root=corpus_root, area_slug="sintetica", llm=fake, out_dir=out_dir)

    assert len(report.por_peca) == 3
    por_id = {p.piece_id: p for p in report.por_peca}

    # peça 001: classificação correta, 1 par determinístico + 1 par via
    # judge, sem falso positivo/negativo.
    p1 = por_id["001"]
    assert p1.tipo_predito == "peca_a"
    assert p1.classificacao_correta is True
    assert p1.erro is None
    assert p1.tp == 2
    assert p1.fp == 0
    assert p1.fn == 0
    assert p1.pares_deterministicos == 1
    assert p1.pares_judge == 1
    assert p1.precision == 1.0
    assert p1.recall == 1.0

    # peça 002: classificação devolve id desconhecido -> IngestionError ->
    # peça marcada com erro, não derruba o lote. Contabilidade honesta de
    # falha: tp=fp=0 (precisão neutra) e fn = n_gabarito (a peça tem 1 tese
    # no gabarito que o pipeline nunca chegou a processar; o recall cobra).
    p2 = por_id["002"]
    assert p2.tipo_predito is None
    assert p2.classificacao_correta is False
    assert p2.erro is not None
    assert p2.tp == 0
    assert p2.fp == 0
    assert p2.fn == 1
    assert p2.n_gabarito == 1
    assert p2.recall == 0.0

    # peça 003: peça de autoria do juízo, classificada corretamente, zero
    # teses extraídas (ADR-004).
    p3 = por_id["003"]
    assert p3.tipo_predito == "peca_juizo"
    assert p3.classificacao_correta is True
    assert p3.erro is None
    assert p3.n_extraidas == 0

    # classificação conta as 3 peças (inclusive a de autoria do juízo e a
    # que falhou); extração só conta as autorais (001 e 002).
    assert report.classificacao_total == 3
    assert report.classificacao_acertos == 2
    assert report.precision_global == 2 / 2  # soma tp=2, fp=0 (001 + 002)
    assert report.recall_global == 2 / 3  # soma tp=2, fn=1 (a falha da 002 custa recall)

    assert report.por_qualidade["boa"] == (1.0, 1.0)  # só a 001
    assert report.por_qualidade["ruim"] == (0.0, 0.0)  # só a 002, tp=fp=0, fn=1
    assert report.por_tipo == {"peca_a": (1.0, 2 / 3)}  # peca_juizo não entra

    # tokens do relatório precisam ser exatamente os que o fake acumulou.
    assert report.input_tokens == fake.usage_total["input_tokens"]
    assert report.output_tokens == fake.usage_total["output_tokens"]
    assert report.input_tokens > 0
    assert report.output_tokens > 0

    # o relatório JSON vai pro out_dir injetado, não pro path fixo do pacote.
    assert len(list(out_dir.glob("run-*.json"))) == 1


def test_run_eval_only_filtra_pecas(_corpus_e_area: Path, tmp_path: Path) -> None:
    corpus_root = _corpus_e_area
    fake = _fake_provider()

    report = run_eval(
        corpus_root=corpus_root,
        area_slug="sintetica",
        llm=fake,
        only={"001"},
        out_dir=tmp_path / "saida",
    )

    assert len(report.por_peca) == 1
    assert report.por_peca[0].piece_id == "001"
    assert report.classificacao_total == 1
    assert report.classificacao_acertos == 1


def test_run_eval_peca_com_erro_nao_derruba_o_lote(_corpus_e_area: Path, tmp_path: Path) -> None:
    # Regressão direta da Decisão C (robustez): mesmo com uma peça (002)
    # cuja classificação falha, o runner processa as outras duas até o fim.
    corpus_root = _corpus_e_area
    fake = _fake_provider()

    report = run_eval(
        corpus_root=corpus_root, area_slug="sintetica", llm=fake, out_dir=tmp_path / "saida"
    )

    ids_processados = {p.piece_id for p in report.por_peca}
    assert ids_processados == {"001", "002", "003"}


# ---------- mapeamento de vocabulário gabarito -> tipo de peça ----------


def test_run_eval_vocabularios_divergentes_passam_pelo_mapa(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # O gabarito usa um vocabulário curto ("x_curto"/"j_curto") e a config
    # usa ids completos ("x_completo"/"j_completo"). Tanto o acerto de
    # classificação quanto a exclusão ADR-004 da peça de juízo precisam
    # funcionar VIA MAPA, nunca por sorte de os nomes coincidirem.
    areas_root = tmp_path / "areas"
    corpus_root = tmp_path / "corpus"
    _build_area(areas_root, id_a="x_completo", id_j="j_completo")
    _build_corpus(corpus_root, tipo_a="x_curto", tipo_j="j_curto")
    _patch_ambiente(
        monkeypatch, areas_root, {"x_curto": "x_completo", "j_curto": "j_completo"}
    )
    fake = _fake_provider(
        id_a="x_completo",
        id_j="j_completo",
        overrides={
            # nesta variação a peça 002 também classifica certo, pra provar
            # o acerto de classificação via mapa em mais de uma peça autoral.
            "Inicio do texto:\nCABECALHO PECA DOIS": '{"piece_type_id": "x_completo"}',
            "Texto completo:\nCABECALHO PECA DOIS": (
                '{"segmentos": ['
                '{"fixed_part_id": "cabecalho", "marcador": "CABECALHO PECA DOIS"}, '
                '{"fixed_part_id": "corpo", "marcador": "CORPO PECA DOIS"}'
                "]}"
            ),
            "Texto da parte:\nCORPO PECA DOIS": (
                '{"teses": [{"titulo": "tese fantasma nunca processada",'
                ' "fragmento": "frag unico"}]}'
            ),
        },
    )

    report = run_eval(
        corpus_root=corpus_root, area_slug="sintetica", llm=fake, out_dir=tmp_path / "saida"
    )

    por_id = {p.piece_id: p for p in report.por_peca}
    # classificação correta VIA MAPA: predito "x_completo" bate com o tipo
    # de gabarito "x_curto" mapeado.
    assert por_id["001"].classificacao_correta is True
    assert por_id["001"].tipo_esperado == "x_completo"
    assert por_id["002"].classificacao_correta is True
    assert por_id["003"].classificacao_correta is True
    assert por_id["003"].tipo_esperado == "j_completo"
    assert report.classificacao_acertos == 3

    # exclusão ADR-004 VIA MAPA: "j_curto" mapeia pra "j_completo", cuja
    # autoria é juizo, então a peça 003 sai dos agregados de extração.
    assert "j_completo" not in report.por_tipo
    assert "j_curto" not in report.por_tipo
    assert set(report.por_tipo) == {"x_completo"}
    # 001: tp=2 fp=0 fn=0; 002: tp=1 fp=0 fn=0.
    assert report.precision_global == 3 / 3
    assert report.recall_global == 3 / 3


def test_run_eval_tipo_de_gabarito_sem_mapeamento_vira_erro_contido(
    _corpus_e_area: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    corpus_root = _corpus_e_area
    # mapa sem "peca_juizo": a peça 003 tem tipo de gabarito sem mapeamento,
    # que vira erro contido daquela peça (campo erro), nunca crash da run.
    monkeypatch.setattr(runner_module, "TIPO_GABARITO_PARA_PIECE_TYPE", {"peca_a": "peca_a"})
    fake = _fake_provider()

    report = run_eval(
        corpus_root=corpus_root, area_slug="sintetica", llm=fake, out_dir=tmp_path / "saida"
    )

    por_id = {p.piece_id: p for p in report.por_peca}
    p3 = por_id["003"]
    assert p3.erro is not None
    assert "peca_juizo" in p3.erro
    assert p3.classificacao_correta is False
    # a run continua: as outras duas peças foram processadas normalmente.
    assert por_id["001"].erro is None
    assert por_id["002"].erro is not None  # erro próprio da 002, não de mapeamento
    assert report.classificacao_total == 3


# ---------- sentença mal classificada (ADR-004, ponta a ponta) ----------


def test_run_eval_peca_juizo_mal_classificada_nao_muda_agregados(
    _corpus_e_area: Path, tmp_path: Path
) -> None:
    # A peça 003 (tipo esperado de autoria do juízo) é classificada ERRADO
    # como tipo autoral: segmentação e extração rodam de verdade e extraem
    # uma tese espúria. O erro aparece na classificação (1/3 de acerto) e
    # nas métricas da própria peça (fp=1), mas os agregados de extração não
    # mudam: a exclusão ADR-004 é pelo tipo ESPERADO, não pelo predito.
    corpus_root = _corpus_e_area
    fake = _fake_provider(
        overrides={
            "Inicio do texto:\nCABECALHO PECA TRES": '{"piece_type_id": "peca_a"}',
            "Texto completo:\nCABECALHO PECA TRES": (
                '{"segmentos": ['
                '{"fixed_part_id": "cabecalho", "marcador": "CABECALHO PECA TRES"}, '
                '{"fixed_part_id": "corpo", "marcador": "CORPO PECA TRES"}'
                "]}"
            ),
            "Texto da parte:\nCORPO PECA TRES": (
                '{"teses": [{"titulo": "tese espuria de exemplo", "fragmento": "frag x"}]}'
            ),
        }
    )

    report = run_eval(
        corpus_root=corpus_root, area_slug="sintetica", llm=fake, out_dir=tmp_path / "saida"
    )

    por_id = {p.piece_id: p for p in report.por_peca}
    p3 = por_id["003"]
    assert p3.tipo_predito == "peca_a"
    assert p3.classificacao_correta is False
    assert p3.erro is None
    assert p3.n_extraidas == 1
    assert p3.fp == 1  # a tese espúria não casa com o gabarito vazio

    # só a 001 acerta a classificação neste cenário (002 falha, 003 erra).
    assert report.classificacao_acertos == 1

    # agregados de extração idênticos ao cenário base: o fp=1 da peça 003
    # NÃO entra (tipo esperado peca_juizo, autoria juizo, fora do universo).
    assert report.precision_global == 2 / 2
    assert report.recall_global == 2 / 3
    assert report.por_tipo == {"peca_a": (1.0, 2 / 3)}


# ---------- consistência do corpus ----------


def test_run_eval_corpus_inconsistente_levanta_corpuserror(
    _corpus_e_area: Path, tmp_path: Path
) -> None:
    corpus_root = _corpus_e_area
    # peça extra sem gabarito correspondente: check_corpus_consistency deve
    # derrubar a run com CorpusError antes de qualquer chamada ao LLM.
    (corpus_root / "004-peca.md").write_text(
        '---\nid: "004"\ntipo: peca_a\nqualidade_redacional: boa\n---\n\nCorpo da peca quatro.\n',
        encoding="utf-8",
    )
    fake = FakeProvider({})

    with pytest.raises(CorpusError, match="004"):
        run_eval(
            corpus_root=corpus_root, area_slug="sintetica", llm=fake, out_dir=tmp_path / "saida"
        )
