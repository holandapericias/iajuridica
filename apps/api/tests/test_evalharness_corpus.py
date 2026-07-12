from collections import Counter
from pathlib import Path

import pytest

from iajuridica_api.evalharness.corpus import (
    CorpusError,
    FixturePiece,
    GabaritoPeca,
    check_corpus_consistency,
    load_corpus,
    load_gabaritos,
)

IDS_ESPERADOS = {f"{i:03d}" for i in range(1, 26)}
ORFAS_ESPERADAS = {"012", "017"}
RUIM_ESPERADAS = {"006", "016", "019", "025"}
CONTAGEM_POR_TIPO_ESPERADA = {
    "inicial": 13,
    "contestacao": 7,
    "recurso_ordinario": 3,
    "sentenca": 2,
}


def test_carrega_25_pecas(real_synthetic_root: Path) -> None:
    pieces = load_corpus(real_synthetic_root)
    assert len(pieces) == 25
    assert all(isinstance(p, FixturePiece) for p in pieces)


def test_ids_das_pecas_sao_001_a_025(real_synthetic_root: Path) -> None:
    pieces = load_corpus(real_synthetic_root)
    assert {p.id for p in pieces} == IDS_ESPERADOS


def test_contagem_por_tipo(real_synthetic_root: Path) -> None:
    pieces = load_corpus(real_synthetic_root)
    contagem = Counter(p.tipo for p in pieces)
    assert dict(contagem) == CONTAGEM_POR_TIPO_ESPERADA


def test_pecas_orfas_sao_exatamente_012_e_017(real_synthetic_root: Path) -> None:
    pieces = load_corpus(real_synthetic_root)
    assert {p.id for p in pieces if p.orfa} == ORFAS_ESPERADAS
    assert all(p.orfa is False for p in pieces if p.id not in ORFAS_ESPERADAS)


def test_qualidade_ruim_e_exatamente_006_016_019_025(real_synthetic_root: Path) -> None:
    pieces = load_corpus(real_synthetic_root)
    assert {p.id for p in pieces if p.qualidade == "ruim"} == RUIM_ESPERADAS


def test_body_da_peca_001_nao_contem_frontmatter(real_synthetic_root: Path) -> None:
    pieces = load_corpus(real_synthetic_root)
    peca_001 = next(p for p in pieces if p.id == "001")
    assert not peca_001.body.startswith("---")
    assert 'id: "001"' not in peca_001.body.splitlines()


def test_root_padrao_tambem_encontra_o_corpus_real() -> None:
    # Sem argumento, load_corpus precisa resolver sozinho o caminho até
    # tests/fixtures/ingestion/synthetic/ na raiz do repositório.
    pieces = load_corpus()
    assert len(pieces) == 25


def test_gabarito_001_tem_10_teses(real_synthetic_root: Path) -> None:
    # 10 teses sob o critério do ADR-005 (individuação por pedido): juros e
    # correção saíram do gabarito por serem pedido implícito (art. 322 §1º CPC).
    gabaritos = load_gabaritos(real_synthetic_root / "gabaritos.json")
    assert len(gabaritos["001"].teses) == 10


def test_gabaritos_005_e_025_tem_teses_vazio_e_decisoes_brutas(real_synthetic_root: Path) -> None:
    gabaritos = load_gabaritos(real_synthetic_root / "gabaritos.json")
    for peca_id in ("005", "025"):
        gabarito = gabaritos[peca_id]
        assert gabarito.teses == []
        assert gabarito.decisoes_brutas
        assert len(gabarito.decisoes_brutas) > 0


def test_load_gabaritos_ignora_chave_meta(real_synthetic_root: Path) -> None:
    gabaritos = load_gabaritos(real_synthetic_root / "gabaritos.json")
    assert "_meta" not in gabaritos
    assert set(gabaritos) == IDS_ESPERADOS


def test_check_corpus_consistency_no_corpus_real_retorna_vazio(real_synthetic_root: Path) -> None:
    pieces = load_corpus(real_synthetic_root)
    gabaritos = load_gabaritos(real_synthetic_root / "gabaritos.json")
    assert check_corpus_consistency(pieces, gabaritos) == []


# --- caminhos de erro (fixtures sintéticas em tmp_path, não os fixtures reais) ---


def test_frontmatter_ausente_gera_corpuserror_nomeando_arquivo(tmp_path: Path) -> None:
    arquivo = tmp_path / "001-sem-frontmatter.md"
    arquivo.write_text("Isto não tem frontmatter nenhum.\n", encoding="utf-8")
    with pytest.raises(CorpusError, match="001-sem-frontmatter.md"):
        load_corpus(tmp_path)


def test_frontmatter_malformado_gera_corpuserror_nomeando_arquivo(tmp_path: Path) -> None:
    arquivo = tmp_path / "001-frontmatter-nao-fecha.md"
    arquivo.write_text(
        '---\nid: "001"\ntipo: inicial\n\nsem delimitador de fechamento\n', encoding="utf-8"
    )
    with pytest.raises(CorpusError, match="001-frontmatter-nao-fecha.md"):
        load_corpus(tmp_path)


def test_arquivos_desconhecidos_sao_ignorados(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("# não é peça\n", encoding="utf-8")
    (tmp_path / "notas.txt").write_text("não é markdown\n", encoding="utf-8")
    (tmp_path / "gabaritos.json").write_text("{}", encoding="utf-8")
    (tmp_path / "001-unica-peca-valida.md").write_text(
        '---\nid: "001"\ntipo: inicial\nqualidade_redacional: bom\n---\n\nCorpo da peça.\n',
        encoding="utf-8",
    )
    pieces = load_corpus(tmp_path)
    assert len(pieces) == 1
    assert pieces[0].id == "001"


def test_divisor_extra_dentro_do_corpo_nao_confunde_o_parser(tmp_path: Path) -> None:
    # Peças reais usam "---" como separador visual dentro do corpo (ex.: 001
    # real). O parser só deve considerar o primeiro par de delimitadores.
    (tmp_path / "001-com-separador-no-corpo.md").write_text(
        '---\nid: "001"\ntipo: inicial\nqualidade_redacional: bom\n---\n\n'
        "Cabeçalho do advogado\n\n---\n\nResto do corpo da peça.\n",
        encoding="utf-8",
    )
    pieces = load_corpus(tmp_path)
    assert len(pieces) == 1
    assert "Cabeçalho do advogado" in pieces[0].body
    assert "Resto do corpo da peça." in pieces[0].body


def test_gabarito_com_decisoes_esperadas_vira_gabaritopeca_com_teses_vazio(tmp_path: Path) -> None:
    import json

    gabaritos_path = tmp_path / "gabaritos.json"
    gabaritos_path.write_text(
        json.dumps(
            {
                "_meta": {"descricao": "x"},
                "001": {
                    "tipo": "sentenca",
                    "decisoes_esperadas": [
                        {"nome": "X", "decisao": "deferido", "valor_deferido": 100.0},
                    ],
                },
            }
        ),
        encoding="utf-8",
    )
    gabaritos = load_gabaritos(gabaritos_path)
    assert set(gabaritos) == {"001"}
    gabarito = gabaritos["001"]
    assert isinstance(gabarito, GabaritoPeca)
    assert gabarito.teses == []
    assert gabarito.decisoes_brutas == [
        {"nome": "X", "decisao": "deferido", "valor_deferido": 100.0}
    ]


def test_check_corpus_consistency_detecta_peca_sem_gabarito(tmp_path: Path) -> None:
    import json

    (tmp_path / "001-peca.md").write_text(
        '---\nid: "001"\ntipo: inicial\nqualidade_redacional: bom\n---\n\nCorpo.\n',
        encoding="utf-8",
    )
    gabaritos_path = tmp_path / "gabaritos.json"
    gabaritos_path.write_text(json.dumps({"_meta": {}}), encoding="utf-8")

    pieces = load_corpus(tmp_path)
    gabaritos = load_gabaritos(gabaritos_path)
    divergencias = check_corpus_consistency(pieces, gabaritos)
    assert len(divergencias) == 1
    assert "001" in divergencias[0]
