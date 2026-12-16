<h1 align="center">StudyGraph Agent</h1>

<p align="center">
  <b>A LangGraph agent that turns study notes into a checked study plan, retries when its own checks fail, and waits for a human to approve.</b><br>
  LangGraph · FastAPI · Next.js · MCP server · Pydantic structured outputs · self-check verifier · human-in-the-loop · checkpoints and traces · pluggable LLM (offline, Ollama, any OpenAI-compatible API)
</p>

<p align="center">
  <img alt="tests" src="https://img.shields.io/badge/tests-30%20passing-2E7D32">
  <img alt="plan accuracy" src="https://img.shields.io/badge/plan%20recall-100%25-2E7D32">
  <img alt="api key" src="https://img.shields.io/badge/API%20key-not%20needed-2E7D32">
  <img alt="license" src="https://img.shields.io/badge/license-MIT-blue">
</p>

<details>
<summary><b>Table of Contents</b></summary>

- [1. Why this project](#1-why-this-project)
- [2. What it does](#2-what-it-does)
- [3. How the graph works](#3-how-the-graph-works)
- [4. Quick start](#4-quick-start)
- [5. Choosing a question writer](#5-choosing-a-question-writer)
- [5.1. Use it from another agent (MCP)](#51-use-it-from-another-agent-mcp)
- [6. Evaluation](#6-evaluation)
- [7. Repository structure](#7-repository-structure)
- [8. Testing and CI](#8-testing-and-ci)
- [9. Design decisions](#9-design-decisions)
- [10. Roadmap](#10-roadmap)
- [11. License](#11-license)

</details>

# 1. Why this project

Agent demos usually show one happy run. Real agents need the boring parts that make them safe to use:

- **State you can inspect:** what did the agent plan, and why?
- **Checks on its own output:** a model's question can be wrong, leak its answer or cite a sentence that does not exist.
- **Retries with a limit:** when a check fails, try again, but never loop forever.
- **A human in the loop:** nothing is published until a person approves it, and the run can pause and resume.

StudyGraph is a small, complete agent built around those four points. It runs fully offline with no API key, so anyone can clone it and run the tests.

# 2. What it does

- You give a study goal, for example *"how hypothesis tests work"*.
- The agent ranks the sections of the notes (original introductory-statistics notes in `data/notes/`) and plans up to 3 study steps.
- For each step it writes short-answer questions, each tied to the exact source sentence that answers it.
- A **verifier** rejects questions that are not grounded in the notes, give away the answer, have vague or overlong answers, or repeat.
- If a step is still short of questions, the graph **loops back** and asks for more, up to a set number of attempts.
- The graph then **pauses** for a person. In the web page you read the plan, the questions, the rejected questions with their reasons and the full trace, then choose:
  - **Approve** or **Reject**, or
  - **Revise:** tick the questions to drop and add feedback. The dropped questions are kept as rejected with your feedback as the reason, and the agent writes replacements (a model writer also receives the feedback), then pauses again.

# 3. How the graph works

```mermaid
flowchart LR
    S([goal]) --> P[make_plan<br/>BM25 over sections]
    P -- no matching section --> E([end: no_match])
    P --> G[generate<br/>question writer]
    G --> V[verify<br/>rule-based self-check]
    V -- steps still short and attempts left --> G
    V -- done or out of attempts --> H{{review<br/>graph pauses before this}}
    H -- revise: drop questions + feedback --> G
    H -- approve or reject --> PB[publish<br/>published or rejected]
```

- The state is a `TypedDict` holding the plan, accepted and rejected questions, the attempt and revision counts, the reviewer's decision and an append-only trace.
- Every node reads and writes **Pydantic models** (`StudyStep`, `Question`, `Verdict`), so a malformed model reply is dropped instead of breaking the run.
- The graph is compiled with a `MemorySaver` checkpointer and `interrupt_before=["review"]`. The API returns at the pause; `POST /sessions/{id}/review` writes the decision into the state and resumes the same run. Revisions are limited by `STUDYGRAPH_MAX_REVISIONS`.
- Set `STUDYGRAPH_CHECKPOINT_DB=sessions.db` to keep checkpoints in SQLite: a session paused for review survives a server restart and resumes where it stopped.

More detail: [docs/architecture.md](docs/architecture.md).

# 4. Quick start

**Requirements:** Python 3.11+ and Node.js 20+. No API key needed.

```bash
git clone https://github.com/0-mostafa-rezaee-0/StudyGraph.git
cd StudyGraph

# 1) Backend
python -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements-dev.txt
cd backend && pytest && cd ..                  # 30 tests, about 2 seconds
python eval/run_eval.py                        # step-by-step evaluation
uvicorn studygraph.api:app --app-dir backend --reload --port 8000

# 2) Frontend (new terminal)
cd frontend
npm install
npm run dev                                    # http://localhost:3000
```

Try the API directly:

```bash
curl -s localhost:8000/sessions -H 'Content-Type: application/json' \
  -d '{"goal": "mean, median and spread"}' | python -m json.tool
# then review, using the session_id from the reply: "approve", "reject", or "revise"
curl -s localhost:8000/sessions/<session_id>/review -H 'Content-Type: application/json' \
  -d '{"decision": "revise", "feedback": "harder please", "remove": ["<prompt of a question to drop>"]}' | python -m json.tool
```

Or with Docker (backend only): `docker build -f backend/Dockerfile -t studygraph . && docker run -p 8000:8000 studygraph`.

# 5. Choosing a question writer

The writer is chosen with `STUDYGRAPH_PROVIDER` (see [.env.example](.env.example)). All writers return the same `Question` model, and the verifier checks all of them the same way.

| Provider | Cost | Setup | Use it for |
| --- | --- | --- | --- |
| `template` (default) | Free, offline | Nothing | Tests, CI, a deterministic baseline (fill-in-the-blank from definition sentences) |
| `ollama` | Free, local | `ollama pull llama3.1:8b` | Varied short-answer questions on your own machine |
| `openai` | Depends on the API | `STUDYGRAPH_BASE_URL` + `STUDYGRAPH_API_KEY` | Any OpenAI-compatible endpoint (OpenAI, Groq, vLLM, LM Studio...) |

A model writer is where the verifier earns its keep: models sometimes quote a sentence that is not in the notes or put the answer inside the question. Those questions are rejected with a reason and the graph retries.

## 5.1. Use it from another agent (MCP)

`backend/studygraph/mcp_server.py` exposes the agent as three [Model Context Protocol](https://modelcontextprotocol.io) tools, so Claude Desktop, an IDE agent or any MCP client can use it: `start_study_session`, `review_study_session` and `get_study_session`. The review step still applies: the calling agent has to send an explicit approve, reject or revise, so it can show the questions to its user first.

```bash
python -m studygraph.mcp_server        # stdio transport; run from backend/
```

Example client entry (paths are yours):

```json
{ "mcpServers": { "studygraph": { "command": "python", "args": ["-m", "studygraph.mcp_server"], "cwd": "<path to StudyGraph>/backend" } } }
```

# 6. Evaluation

An agent is more than its final answer, so `python eval/run_eval.py` scores **each stage** on 16 fixed goals ([eval/goals.jsonl](eval/goals.jsonl)): 12 that match one section of the notes, and 4 off-topic goals that must produce no plan. Results go to [eval/results/latest.json](eval/results/latest.json) and [eval/results/report.md](eval/results/report.md).

Current results, offline `template` writer:

| Stage | Metric | Value |
| --- | --- | --- |
| Plan | Expected section is step 1 | **92%** (11 of 12) |
| Plan | Expected section is in the plan | **100%** |
| Plan | Off-topic goals end with no plan | **100%** (4 of 4) |
| Generate + verify | Accepted questions per step (target 2) | 1.69 |
| Generate + verify | Steps left with no accepted question | 0% |
| Generate + verify | Average attempts (limit 3) | 2.33 |
| Grounding | Accepted questions backed by the notes | **100%** |

**The one miss:** *"addition rule and complement rule of probability"* puts *Conditional probability* first and *Rules of probability* second, because the word "probability" is spread across all three probability sections. It is the same vocabulary limit of lexical ranking that CiteRAG documents, and the evaluation will show whether embeddings fix it.

The rejection reasons are counted too: most rejected template questions are vague answers ("many ...", "two ..."), which is exactly what the verifier is for. `backend/tests/test_eval_gate.py` fails the build if grounding, plan recall or off-topic handling drop below 100%, or plan top-1 below 85%.

# 7. Repository structure

```text
StudyGraph/
├── backend/            FastAPI service and the agent
│   ├── studygraph/     graph, writers, verifier, retriever, ingest, schemas, api
│   └── tests/          graph, retry loop, verifier, writers and API tests
├── data/notes/         original study notes the agent plans from
├── eval/               goals, step-by-step evaluation script, results
├── frontend/           Next.js review page
├── docs/               architecture notes
└── .github/workflows/  CI: backend tests, frontend type-check and build
```

Every folder has its own README that explains what is inside.

# 8. Testing and CI

- `backend/tests/` covers the plan, grounding of every accepted question, the pause and resume around human review, approve, reject and **revise** paths, the revision limit, SQLite checkpoints surviving a restart, the no-match path, the **retry loop** (a fake writer returns an ungrounded question first, so the graph must reject it and retry), the attempt limit, every verifier rule, both LLM writers (calls mocked with `httpx.MockTransport`), the API and the MCP tools.
- `test_eval_gate.py` runs the full evaluation and **fails the build if the agent gets worse**.
- GitHub Actions ([.github/workflows/ci.yml](.github/workflows/ci.yml)) runs the tests, posts the evaluation report to the job summary, and type-checks and builds the frontend.

# 9. Design decisions

- **Checks in code, not in a second prompt.** The verifier is a few explainable rules. Each failure has a reason a person can read, and the same rules apply to every writer.
- **Bounded retries.** The loop stops at `STUDYGRAPH_MAX_ATTEMPTS`, and a step that still has no good question is shown as such instead of being padded.
- **Pause before side effects.** Publishing is the only step with consequences, so the graph pauses at the review step just before it, and a reviewer can send it back for another round instead of only saying yes or no.
- **Offline by default.** The template writer makes the whole agent runnable and testable without a model, a GPU or a key.
- **Same retriever as [CiteRAG](https://github.com/0-mostafa-rezaee-0/CiteRAG).** BM25 written from scratch is enough to rank a few dozen sections and keeps the project dependency-light.

# 10. Roadmap

- [ ] Tracing with Langfuse, next to the built-in trace
- [ ] Larger open corpus (an OpenStax textbook, CC BY 4.0)
- [ ] Answer checking: the learner answers, the agent grades against the source sentence

# 11. License

MIT. See [LICENSE](LICENSE). The notes in `data/notes/` are original material written for this project.
