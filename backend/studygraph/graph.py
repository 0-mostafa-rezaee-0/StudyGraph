r"""The agent: a LangGraph state machine with a retry loop and a human approval step.

    make_plan -> generate -> verify --(questions missing, attempts left)--> generate
                                     \--(done or out of attempts)--> [pause] review --approve/reject--> publish
                                                                              \--revise--> generate

- make_plan: ranks the sections of the notes against the learner's goal (BM25) and keeps the top few.
- generate: asks the question writer for questions, only for steps that still need them.
- verify:   checks every question against its source sentence; failures keep their reason.
- review:   the graph pauses before this node. A person approves, rejects, or asks for a revision:
            dropped questions move to "rejected" with the reviewer's feedback and the agent refills.
- publish:  marks the session published or rejected.

State is checkpointed (in memory, or in SQLite when STUDYGRAPH_CHECKPOINT_DB is set), so a session
can stop at the review step and resume later, even after a server restart.
"""

from __future__ import annotations

import operator
import sqlite3
import uuid
from typing import Annotated, Any, TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, StateGraph

from .config import Settings, get_settings
from .ingest import Chunk, load_corpus
from .retriever import BM25Retriever
from .schemas import CheckedQuestion, StudyStep
from .verifier import verify
from .writers import QuestionWriter, build_writer


class StudyState(TypedDict, total=False):
    goal: str
    plan: list[dict[str, Any]]
    candidates: list[dict[str, Any]]
    accepted: list[dict[str, Any]]
    rejected: list[dict[str, Any]]
    attempts: int
    decision: str
    remove: list[str]
    feedback: str
    revisions: int
    status: str
    trace: Annotated[list[dict[str, Any]], operator.add]


class StudyGraph:
    """Builds the corpus, the retriever and the compiled graph once; runs many sessions."""

    def __init__(self, settings: Settings | None = None, writer: QuestionWriter | None = None) -> None:
        self.settings = settings or get_settings()
        self.chunks: list[Chunk] = load_corpus(self.settings.notes_dir, self.settings.chunk_words)
        self.by_id = {c.chunk_id: c for c in self.chunks}
        self.retriever = BM25Retriever(self.chunks)
        self.writer = writer or build_writer(self.settings)
        self.graph = self._build()

    # ----- nodes -----------------------------------------------------------------
    def plan(self, state: StudyState) -> StudyState:
        hits = self.retriever.search(state["goal"], k=len(self.chunks))
        steps: list[StudyStep] = []
        seen: dict[tuple[str, str], StudyStep] = {}
        for hit in hits:
            key = (hit.chunk.doc_id, hit.chunk.section)
            if key not in seen:
                if len(steps) >= self.settings.max_steps:
                    continue
                step = StudyStep(
                    step_id=len(steps) + 1,
                    title=hit.chunk.section or hit.chunk.title,
                    doc_title=hit.chunk.title,
                )
                seen[key] = step
                steps.append(step)
        for chunk in self.chunks:  # a step covers its whole section, in reading order
            step = seen.get((chunk.doc_id, chunk.section))
            if step is not None:
                step.chunk_ids.append(chunk.chunk_id)
        status = "planned" if steps else "no_match"
        detail = ", ".join(s.title for s in steps) or "nothing in the notes matches this goal"
        return {
            "plan": [s.model_dump() for s in steps],
            "accepted": [],
            "rejected": [],
            "attempts": 0,
            "revisions": 0,
            "status": status,
            "trace": [{"node": "make_plan", "detail": detail}],
        }

    def _missing(self, state: StudyState) -> dict[int, int]:
        need = self.settings.questions_per_step
        have: dict[int, int] = {}
        for q in state.get("accepted", []):
            have[q["step_id"]] = have.get(q["step_id"], 0) + 1
        return {s["step_id"]: need - have.get(s["step_id"], 0) for s in state["plan"] if have.get(s["step_id"], 0) < need}

    def generate(self, state: StudyState) -> StudyState:
        missing = self._missing(state)
        seen = {q["prompt"] for q in state.get("accepted", []) + state.get("rejected", [])}
        candidates: list[dict[str, Any]] = []
        for raw_step in state["plan"]:
            step = StudyStep(**raw_step)
            if step.step_id not in missing:
                continue
            chunks = [self.by_id[cid] for cid in step.chunk_ids]
            for q in self.writer.write(step, chunks, missing[step.step_id], seen, state.get("feedback", "")):
                candidates.append(q.model_dump())
        return {
            "candidates": candidates,
            "trace": [{"node": "generate", "detail": f"attempt {state.get('attempts', 0) + 1}: {len(candidates)} candidates"}],
        }

    def check(self, state: StudyState) -> StudyState:
        steps = {s["step_id"]: set(s["chunk_ids"]) for s in state["plan"]}
        accepted = list(state.get("accepted", []))
        rejected = list(state.get("rejected", []))
        seen = {q["prompt"] for q in accepted}
        quota = self._missing(state)
        for raw in state.get("candidates", []):
            verdict = verify(
                CheckedQuestion(**raw, verdict={"ok": True}), self.by_id, steps.get(raw["step_id"], set()), seen
            )
            if verdict.ok and quota.get(raw["step_id"], 0) > 0:
                quota[raw["step_id"]] -= 1
                accepted.append({**raw, "verdict": verdict.model_dump()})
                seen.add(raw["prompt"])
            elif not verdict.ok:
                rejected.append({**raw, "verdict": verdict.model_dump()})
        attempts = state.get("attempts", 0) + 1
        return {
            "accepted": accepted,
            "rejected": rejected,
            "candidates": [],
            "attempts": attempts,
            "status": "awaiting_review",
            "trace": [{"node": "verify", "detail": f"{len(accepted)} accepted, {len(rejected)} rejected so far"}],
        }

    def review_node(self, state: StudyState) -> StudyState:
        if state.get("decision") != "revise":
            return {"trace": [{"node": "review", "detail": f"reviewer chose {state.get('decision')}"}]}
        drop = set(state.get("remove", []))
        reason = "removed by reviewer" + (f": {state['feedback']}" if state.get("feedback") else "")
        kept = [q for q in state["accepted"] if q["prompt"] not in drop]
        removed = [{**q, "verdict": {"ok": False, "reason": reason}} for q in state["accepted"] if q["prompt"] in drop]
        return {
            "accepted": kept,
            "rejected": state.get("rejected", []) + removed,
            "attempts": 0,
            "revisions": state.get("revisions", 0) + 1,
            "remove": [],
            "status": "revising",
            "trace": [{"node": "review", "detail": f"revision requested: {len(removed)} question(s) removed"}],
        }

    def publish(self, state: StudyState) -> StudyState:
        approved = state.get("decision") == "approve"
        return {
            "status": "published" if approved else "rejected",
            "trace": [{"node": "publish", "detail": "approved by reviewer" if approved else "rejected by reviewer"}],
        }

    # ----- routing ---------------------------------------------------------------
    def after_plan(self, state: StudyState) -> str:
        return "generate" if state["plan"] else END

    def after_verify(self, state: StudyState) -> str:
        if self._missing(state) and state["attempts"] < self.settings.max_attempts:
            return "generate"
        return "review"

    def after_review(self, state: StudyState) -> str:
        return "generate" if state.get("decision") == "revise" else "publish"

    def _build(self):
        g = StateGraph(StudyState)
        g.add_node("make_plan", self.plan)
        g.add_node("generate", self.generate)
        g.add_node("verify", self.check)
        g.add_node("review", self.review_node)
        g.add_node("publish", self.publish)
        g.set_entry_point("make_plan")
        g.add_conditional_edges("make_plan", self.after_plan, {"generate": "generate", END: END})
        g.add_edge("generate", "verify")
        g.add_conditional_edges("verify", self.after_verify, {"generate": "generate", "review": "review"})
        g.add_conditional_edges("review", self.after_review, {"generate": "generate", "publish": "publish"})
        g.add_edge("publish", END)
        return g.compile(checkpointer=self._checkpointer(), interrupt_before=["review"])

    def _checkpointer(self) -> BaseCheckpointSaver:
        if not self.settings.checkpoint_db:
            return MemorySaver()
        conn = sqlite3.connect(self.settings.checkpoint_db, check_same_thread=False)
        return SqliteSaver(conn)

    # ----- public API ------------------------------------------------------------
    def start(self, goal: str) -> tuple[str, StudyState]:
        """Run until the human review step (or the end, when nothing matches)."""
        session_id = uuid.uuid4().hex[:12]
        config = {"configurable": {"thread_id": session_id}}
        self.graph.invoke({"goal": goal, "trace": []}, config)
        return session_id, self.state(session_id)

    def review(self, session_id: str, decision: str, feedback: str = "", remove: list[str] | None = None) -> StudyState:
        """Record the reviewer's decision ("approve", "reject" or "revise") and resume the paused graph."""
        if decision not in {"approve", "reject", "revise"}:
            raise ValueError(f"Unknown decision: {decision!r}")
        config = {"configurable": {"thread_id": session_id}}
        snapshot = self.graph.get_state(config)
        if not snapshot.values:
            raise KeyError(session_id)
        if "review" not in snapshot.next:
            raise ValueError("This session is not waiting for review")
        if decision == "revise" and snapshot.values.get("revisions", 0) >= self.settings.max_revisions:
            raise ValueError("No revisions left for this session")
        self.graph.update_state(config, {"decision": decision, "feedback": feedback, "remove": remove or []})
        self.graph.invoke(None, config)
        return self.state(session_id)

    def state(self, session_id: str) -> StudyState:
        snapshot = self.graph.get_state({"configurable": {"thread_id": session_id}})
        if not snapshot.values:
            raise KeyError(session_id)
        return dict(snapshot.values)  # type: ignore[return-value]
