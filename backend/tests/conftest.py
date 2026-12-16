import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from studygraph.config import Settings  # noqa: E402
from studygraph.ingest import load_corpus  # noqa: E402


@pytest.fixture(scope="session")
def settings() -> Settings:
    return Settings(provider="template")


@pytest.fixture(scope="session")
def chunks(settings):
    return load_corpus(settings.notes_dir, settings.chunk_words)
