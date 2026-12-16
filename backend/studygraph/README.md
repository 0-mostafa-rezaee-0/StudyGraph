<h1 align="center">studygraph package</h1>

# 1. Purpose

The agent itself. Each file does one job, so the graph reads like the diagram in the main README.

# 2. Contents

| File | What it does |
| --- | --- |
| `config.py` | Settings from environment variables (`STUDYGRAPH_*`), including where checkpoints are kept |
| `schemas.py` | Pydantic models every node reads and writes: `StudyStep`, `Question`, `Verdict`, `CheckedQuestion` |
| `ingest.py` | Loads the notes and splits them into chunks that keep their title and section |
| `retriever.py` | Okapi BM25 written from scratch (same as CiteRAG), used to rank sections against the goal |
| `writers.py` | Question writers: `template` (offline), `ollama`, `openai` (any compatible API) |
| `verifier.py` | The self-check rules; every failure carries a readable reason |
| `graph.py` | The LangGraph state machine: plan, generate, verify, retry loop, pause for review (approve, reject or revise), publish |
| `api.py` | HTTP endpoints: start a session, read it, review it, health |
| `mcp_server.py` | The same actions as MCP tools for other agents (`python -m studygraph.mcp_server`) |

# 3. Usage

```python
from studygraph.graph import StudyGraph

agent = StudyGraph()
session_id, state = agent.start("how hypothesis tests work")   # runs until the review pause
print([s["title"] for s in state["plan"]], len(state["accepted"]))
state = agent.review(session_id, "revise", feedback="harder", remove=[state["accepted"][0]["prompt"]])
state = agent.review(session_id, "approve")
print(state["status"])   # "published"
```
