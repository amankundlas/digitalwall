import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import config  # noqa: E402


@pytest.fixture
def make_cfg(tmp_path):
    def make(text="", **env):
        f = tmp_path / "config.yaml"
        f.write_text(text or "demo: false\n")
        return config.load(f, {"DATA_DIR": str(tmp_path / "data"), **env})
    return make
