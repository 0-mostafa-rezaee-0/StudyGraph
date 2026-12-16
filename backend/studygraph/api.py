"""HTTP API for the study agent.

POST /sessions                 start a session; runs until the human review step
GET  /sessions/{id}            read a session (plan, questions, rejections, trace)
POST /sessions/{id}/review     approve or reject; resumes the graph
GET  /health                   provider and corpus size
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .graph import StudyGraph

app = FastAPI(title="StudyGraph Agent", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@lru_cache(maxsize=1)
def get_agent() -> StudyGraph:
    return StudyGraph()


class StartRequest(BaseModel):
    goal: str = Field(min_length=3, max_length=300)


class ReviewRequest(BaseModel):
    approved: bool
    feedback: str = Field(default="", max_length=1000)


def _view(session_id: str, state: dict[str, Any]) -> dict[str, Any]:
    return {
        "session_id": session_id,
        "goal": state.get("goal", ""),
        "status": state.get("status", ""),
        "plan": state.get("plan", []),
        "questions": state.get("accepted", []),
        "rejected": state.get("rejected", []),
        "attempts": state.get("attempts", 0),
        "feedback": state.get("feedback", ""),
        "trace": state.get("trace", []),
    }


@app.get("/health")
def health() -> dict[str, Any]:
    agent = get_agent()
    return {"status": "ok", "provider": agent.writer.name, "chunks": len(agent.chunks)}


@app.post("/sessions")
def start(req: StartRequest) -> dict[str, Any]:
    session_id, state = get_agent().start(req.goal)
    return _view(session_id, state)


@app.get("/sessions/{session_id}")
def read(session_id: str) -> dict[str, Any]:
    try:
        return _view(session_id, get_agent().state(session_id))
    except KeyError:
        raise HTTPException(status_code=404, detail="Unknown session") from None


@app.post("/sessions/{session_id}/review")
def review(session_id: str, req: ReviewRequest) -> dict[str, Any]:
    try:
        state = get_agent().review(session_id, req.approved, req.feedback)
    except KeyError:
        raise HTTPException(status_code=404, detail="Unknown session") from None
    except ValueError as err:
        raise HTTPException(status_code=409, detail=str(err)) from None
    return _view(session_id, state)
