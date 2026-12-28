import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from hypothesis import settings as hypothesis_settings

from app.main import create_app

sys.path.insert(0, str(Path(__file__).parent / "golden"))


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--update-golden", action="store_true", default=False)
    parser.addoption("--perf", action="store_true", default=False)


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "perf: performance tests (run with --perf)")
    hypothesis_settings.register_profile("ci_pr", max_examples=25, deadline=None)
    _profile = os.environ.get("HYPOTHESIS_PROFILE", "").strip()
    if _profile and _profile != "default":
        hypothesis_settings.load_profile(_profile)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("--perf"):
        return
    skip = pytest.mark.skip(reason="perf tests need --perf")
    for item in items:
        if "perf" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())
