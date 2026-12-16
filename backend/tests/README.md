<h1 align="center">Tests</h1>

# 1. Purpose

Proof that the agent plans, checks, retries, pauses and resumes as designed. No network and no API key are needed: LLM calls are mocked.

# 2. Contents

| File | What it checks |
| --- | --- |
| `conftest.py` | Shared fixtures: offline settings and the loaded notes |
| `test_graph.py` | Planning, grounding of accepted questions, pause and resume, approve, reject and revise, the revision limit, SQLite checkpoints surviving a restart, no-match, the retry loop and the attempt limit |
| `test_verifier.py` | Each self-check rule, with its reason |
| `test_writers.py` | The template writer, JSON parsing of model replies, Ollama and OpenAI-compatible request formats |
| `test_api.py` | The HTTP endpoints, error codes and input validation |
| `test_mcp_server.py` | The MCP tools are listed and work end to end, including through the protocol layer |
| `test_eval_gate.py` | Runs the full step-by-step evaluation and fails if the agent gets worse |

# 3. Usage

```bash
cd backend
pytest                 # all tests, about 1 second
pytest -k retry        # only the retry-loop tests
```
