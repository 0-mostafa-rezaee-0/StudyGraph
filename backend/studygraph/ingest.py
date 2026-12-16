"""Load Markdown/text files and split them into small, citable chunks.

Each chunk keeps its document title and section heading, so an answer can cite
"Plans and Billing > Refunds" instead of an opaque id.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

SKIP_FILES = {"readme.md"}


@dataclass(frozen=True)
class Chunk:
    chunk_id: str  # "<doc_id>#<n>"
    doc_id: str  # file name without extension
    title: str  # first "# " heading, or the file name
    section: str  # nearest "## " heading, or ""
    text: str


def _split_words(paragraph: str, max_words: int) -> list[str]:
    words = paragraph.split()
    return [" ".join(words[i : i + max_words]) for i in range(0, len(words), max_words)] or [""]


def chunk_document(doc_id: str, raw: str, max_words: int = 120) -> list[Chunk]:
    """Split one document by headings, then by paragraphs, then by word count."""
    title, section = doc_id, ""
    chunks: list[Chunk] = []
    buffer: list[str] = []

    def flush() -> None:
        text = " ".join(buffer).strip()
        buffer.clear()
        if not text:
            return
        for piece in _split_words(text, max_words):
            chunks.append(Chunk(f"{doc_id}#{len(chunks)}", doc_id, title, section, piece))

    for line in raw.splitlines():
        stripped = line.strip()
        if stripped.startswith("> "):  # front-matter style notes are not evidence
            continue
        heading = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if heading:
            flush()
            level, name = len(heading.group(1)), heading.group(2).strip()
            if level == 1:
                title, section = name, ""
            else:
                section = name
            continue
        if not stripped:
            flush()
            continue
        buffer.append(stripped)
    flush()
    return chunks


def load_corpus(corpus_dir: Path, max_words: int = 120) -> list[Chunk]:
    """Read every .md/.txt file in a folder (README files excluded)."""
    if not corpus_dir.is_dir():
        raise FileNotFoundError(f"Corpus folder not found: {corpus_dir}")
    chunks: list[Chunk] = []
    for path in sorted(corpus_dir.iterdir()):
        if path.suffix.lower() not in {".md", ".txt"} or path.name.lower() in SKIP_FILES:
            continue
        chunks.extend(chunk_document(path.stem, path.read_text(encoding="utf-8"), max_words))
    return chunks
