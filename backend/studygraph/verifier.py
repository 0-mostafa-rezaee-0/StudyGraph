"""The self-check step: rules every question must pass before a human sees it.

The checks are deliberately simple and explainable. Each failure carries a reason,
which is shown in the review screen and written to the trace.
"""

from __future__ import annotations

import re

from .ingest import Chunk
from .schemas import Question, Verdict

NUMBER_WORDS = {"one", "two", "three", "four", "five", "several", "many", "some", "any", "all"}
MAX_ANSWER_WORDS = 5


def verify(question: Question, chunks_by_id: dict[str, Chunk], step_chunk_ids: set[str], seen_prompts: set[str]) -> Verdict:
    answer = question.answer.strip()
    words = answer.split()
    chunk = chunks_by_id.get(question.source_chunk_id)

    if chunk is None or question.source_chunk_id not in step_chunk_ids:
        return Verdict(ok=False, reason="source is not part of this study step")
    if question.source_sentence not in chunk.text:
        return Verdict(ok=False, reason="source sentence is not in the notes (possible hallucination)")
    if answer.lower() not in question.source_sentence.lower():
        return Verdict(ok=False, reason="answer is not supported by the source sentence")
    if re.search(re.escape(answer), question.prompt, re.IGNORECASE):
        return Verdict(ok=False, reason="prompt gives away the answer")
    if len(words) > MAX_ANSWER_WORDS:
        return Verdict(ok=False, reason="answer is too long to grade reliably")
    if words and (words[0].lower() in NUMBER_WORDS or words[0].isdigit()):
        return Verdict(ok=False, reason="answer is a vague phrase, not a term")
    if question.prompt in seen_prompts:
        return Verdict(ok=False, reason="duplicate question")
    return Verdict(ok=True)
