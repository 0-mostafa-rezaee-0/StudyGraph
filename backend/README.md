<h1 align="center">Backend</h1>

# 1. Purpose

The FastAPI service that runs the StudyGraph agent: it plans study steps, writes and checks questions, and pauses for human review.

# 2. Contents

| Path | What it is |
| --- | --- |
| `studygraph/` | The agent package (graph, writers, verifier, retriever, schemas, API) |
| `tests/` | Unit, graph and API tests |
| `requirements.txt` | Runtime dependencies (pinned): FastAPI, LangGraph and its SQLite checkpointer, Pydantic, httpx |
| `requirements-dev.txt` | Runtime plus test dependencies |
| `pytest.ini` | Test settings |
| `Dockerfile` | Container image for the API (build from the repository root) |

# 3. Usage

```bash
pip install -r requirements-dev.txt
pytest
uvicorn studygraph.api:app --reload --port 8000
python -m studygraph.mcp_server          # the agent as MCP tools, over stdio
```

Docker, from the repository root: `docker build -f backend/Dockerfile -t studygraph . && docker run -p 8000:8000 studygraph`.
