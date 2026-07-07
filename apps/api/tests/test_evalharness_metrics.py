from __future__ import annotations

from iajuridica_api.evalharness.metrics import PieceMetrics, RunReport, compute_report

# Módulo genérico: nenhuma referência a qualquer área real do direito. Tipos
# de peça e literais jurídicos são todos inventados, só pra exercitar a
# agregação de métricas.


def _peca(
    piece_id: str,
    tipo_esperado: str,
    *,
    tp: int,
    fp: int,
    fn: int,
    qualidade: str = "boa",
    classificacao_correta: bool = True,
    tipo_predito: str | None = None,
    erro: str | None = None,
) -> PieceMetrics:
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    return PieceMetrics(
        piece_id=piece_id,
        tipo_esperado=tipo_esperado,
        tipo_predito=tipo_predito if tipo_predito is not None else tipo_esperado,
        classificacao_correta=classificacao_correta,
        n_extraidas=tp + fp,
        n_gabarito=tp + fn,
        tp=tp,
        fp=fp,
        fn=fn,
        precision=precision,
        recall=recall,
        erro=erro,
    )


# Cenário de referência reaproveitado em vários testes: 3 peças autorais
# (nenhuma de autoria do juízo), cada uma com tp/fp/fn escolhidos a dedo
# pra dar frações exatas e distintas por qualidade e por tipo.
_P1 = _peca("p1", "tipo_a", tp=3, fp=1, fn=1, qualidade="boa")
_P2 = _peca("p2", "tipo_a", tp=1, fp=1, fn=3, qualidade="ruim", classificacao_correta=False)
_P3 = _peca("p3", "tipo_b", tp=2, fp=0, fn=0, qualidade="boa")

_QUALIDADES = {"p1": "boa", "p2": "ruim", "p3": "boa"}
_AUTHORSHIP = {"tipo_a": "advogado", "tipo_b": "advogado"}


def test_micro_average_global_bate_a_mao() -> None:
    report = compute_report([_P1, _P2, _P3], _QUALIDADES, _AUTHORSHIP, 1000, 2000)

    assert isinstance(report, RunReport)
    # soma tp=6, fp=2, fn=4
    assert report.precision_global == 6 / 8
    assert report.recall_global == 6 / 10


def test_por_qualidade_bate_a_mao() -> None:
    report = compute_report([_P1, _P2, _P3], _QUALIDADES, _AUTHORSHIP, 0, 0)

    # "boa" = p1 + p3: tp=5, fp=1, fn=1
    assert report.por_qualidade["boa"] == (5 / 6, 5 / 6)
    # "ruim" = p2: tp=1, fp=1, fn=3
    assert report.por_qualidade["ruim"] == (1 / 2, 1 / 4)


def test_por_tipo_bate_a_mao() -> None:
    report = compute_report([_P1, _P2, _P3], _QUALIDADES, _AUTHORSHIP, 0, 0)

    # "tipo_a" = p1 + p2: tp=4, fp=2, fn=4
    assert report.por_tipo["tipo_a"] == (4 / 6, 4 / 8)
    # "tipo_b" = p3: tp=2, fp=0, fn=0
    assert report.por_tipo["tipo_b"] == (2 / 2, 2 / 2)


def test_classificacao_conta_todas_as_pecas() -> None:
    report = compute_report([_P1, _P2, _P3], _QUALIDADES, _AUTHORSHIP, 0, 0)

    assert report.classificacao_total == 3
    assert report.classificacao_acertos == 2  # só p2 tem classificacao_correta=False


def test_tokens_passam_direto_pro_report() -> None:
    report = compute_report([_P1, _P2, _P3], _QUALIDADES, _AUTHORSHIP, 12345, 6789)

    assert report.input_tokens == 12345
    assert report.output_tokens == 6789


def test_por_peca_preserva_a_lista_recebida() -> None:
    report = compute_report([_P1, _P2, _P3], _QUALIDADES, _AUTHORSHIP, 0, 0)

    assert report.por_peca == [_P1, _P2, _P3]


# ---------- ADR-004: peça de autoria do juízo sai dos agregados de extração ----------


def test_peca_juizo_nao_muda_nenhum_agregado_de_extracao() -> None:
    # p4 tem tp/fp/fn propositalmente grandes e não-zero: se o filtro do
    # ADR-004 falhar (juízo entrando no denominador), os agregados abaixo
    # mudariam de forma óbvia. O teste prova que eles NÃO mudam.
    p4_juizo = _peca("p4", "tipo_juizo", tp=99, fp=99, fn=99, qualidade="boa")
    qualidades_com_juizo = {**_QUALIDADES, "p4": "boa"}
    authorship_com_juizo = {**_AUTHORSHIP, "tipo_juizo": "juizo"}

    report_sem_juizo = compute_report([_P1, _P2, _P3], _QUALIDADES, _AUTHORSHIP, 0, 0)
    report_com_juizo = compute_report(
        [_P1, _P2, _P3, p4_juizo], qualidades_com_juizo, authorship_com_juizo, 0, 0
    )

    assert report_com_juizo.precision_global == report_sem_juizo.precision_global
    assert report_com_juizo.recall_global == report_sem_juizo.recall_global
    assert report_com_juizo.por_qualidade == report_sem_juizo.por_qualidade
    assert report_com_juizo.por_tipo == report_sem_juizo.por_tipo
    assert "tipo_juizo" not in report_com_juizo.por_tipo


def test_peca_juizo_conta_na_classificacao() -> None:
    # A peça de juízo NÃO entra nos agregados de extração, mas conta em
    # classificacao_acertos / classificacao_total (ADR-004: ela ainda passa
    # pelo classificador, só não gera tese).
    p4_juizo = _peca("p4", "tipo_juizo", tp=99, fp=99, fn=99, qualidade="boa")
    qualidades_com_juizo = {**_QUALIDADES, "p4": "boa"}
    authorship_com_juizo = {**_AUTHORSHIP, "tipo_juizo": "juizo"}

    report_sem_juizo = compute_report([_P1, _P2, _P3], _QUALIDADES, _AUTHORSHIP, 0, 0)
    report_com_juizo = compute_report(
        [_P1, _P2, _P3, p4_juizo], qualidades_com_juizo, authorship_com_juizo, 0, 0
    )

    assert report_com_juizo.classificacao_total == report_sem_juizo.classificacao_total + 1
    assert report_com_juizo.classificacao_acertos == report_sem_juizo.classificacao_acertos + 1


# ---------- casos de borda ----------


def test_lista_vazia_nao_divide_por_zero() -> None:
    report = compute_report([], {}, {}, 0, 0)

    assert report.por_peca == []
    assert report.classificacao_total == 0
    assert report.classificacao_acertos == 0
    assert report.precision_global == 0.0
    assert report.recall_global == 0.0
    assert report.por_qualidade == {}
    assert report.por_tipo == {}
