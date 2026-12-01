import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from commex import generate as G, segment as S  # noqa: E402


@pytest.fixture(scope="session")
def data(tmp_path_factory):
    d = tmp_path_factory.mktemp("raw")
    G.write(d)
    return G.load(d) | {"truth": json.loads((d / "_truth.json").read_text())}


@pytest.fixture(scope="session")
def seg(data):
    return S.segment(data["hcp"])
