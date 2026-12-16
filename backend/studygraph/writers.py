"""Question writers behind one interface, chosen by STUDYGRAPH_PROVIDER.

- "template": offline and deterministic. Turns definition sentences ("The median is the
  middle value...") into fill-in-the-blank questions. No model, no key (used in tests and CI).
- "ollama": a local model through Ollama's chat API, asked for JSON.
- "openai": any OpenAI-compatible chat endpoint, asked for JSON.

Writers only propose questions. The verifier decides which ones survive.
"""

from __future__ import annotations

import json
import re
from typing import Protocol

import httpx
from pydantic import ValidationError

from .config import Settings
from .ingest import Chunk
from .schemas import Question, StudyStep

DEFINITION = re.compile(
    r"^(?:(?:A|An|The)\s+)?(?P<term>[A-Za-z][A-Za-z' -]{2,45}?)\s+(?P<verb>is|are|means|states that)\s+(?P<rest>.+)$"
)


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


class QuestionWriter(Protocol):
    name: str

    def write(
        self, step: StudyStep, chunks: list[Chunk], n: int, exclude: set[str], feedback: str = ""
    ) -> list[Question]: ...


class TemplateWriter:
    """Fill-in-the-blank questions from definition sentences."""

    name = "template"

    def write(
        self, step: StudyStep, chunks: list[Chunk], n: int, exclude: set[str], feedback: str = ""
    ) -> list[Question]:  # a template cannot use feedback; it simply moves on to unseen sentences
        out: list[Question] = []
        for chunk in chunks:
            for sentence in split_sentences(chunk.text):
                match = DEFINITION.match(sentence)
                if not match:
                    continue
                term = match.group("term").strip()
                blanked = sentence.replace(term, "_____", 1)
                prompt = f"Fill in the blank: {blanked}"
                if prompt in exclude:
                    continue
                out.append(
                    Question(
                        step_id=step.step_id,
                        prompt=prompt,
                        answer=term,
                        source_chunk_id=chunk.chunk_id,
                        source_sentence=sentence,
                    )
                )
                if len(out) >= n:
                    return out
        return out


SYSTEM_PROMPT = """You write short-answer study questions from the notes you are given.
Return ONLY a JSON list. Each item has keys: "prompt", "answer", "source_sentence".
Rules: copy source_sentence word for word from the notes; the answer must appear in
source_sentence; the prompt must not contain the answer; answers are 1 to 5 words."""


class LLMWriter:
    """Shared logic for chat-model writers: build the prompt, parse JSON, validate with Pydantic."""

    name = "llm"

    def __init__(self, settings: Settings, client: httpx.Client | None = None) -> None:
        self.settings = settings
        self.client = client or httpx.Client(timeout=settings.timeout_s)

    def chat(self, system: str, user: str) -> str:  # pragma: no cover - overridden
        raise NotImplementedError

    def write(
        self, step: StudyStep, chunks: list[Chunk], n: int, exclude: set[str], feedback: str = ""
    ) -> list[Question]:
        notes = "\n\n".join(f"<{c.chunk_id}>\n{c.text}" for c in chunks)
        avoid = "\n".join(sorted(exclude)) or "(none)"
        note = f"Reviewer feedback to follow: {feedback}\n" if feedback else ""
        user = f"Topic: {step.title}\nWrite {n} questions.\n{note}Do not repeat these:\n{avoid}\n\nNotes:\n{notes}"
        raw = self.chat(SYSTEM_PROMPT, user)
        return parse_questions(raw, step, chunks)


def parse_questions(raw: str, step: StudyStep, chunks: list[Chunk]) -> list[Question]:
    """Parse a model's JSON reply into Questions; skip items that fail validation."""
    start, end = raw.find("["), raw.rfind("]")
    if start == -1 or end == -1:
        return []
    try:
        items = json.loads(raw[start : end + 1])
    except json.JSONDecodeError:
        return []
    out: list[Question] = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        sentence = str(item.get("source_sentence", ""))
        source = next((c for c in chunks if sentence and sentence in c.text), chunks[0] if chunks else None)
        try:
            out.append(
                Question(
                    step_id=step.step_id,
                    prompt=str(item.get("prompt", "")),
                    answer=str(item.get("answer", "")),
                    source_chunk_id=source.chunk_id if source else "",
                    source_sentence=sentence,
                    kind="short_answer",
                )
            )
        except ValidationError:
            continue
    return out


class OllamaWriter(LLMWriter):
    name = "ollama"

    def chat(self, system: str, user: str) -> str:
        url = (self.settings.base_url or "http://localhost:11434").rstrip("/") + "/api/chat"
        payload = {
            "model": self.settings.model,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        response = self.client.post(url, json=payload)
        response.raise_for_status()
        return response.json()["message"]["content"]


class OpenAICompatibleWriter(LLMWriter):
    name = "openai"

    def chat(self, system: str, user: str) -> str:
        if not self.settings.base_url:
            raise ValueError("STUDYGRAPH_BASE_URL is required for the openai provider")
        headers = {"Authorization": f"Bearer {self.settings.api_key}"} if self.settings.api_key else {}
        payload = {
            "model": self.settings.model,
            "temperature": 0,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        response = self.client.post(
            self.settings.base_url.rstrip("/") + "/chat/completions", json=payload, headers=headers
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]


def build_writer(settings: Settings, client: httpx.Client | None = None) -> QuestionWriter:
    provider = settings.provider.lower()
    if provider == "template":
        return TemplateWriter()
    if provider == "ollama":
        return OllamaWriter(settings, client)
    if provider == "openai":
        return OpenAICompatibleWriter(settings, client)
    raise ValueError(f"Unknown STUDYGRAPH_PROVIDER: {settings.provider!r}")
