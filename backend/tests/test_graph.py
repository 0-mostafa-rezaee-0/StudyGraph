import pytest

from studygraph.config import Settings
from studygraph.graph import StudyGraph
from studygraph.schemas import Question
from studygraph.writers import TemplateWriter


@pytest.fixture(scope="module")
def agent():
    return StudyGraph(Settings(provider="template"))


def test_plan_picks_matching_sections(agent):
    _, state = agent.start("mean median and spread of data")
    titles = [s["title"] for s in state["plan"]]
    assert titles[0] in {"Measures of center", "Measures of spread"}
    assert len(titles) <= agent.settings.max_steps
    assert state["status"] == "awaiting_review"


def test_every_accepted_question_is_grounded(agent):
    _, state = agent.start("hypothesis tests and errors")
    assert state["accepted"]
    for q in state["accepted"]:
        assert q["verdict"]["ok"]
        assert q["answer"].lower() in q["source_sentence"].lower()
        assert q["source_sentence"] in agent.by_id[q["source_chunk_id"]].text


def test_graph_pauses_then_publishes_on_approval(agent):
    session_id, state = agent.start("central limit theorem")
    assert state["status"] == "awaiting_review"
    state = agent.review(session_id, "approve", feedback="looks good")
    assert state["status"] == "published"
    assert state["trace"][-1]["node"] == "publish"
    with pytest.raises(ValueError):
        agent.review(session_id, "approve")


def test_rejection_is_recorded(agent):
    session_id, _ = agent.start("probability rules")
    state = agent.review(session_id, "reject", feedback="too easy")
    assert state["status"] == "rejected" and state["feedback"] == "too easy"


def test_unrelated_goal_ends_without_questions(agent):
    _, state = agent.start("quantum chromodynamics")
    assert state["status"] == "no_match" and state["plan"] == []


def test_unknown_session_raises(agent):
    with pytest.raises(KeyError):
        agent.state("does-not-exist")


class FlakyWriter(TemplateWriter):
    """First call returns an ungrounded question; later calls behave."""

    def __init__(self):
        self.calls = 0

    def write(self, step, chunks, n, exclude, feedback=""):
        self.calls += 1
        if self.calls == 1:
            return [Question(step_id=step.step_id, prompt="What did the notes never say about this?",
                             answer="nothing", source_chunk_id=chunks[0].chunk_id,
                             source_sentence="A sentence the notes never contained.")]
        return super().write(step, chunks, n, exclude, feedback)


def test_verifier_failures_trigger_a_retry():
    writer = FlakyWriter()
    agent = StudyGraph(Settings(provider="template", max_steps=1, questions_per_step=1), writer=writer)
    _, state = agent.start("median")
    assert state["attempts"] == 2
    assert len(state["rejected"]) == 1 and "hallucination" in state["rejected"][0]["verdict"]["reason"]
    assert len(state["accepted"]) == 1
    assert [t["node"] for t in state["trace"]] == ["make_plan", "generate", "verify", "generate", "verify"]


def test_retries_stop_at_max_attempts():
    class EmptyWriter(TemplateWriter):
        def write(self, step, chunks, n, exclude, feedback=""):
            return []

    agent = StudyGraph(Settings(provider="template", max_attempts=2), writer=EmptyWriter())
    _, state = agent.start("median")
    assert state["attempts"] == 2 and state["accepted"] == []


def test_revise_drops_questions_and_refills(agent):
    session_id, state = agent.start("mean median and spread")
    dropped = state["accepted"][0]["prompt"]
    state = agent.review(session_id, "revise", feedback="too easy", remove=[dropped])
    assert state["status"] == "awaiting_review" and state["revisions"] == 1
    assert dropped not in [q["prompt"] for q in state["accepted"]]
    removed = next(q for q in state["rejected"] if q["prompt"] == dropped)
    assert removed["verdict"]["reason"] == "removed by reviewer: too easy"
    nodes = [t["node"] for t in state["trace"]]
    assert nodes[nodes.index("review") + 1] == "generate" and nodes[-1] == "verify"
    assert agent.review(session_id, "approve")["status"] == "published"


def test_revisions_are_limited():
    agent = StudyGraph(Settings(provider="template", max_revisions=1))
    session_id, _ = agent.start("probability rules")
    agent.review(session_id, "revise")
    with pytest.raises(ValueError):
        agent.review(session_id, "revise")
    with pytest.raises(ValueError):
        agent.review(session_id, "maybe")


def test_sqlite_checkpoints_survive_a_restart(tmp_path):
    db = str(tmp_path / "sessions.db")
    first = StudyGraph(Settings(provider="template", checkpoint_db=db))
    session_id, _ = first.start("central limit theorem")
    restarted = StudyGraph(Settings(provider="template", checkpoint_db=db))  # a fresh process would do the same
    assert restarted.state(session_id)["status"] == "awaiting_review"
    assert restarted.review(session_id, "approve")["status"] == "published"
