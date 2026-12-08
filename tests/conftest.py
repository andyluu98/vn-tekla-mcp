import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from fake_tekla import FakeTekla  # noqa: E402

from vn_tekla_mcp import tekla_api  # noqa: E402


@pytest.fixture
def fake():
    """Swap the Tekla backend for the fake steel shed; restore afterwards."""
    backend = FakeTekla()
    tekla_api.set_backend(backend)
    yield backend
    tekla_api.set_backend(None)
