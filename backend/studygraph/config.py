"""Runtime settings, read from environment variables (see .env.example)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    notes_dir: Path = field(
        default_factory=lambda: Path(os.getenv("STUDYGRAPH_NOTES_DIR", REPO_ROOT / "data" / "notes"))
    )
    chunk_words: int = field(default_factory=lambda: int(os.getenv("STUDYGRAPH_CHUNK_WORDS", 120)))
    max_steps: int = field(default_factory=lambda: int(os.getenv("STUDYGRAPH_MAX_STEPS", 3)))
    questions_per_step: int = field(default_factory=lambda: int(os.getenv("STUDYGRAPH_QUESTIONS_PER_STEP", 2)))
    max_attempts: int = field(default_factory=lambda: int(os.getenv("STUDYGRAPH_MAX_ATTEMPTS", 3)))
    max_revisions: int = field(default_factory=lambda: int(os.getenv("STUDYGRAPH_MAX_REVISIONS", 2)))
    # Empty: keep sessions in memory. A file path: keep them in SQLite so they survive a restart.
    checkpoint_db: str = field(default_factory=lambda: os.getenv("STUDYGRAPH_CHECKPOINT_DB", ""))
    provider: str = field(default_factory=lambda: os.getenv("STUDYGRAPH_PROVIDER", "template"))
    model: str = field(default_factory=lambda: os.getenv("STUDYGRAPH_MODEL", "llama3.1:8b"))
    base_url: str = field(default_factory=lambda: os.getenv("STUDYGRAPH_BASE_URL", ""))
    api_key: str = field(default_factory=lambda: os.getenv("STUDYGRAPH_API_KEY", ""))
    timeout_s: float = field(default_factory=lambda: float(os.getenv("STUDYGRAPH_TIMEOUT_S", 60)))


def get_settings() -> Settings:
    return Settings()
