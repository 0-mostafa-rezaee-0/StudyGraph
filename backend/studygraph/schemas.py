"""Structured outputs: every node reads and writes these Pydantic models, never free text."""

from __future__ import annotations

from pydantic import BaseModel, Field


class StudyStep(BaseModel):
    """One step of the study plan: a section of the notes to learn."""

    step_id: int
    title: str = Field(description="Section heading, e.g. 'Measures of spread'")
    doc_title: str
    chunk_ids: list[str] = Field(default_factory=list)


class Question(BaseModel):
    """A short-answer question tied to the exact sentence that answers it."""

    step_id: int
    prompt: str = Field(min_length=10)
    answer: str = Field(min_length=1)
    source_chunk_id: str
    source_sentence: str
    kind: str = "fill_in_the_blank"


class Verdict(BaseModel):
    """The verifier's judgement on one question, with the reason when it fails."""

    ok: bool
    reason: str = ""


class CheckedQuestion(Question):
    verdict: Verdict
