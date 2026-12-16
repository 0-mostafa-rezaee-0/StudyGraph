import pytest

from studygraph.schemas import CheckedQuestion
from studygraph.verifier import verify


@pytest.fixture()
def ctx(chunks):
    chunk = next(c for c in chunks if c.section == "Measures of center")
    sentence = next(s.strip() for s in chunk.text.split(". ") if "median" in s) 
    return chunk, {c.chunk_id: c for c in chunks}, sentence


def _q(chunk, sentence, **kw):
    base = dict(step_id=1, prompt="Which value sits in the middle of sorted data?", answer="median",
                source_chunk_id=chunk.chunk_id, source_sentence=sentence, verdict={"ok": True})
    base.update(kw)
    return CheckedQuestion(**base)


def test_good_question_passes(ctx):
    chunk, by_id, sentence = ctx
    assert verify(_q(chunk, sentence), by_id, {chunk.chunk_id}, set()).ok


@pytest.mark.parametrize(
    "change, reason",
    [
        ({"source_sentence": "The median was invented in 2024."}, "not in the notes"),
        ({"answer": "mode"}, "not supported"),
        ({"prompt": "What is the median of sorted data, the median?"}, "gives away"),
    ],
)
def test_bad_questions_fail_with_reason(ctx, change, reason):
    chunk, by_id, sentence = ctx
    verdict = verify(_q(chunk, sentence, **change), by_id, {chunk.chunk_id}, set())
    assert not verdict.ok and reason in verdict.reason


def test_source_outside_step_fails(ctx):
    chunk, by_id, sentence = ctx
    assert "not part of this study step" in verify(_q(chunk, sentence), by_id, set(), set()).reason


def test_duplicate_fails(ctx):
    chunk, by_id, sentence = ctx
    q = _q(chunk, sentence)
    assert verify(q, by_id, {chunk.chunk_id}, {q.prompt}).reason == "duplicate question"
