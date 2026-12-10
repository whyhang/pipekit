from pathlib import Path

import pytest

from pipekit.base import RunContext


@pytest.fixture
def ctx(tmp_path: Path) -> RunContext:
    return RunContext(base_dir=tmp_path)
