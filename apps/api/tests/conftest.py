from pathlib import Path

import pytest


@pytest.fixture
def repo_root() -> Path:
    # apps/api/tests/conftest.py -> subir 3 níveis até a raiz do repo
    return Path(__file__).resolve().parents[3]


@pytest.fixture
def real_areas_root(repo_root: Path) -> Path:
    return repo_root / "config" / "areas"


@pytest.fixture
def real_synthetic_root(repo_root: Path) -> Path:
    return repo_root / "tests" / "fixtures" / "ingestion" / "synthetic"
