"""MCP server: lets other agents (Claude Desktop, IDE agents, any MCP client) use StudyGraph as tools.

Tools
- start_study_session(goal)                          -> plan and checked questions, paused for review
- review_study_session(session_id, decision, ...)    -> approve, reject, or revise with feedback
- get_study_session(session_id)                      -> current state

The human approval step still applies: an agent calling these tools has to make the review
decision explicitly, so it can show the questions to its user first.

Run over stdio:
    python -m studygraph.mcp_server
"""

# No "from __future__ import annotations" here: FastMCP reads real type objects from the signatures.
from functools import lru_cache
from typing import Any, Literal

from mcp.server.fastmcp import FastMCP

from .graph import StudyGraph

mcp = FastMCP("studygraph", instructions="Plan study steps from notes and review generated questions.")


@lru_cache(maxsize=1)
def agent() -> StudyGraph:
    return StudyGraph()


def _summary(session_id: str, state: dict[str, Any]) -> dict[str, Any]:
    return {
        "session_id": session_id,
        "status": state.get("status"),
        "plan": [s["title"] for s in state.get("plan", [])],
        "questions": [
            {"step_id": q["step_id"], "prompt": q["prompt"], "answer": q["answer"], "source": q["source_sentence"]}
            for q in state.get("accepted", [])
        ],
        "rejected": [{"prompt": q["prompt"], "reason": q["verdict"]["reason"]} for q in state.get("rejected", [])],
        "revisions": state.get("revisions", 0),
    }


@mcp.tool()
def start_study_session(goal: str) -> dict[str, Any]:
    """Plan study steps for a goal and write checked questions. The session then waits for review."""
    session_id, state = agent().start(goal)
    return _summary(session_id, state)


@mcp.tool()
def review_study_session(
    session_id: str,
    decision: Literal["approve", "reject", "revise"],
    feedback: str = "",
    remove: list[str] | None = None,
) -> dict[str, Any]:
    """Approve, reject, or revise a paused session. For revise, list the question prompts to drop."""
    return _summary(session_id, agent().review(session_id, decision, feedback, remove or []))


@mcp.tool()
def get_study_session(session_id: str) -> dict[str, Any]:
    """Read a session's plan, questions, rejected questions and status."""
    return _summary(session_id, agent().state(session_id))


if __name__ == "__main__":
    mcp.run()
