import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture
def fresh_db(monkeypatch, tmp_path):
    """Base SQLite isolée par test.

    Override l'URL dans les settings + vide le cache d'engine pour forcer
    la création d'une nouvelle base temporaire, puis applique le schéma.
    """
    from config import settings as settings_mod
    from core import db as db_mod

    db_file = tmp_path / "test.db"
    cfg = settings_mod.get_settings()
    monkeypatch.setattr(cfg.database, "url", f"sqlite:///{db_file}")
    db_mod.reset_engine_cache()
    db_mod.init_db()
    yield db_mod
    db_mod.reset_engine_cache()


@pytest.fixture(autouse=True)
def _cleanup_tmp_scripts():
    """Supprime les fichiers `_test_*` créés dans tmp_scripts/ par les tests."""
    yield
    tmp = ROOT / "tmp_scripts"
    if tmp.exists():
        for f in tmp.glob("_test_*"):
            f.unlink(missing_ok=True)
