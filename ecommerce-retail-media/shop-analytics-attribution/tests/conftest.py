import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from shop_analytics import analysis  # noqa: E402
from shop_analytics.simulate import simulate  # noqa: E402
from shop_analytics.warehouse import dbt, load  # noqa: E402


@pytest.fixture(scope="session")
def shop():
    return simulate()


@pytest.fixture(scope="session")
def db(shop, tmp_path_factory):
    path = tmp_path_factory.mktemp("full") / "shop.duckdb"
    load(shop, path)
    dbt("build", db=path)
    return path


@pytest.fixture(scope="session")
def con(db):
    c = analysis.connect(db)
    yield c
    c.close()
