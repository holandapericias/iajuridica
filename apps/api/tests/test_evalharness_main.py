from __future__ import annotations

import pytest

import iajuridica_api.evalharness.__main__ as cli_module
from iajuridica_api.evalharness.__main__ import main

# Smoke test da CLI: não roda o pipeline de verdade, só verifica que o
# argparse repassa os argumentos certos pra run_eval. run_eval é
# monkeypatched pra uma gravação em vez de chamado de verdade.


class _RunEvalGravado:
    def __init__(self) -> None:
        self.chamadas: list[dict[str, object]] = []

    def __call__(self, **kwargs: object) -> object:
        self.chamadas.append(kwargs)
        return object()


def test_cli_run_sem_flags(monkeypatch: pytest.MonkeyPatch) -> None:
    gravado = _RunEvalGravado()
    monkeypatch.setattr(cli_module, "run_eval", gravado)

    codigo = main(["run"])

    assert codigo == 0
    assert len(gravado.chamadas) == 1
    assert gravado.chamadas[0]["only"] is None
    assert gravado.chamadas[0]["no_cache"] is False


def test_cli_run_com_only_e_no_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    gravado = _RunEvalGravado()
    monkeypatch.setattr(cli_module, "run_eval", gravado)

    codigo = main(["run", "--only", "001,002", "--no-cache"])

    assert codigo == 0
    assert gravado.chamadas[0]["only"] == {"001", "002"}
    assert gravado.chamadas[0]["no_cache"] is True


def test_cli_sem_subcomando_levanta_erro_de_argumento() -> None:
    with pytest.raises(SystemExit):
        main([])
