import re
from collections.abc import Iterator
from pathlib import Path

import pytest

from iajuridica_api.area_config import (
    AreaConfig,
    AreaConfigError,
    Authorship,
    ThesisComponent,
    load_area,
    load_area_by_slug,
)
from iajuridica_api.area_config.loader import clear_cache

# Ids acordados para as fontes de jurisprudência de trabalhista (Tarefa 2).
# Os 7 primeiros vieram da interface da Tarefa 1; os 2 últimos foram
# adicionados porque o gabarito sintético cita formatos reais que os 7 não
# cobrem ("IN 3/1993 TST" e "Enunciado 100 Anamatra").
JURISPRUDENCE_SOURCE_IDS_ESPERADOS = {
    "sumula_tst",
    "oj_sdi1",
    "sumula_stf",
    "tema_stf",
    "adi_adc_stf",
    "acordao_trt",
    "acordao_tst_rr",
    "instrucao_normativa_tst",
    "enunciado_anamatra",
}

# Exemplos reais retirados de tests/fixtures/ingestion/synthetic/gabaritos.json
# (campo jurisprudencia_citada) ou, quando o id não aparece nesse gabarito
# (acordao_trt), do corpo de uma peça sintética real do mesmo diretório.
EXEMPLO_REAL_POR_FONTE = {
    "sumula_tst": "Súmula 380 TST",
    "oj_sdi1": "OJ 415 SDI-1 TST",
    "sumula_stf": "SV 4 STF",
    "tema_stf": "Tema 1046 STF (ARE 1121633)",
    "adi_adc_stf": "ADI 5766 STF",
    "acordao_trt": "Acórdão TRT-7",
    "acordao_tst_rr": "RR-1072-72.2011.5.02.0384 SBDI-1 TST",
    "instrucao_normativa_tst": "IN 3/1993 TST",
    "enunciado_anamatra": "Enunciado 100 Anamatra",
}


@pytest.fixture
def _cache_limpo() -> Iterator[None]:
    # load_area_by_slug tem lru_cache; limpa antes e depois pra não vazar
    # estado entre testes (a chave do cache inclui areas_root=None).
    clear_cache()
    yield
    clear_cache()


def test_default_areas_root_resolve_pra_raiz_do_repo(_cache_limpo: None) -> None:
    """
    Sem `areas_root` explícito, load_area_by_slug precisa resolver
    config/areas na raiz do repositório. Regressão: _project_root() usava
    parents[4], que resolve pra apps/ e não pra raiz, e o default quebrava
    com 'diretório de área não encontrado'.
    """
    cfg = load_area_by_slug("trabalhista")
    assert cfg.slug == "trabalhista"


def test_carrega_trabalhista_real(real_areas_root: Path) -> None:
    """Critério de aceitação da Fase 0: carregar trabalhista sem erro."""
    cfg = load_area_by_slug("trabalhista", areas_root=real_areas_root)
    assert isinstance(cfg, AreaConfig)
    assert cfg.slug == "trabalhista"
    assert cfg.locale == "pt-BR"
    assert any(p.id == "autor" for p in cfg.parties)
    assert any(p.id == "reu" for p in cfg.parties)


def test_trabalhista_tem_peticao_inicial(real_areas_root: Path) -> None:
    cfg = load_area_by_slug("trabalhista", areas_root=real_areas_root)
    assert "peticao_inicial" in cfg.piece_types
    pi = cfg.piece_types["peticao_inicial"]

    # Os princípios da Fase 2 dependem disto: 'Do Direito' recebe fragmento e
    # 'Dos Pedidos' recebe pedido — é assim que o motor sabe onde injetar cada
    # componente de uma tese. Se alguém quebrar essa invariante por engano, o
    # teste apita.
    parts_by_id = {p.id: p for p in pi.fixed_parts}
    assert parts_by_id["do_direito"].thesis_component == ThesisComponent.FRAGMENTO_ARGUMENTATIVO
    assert parts_by_id["dos_pedidos"].thesis_component == ThesisComponent.PEDIDO
    for part_id in ("cabecalho", "qualificacao", "dos_fatos", "valor_da_causa", "provas", "fecho"):
        assert parts_by_id[part_id].receives_theses is False


def test_peticao_inicial_partes_acessorias_recebem_teses(real_areas_root: Path) -> None:
    """
    Diagnóstico da 1ª rodada de eval (R=0.359 em iniciais vs 0.851 em
    contestações): teses de pedido acessório (justiça gratuita, liquidação,
    juros e correção, honorários, exibição de documentos) vivem em seções
    próprias fora de 'Do direito' nas iniciais reais, e a extração só roda
    em partes com receives_theses. As duas partes novas cobrem o bloco
    pré-fatos e o bloco pós-mérito.
    """
    cfg = load_area_by_slug("trabalhista", areas_root=real_areas_root)
    parts_by_id = {p.id: p for p in cfg.piece_types["peticao_inicial"].fixed_parts}
    for part_id in ("requerimentos_preliminares", "requerimentos_acessorios"):
        assert part_id in parts_by_id, f"parte {part_id} ausente em peticao_inicial"
        assert parts_by_id[part_id].thesis_component == ThesisComponent.FRAGMENTO_ARGUMENTATIVO


def test_contestacao_parte_acessoria_recebe_teses(real_areas_root: Path) -> None:
    """
    Mesmo padrão estrutural das iniciais: no corpus, impugnação à justiça
    gratuita e honorários sucumbenciais vivem em seções próprias depois do
    mérito e antes dos pedidos, fora de 'Do mérito'.
    """
    cfg = load_area_by_slug("trabalhista", areas_root=real_areas_root)
    parts_by_id = {p.id: p for p in cfg.piece_types["contestacao"].fixed_parts}
    assert "requerimentos_acessorios" in parts_by_id
    assert (
        parts_by_id["requerimentos_acessorios"].thesis_component
        == ThesisComponent.FRAGMENTO_ARGUMENTATIVO
    )


def test_trabalhista_tem_quatro_piece_types(real_areas_root: Path) -> None:
    cfg = load_area_by_slug("trabalhista", areas_root=real_areas_root)
    assert set(cfg.piece_types) == {
        "peticao_inicial",
        "contestacao",
        "recurso_ordinario",
        "sentenca",
    }


def test_sentenca_e_de_autoria_do_juizo_e_nao_recebe_teses(real_areas_root: Path) -> None:
    cfg = load_area_by_slug("trabalhista", areas_root=real_areas_root)
    sentenca = cfg.piece_types["sentenca"]
    assert sentenca.authorship == Authorship.JUIZO
    assert sentenca.accepted_inputs == []
    assert all(part.receives_theses is False for part in sentenca.fixed_parts)


def test_contestacao_tem_partes_de_fragmento_e_um_pedido(real_areas_root: Path) -> None:
    cfg = load_area_by_slug("trabalhista", areas_root=real_areas_root)
    contestacao = cfg.piece_types["contestacao"]
    fragmento = ThesisComponent.FRAGMENTO_ARGUMENTATIVO
    fragmentos = [p for p in contestacao.fixed_parts if p.thesis_component == fragmento]
    pedidos = [p for p in contestacao.fixed_parts if p.thesis_component == ThesisComponent.PEDIDO]
    assert len(fragmentos) >= 2
    assert len(pedidos) == 1


def test_recurso_ordinario_tem_partes_de_fragmento_e_um_pedido(real_areas_root: Path) -> None:
    cfg = load_area_by_slug("trabalhista", areas_root=real_areas_root)
    recurso = cfg.piece_types["recurso_ordinario"]
    fragmento = ThesisComponent.FRAGMENTO_ARGUMENTATIVO
    fragmentos = [p for p in recurso.fixed_parts if p.thesis_component == fragmento]
    pedidos = [p for p in recurso.fixed_parts if p.thesis_component == ThesisComponent.PEDIDO]
    assert len(fragmentos) >= 2
    assert len(pedidos) == 1


def test_trabalhista_tem_fontes_de_jurisprudencia_esperadas(real_areas_root: Path) -> None:
    cfg = load_area_by_slug("trabalhista", areas_root=real_areas_root)
    ids = {fonte.id for fonte in cfg.jurisprudence_sources}
    assert ids == JURISPRUDENCE_SOURCE_IDS_ESPERADOS


@pytest.mark.parametrize("fonte_id", sorted(JURISPRUDENCE_SOURCE_IDS_ESPERADOS))
def test_padrao_da_fonte_de_jurisprudencia_casa_exemplo_real(
    real_areas_root: Path, fonte_id: str
) -> None:
    """
    Cada fonte precisa casar com pelo menos um exemplo real de citação
    encontrado em tests/fixtures/ingestion/synthetic/ (gabaritos.json ou o
    corpo de uma peça sintética), não só com um exemplo inventado.
    """
    cfg = load_area_by_slug("trabalhista", areas_root=real_areas_root)
    fonte = next(f for f in cfg.jurisprudence_sources if f.id == fonte_id)
    exemplo = EXEMPLO_REAL_POR_FONTE[fonte_id]
    assert any(re.search(pattern, exemplo) for pattern in fonte.patterns), (
        f"nenhum padrão de '{fonte_id}' casou com o exemplo real {exemplo!r}"
    )


def test_falha_com_mensagem_clara_quando_area_nao_existe(tmp_path: Path) -> None:
    with pytest.raises(AreaConfigError, match="não encontrado"):
        load_area(tmp_path / "inexistente")


def test_falha_com_mensagem_clara_quando_area_yaml_ausente(tmp_path: Path) -> None:
    (tmp_path / "trabalhista").mkdir()
    with pytest.raises(AreaConfigError, match="area.yaml"):
        load_area(tmp_path / "trabalhista")


def test_falha_com_mensagem_clara_quando_area_yaml_invalido(tmp_path: Path) -> None:
    area_dir = tmp_path / "trabalhista"
    area_dir.mkdir()
    (area_dir / "area.yaml").write_text(": isto não é yaml válido", encoding="utf-8")
    with pytest.raises(AreaConfigError, match="YAML inválido"):
        load_area(area_dir)


def test_falha_quando_campo_obrigatorio_ausente(tmp_path: Path) -> None:
    area_dir = tmp_path / "trabalhista"
    area_dir.mkdir()
    (area_dir / "area.yaml").write_text(
        # falta 'courts', 'generation', 'locale' etc.
        "id: trabalhista\nname: Trabalhista\nslug: trabalhista\n",
        encoding="utf-8",
    )
    with pytest.raises(AreaConfigError, match="area.yaml inválido"):
        load_area(area_dir)


def test_falha_quando_piece_type_duplicado(tmp_path: Path) -> None:
    area_dir = tmp_path / "trabalhista"
    (area_dir / "piece_types").mkdir(parents=True)
    (area_dir / "area.yaml").write_text(
        _area_yaml_minimo(),
        encoding="utf-8",
    )
    for name in ("a.yaml", "b.yaml"):
        (area_dir / "piece_types" / name).write_text(_piece_type_yaml_minimo("x"), encoding="utf-8")
    with pytest.raises(AreaConfigError, match="duplicado"):
        load_area(area_dir)


def test_falha_quando_piece_types_embutido_em_area_yaml(tmp_path: Path) -> None:
    area_dir = tmp_path / "trabalhista"
    area_dir.mkdir()
    (area_dir / "area.yaml").write_text(
        _area_yaml_minimo() + "\npiece_types: {}\n",
        encoding="utf-8",
    )
    with pytest.raises(AreaConfigError, match="piece_types"):
        load_area(area_dir)


def test_falha_quando_prompts_embutido_em_area_yaml(tmp_path: Path) -> None:
    area_dir = tmp_path / "x"
    area_dir.mkdir()
    (area_dir / "area.yaml").write_text(
        _area_yaml_minimo() + "\nprompts: {}\n",
        encoding="utf-8",
    )
    with pytest.raises(AreaConfigError, match="prompts"):
        load_area(area_dir)


def test_falha_quando_jurisprudence_sources_embutido_em_area_yaml(tmp_path: Path) -> None:
    area_dir = tmp_path / "x"
    area_dir.mkdir()
    (area_dir / "area.yaml").write_text(
        _area_yaml_minimo() + "\njurisprudence_sources: []\n",
        encoding="utf-8",
    )
    with pytest.raises(AreaConfigError, match="jurisprudence_sources"):
        load_area(area_dir)


def test_piece_type_authorship_default_advogado(real_areas_root: Path) -> None:
    cfg = load_area_by_slug("trabalhista", areas_root=real_areas_root)
    assert cfg.piece_types["peticao_inicial"].authorship == Authorship.ADVOGADO


def test_piece_type_authorship_carrega_do_yaml(tmp_path: Path) -> None:
    area_dir = tmp_path / "x"
    (area_dir / "piece_types").mkdir(parents=True)
    (area_dir / "area.yaml").write_text(_area_yaml_minimo(), encoding="utf-8")
    (area_dir / "piece_types" / "a.yaml").write_text(
        _piece_type_yaml_minimo("a") + "authorship: juizo\n", encoding="utf-8"
    )
    cfg = load_area(area_dir)
    assert cfg.piece_types["a"].authorship == Authorship.JUIZO


def test_carrega_prompts_do_diretorio(tmp_path: Path) -> None:
    area_dir = tmp_path / "x"
    area_dir.mkdir()
    (area_dir / "area.yaml").write_text(_area_yaml_minimo(), encoding="utf-8")
    (area_dir / "prompts").mkdir()
    (area_dir / "prompts" / "extract_theses.md").write_text("PROMPT", encoding="utf-8")
    cfg = load_area(area_dir)
    assert cfg.prompts["extract_theses"] == "PROMPT"


def test_sem_diretorio_prompts_da_dict_vazio(tmp_path: Path) -> None:
    area_dir = tmp_path / "x"
    area_dir.mkdir()
    (area_dir / "area.yaml").write_text(_area_yaml_minimo(), encoding="utf-8")
    cfg = load_area(area_dir)
    assert cfg.prompts == {}


def test_falha_quando_prompt_vazio(tmp_path: Path) -> None:
    area_dir = tmp_path / "x"
    area_dir.mkdir()
    (area_dir / "area.yaml").write_text(_area_yaml_minimo(), encoding="utf-8")
    (area_dir / "prompts").mkdir()
    (area_dir / "prompts" / "vazio.md").write_text("", encoding="utf-8")
    with pytest.raises(AreaConfigError, match="vazio.md"):
        load_area(area_dir)


def test_carrega_jurisprudence_sources(tmp_path: Path) -> None:
    area_dir = tmp_path / "x"
    area_dir.mkdir()
    (area_dir / "area.yaml").write_text(_area_yaml_minimo(), encoding="utf-8")
    (area_dir / "jurisprudence_sources.yaml").write_text(
        "sources:\n"
        "  - { id: fonte_sumular, label: Fonte Sumular,"
        " patterns: ['S[úu]mula\\s+n?\\.?[º°]?\\s*\\d+'] }\n",
        encoding="utf-8",
    )
    cfg = load_area(area_dir)
    assert cfg.jurisprudence_sources[0].id == "fonte_sumular"


def test_sem_jurisprudence_sources_yaml_da_lista_vazia(tmp_path: Path) -> None:
    area_dir = tmp_path / "x"
    area_dir.mkdir()
    (area_dir / "area.yaml").write_text(_area_yaml_minimo(), encoding="utf-8")
    cfg = load_area(area_dir)
    assert cfg.jurisprudence_sources == []


def test_falha_quando_jurisprudence_sources_sem_chave_sources(tmp_path: Path) -> None:
    area_dir = tmp_path / "x"
    area_dir.mkdir()
    (area_dir / "area.yaml").write_text(_area_yaml_minimo(), encoding="utf-8")
    (area_dir / "jurisprudence_sources.yaml").write_text(
        "- { id: fonte_sumular, label: Fonte Sumular, patterns: ['x'] }\n", encoding="utf-8"
    )
    with pytest.raises(AreaConfigError, match="jurisprudence_sources.yaml"):
        load_area(area_dir)


def test_falha_quando_jurisprudence_source_id_duplicado(tmp_path: Path) -> None:
    area_dir = tmp_path / "x"
    area_dir.mkdir()
    (area_dir / "area.yaml").write_text(_area_yaml_minimo(), encoding="utf-8")
    (area_dir / "jurisprudence_sources.yaml").write_text(
        "sources:\n"
        "  - { id: fonte_sumular, label: Fonte Sumular, patterns: ['a'] }\n"
        "  - { id: fonte_sumular, label: Fonte Sumular Duplicada, patterns: ['b'] }\n",
        encoding="utf-8",
    )
    with pytest.raises(AreaConfigError, match="duplicad"):
        load_area(area_dir)


def test_falha_quando_jurisprudence_source_regex_invalida(tmp_path: Path) -> None:
    area_dir = tmp_path / "x"
    area_dir.mkdir()
    (area_dir / "area.yaml").write_text(_area_yaml_minimo(), encoding="utf-8")
    (area_dir / "jurisprudence_sources.yaml").write_text(
        "sources:\n  - { id: fonte_sumular, label: Fonte Sumular, patterns: ['('] }\n",
        encoding="utf-8",
    )
    with pytest.raises(AreaConfigError, match="jurisprudence_sources.yaml"):
        load_area(area_dir)


# Prompts iniciais do pipeline de ingestão (Tarefa 3). Placeholders `<<token>>`
# conforme decisão da Tarefa 3 registrada em .superpowers/sdd/interfaces.md
# (não usamos str.format porque os prompts contêm exemplos JSON literais).
# `pair_pedidos` foi adicionado na Tarefa 9 (pareamento de pedido a tese
# dentro de extract_theses).
PROMPT_KEYS_ESPERADOS = {
    "classify_piece",
    "extract_piece_structure",
    "extract_theses",
    "extract_jurisprudence",
    "group_theses",
    "pair_pedidos",
}

PLACEHOLDERS_POR_PROMPT = {
    "classify_piece": ["<<tipos_de_peca>>", "<<inicio_do_texto>>"],
    "extract_piece_structure": ["<<partes_fixas>>", "<<texto>>"],
    "extract_theses": ["<<rotulo_da_parte>>", "<<texto_da_parte>>"],
    "extract_jurisprudence": ["<<fontes>>", "<<candidatos>>"],
    "group_theses": ["<<pares>>"],
    "pair_pedidos": ["<<titulos_das_teses>>", "<<texto_da_parte>>"],
}


def test_trabalhista_tem_os_seis_prompts_iniciais(real_areas_root: Path) -> None:
    cfg = load_area_by_slug("trabalhista", areas_root=real_areas_root)
    assert set(cfg.prompts) == PROMPT_KEYS_ESPERADOS
    for nome, conteudo in cfg.prompts.items():
        assert conteudo.strip() != "", f"prompt {nome} está vazio"


@pytest.mark.parametrize("prompt_nome", sorted(PLACEHOLDERS_POR_PROMPT))
def test_prompt_real_contem_seus_placeholders_esperados(
    real_areas_root: Path, prompt_nome: str
) -> None:
    cfg = load_area_by_slug("trabalhista", areas_root=real_areas_root)
    conteudo = cfg.prompts[prompt_nome]
    for placeholder in PLACEHOLDERS_POR_PROMPT[prompt_nome]:
        assert placeholder in conteudo, f"{prompt_nome} não contém {placeholder}"


@pytest.mark.parametrize("prompt_nome", sorted(PLACEHOLDERS_POR_PROMPT))
def test_prompt_real_contem_cada_placeholder_exatamente_uma_vez(
    real_areas_root: Path, prompt_nome: str
) -> None:
    """
    O render_prompt (interfaces.md) faz replace simples sobre o template
    inteiro. Um token repetido (ex.: citado num comentário de documentação)
    duplicaria o texto da peça na chamada ao LLM, inflando custo e contexto.
    Este teste pina a convenção: cada token aparece exatamente uma vez.
    """
    cfg = load_area_by_slug("trabalhista", areas_root=real_areas_root)
    conteudo = cfg.prompts[prompt_nome]
    for placeholder in PLACEHOLDERS_POR_PROMPT[prompt_nome]:
        ocorrencias = conteudo.count(placeholder)
        assert ocorrencias == 1, (
            f"{prompt_nome} contém {placeholder} {ocorrencias} vezes (esperado: 1)"
        )


def _area_yaml_minimo() -> str:
    return (
        "id: trabalhista\n"
        "name: Trabalhista\n"
        "slug: trabalhista\n"
        "locale: pt-BR\n"
        "parties:\n"
        "  - { id: autor, label_singular: A, label_plural: As }\n"
        "courts:\n"
        "  hierarchy: [Vara]\n"
        "generation:\n"
        "  default_compose_model: x\n"
        "  default_retrieval_model: y\n"
        "  extraction_model: z\n"
    )


def _piece_type_yaml_minimo(piece_type_id: str) -> str:
    return (
        f"id: {piece_type_id}\n"
        "label: X\n"
        "accepted_inputs: []\n"
        "fixed_parts:\n"
        "  - { id: cabecalho, label: Cabeçalho, receives_theses: false }\n"
    )
