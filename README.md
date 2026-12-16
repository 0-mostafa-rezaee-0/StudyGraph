<h1 align="center">StudyGraph Agent</h1>

<p align="center">
  <b>A LangGraph agent that turns study notes into a checked study plan, retries when its own checks fail, and waits for a human to approve.</b><br>
  LangGraph · FastAPI · Next.js · Pydantic structured outputs · self-check verifier · human-in-the-loop · checkpoints and traces · pluggable LLM (offline, Ollama, any OpenAI-compatible API)
</p>

<p align="center">
  <img alt="tests" src="https://img.shields.io/badge/tests-22%20passing-2E7D32">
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
- [6. Repository structure](#6-repository-structure)
- [7. Testing and CI](#7-testing-and-ci)
- [8. Design decisions](#8-design-decisions)
- [9. Roadmap](#9-roadmap)
- [10. License](#10-license)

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
- The graph then **pauses** before publishing. In the web page you read the plan, the questions, the rejected questions with their reasons and the full trace, then press **Approve** or **Reject**.

# 3. How the graph works

```mermaid
flowchart LR
    S([goal]) --> P[make_plan<br/>BM25 over sections]
    P -- no matching section --> E([end: no_match])
    P --> G[generate<br/>question writer]
    G --> V[verify<br/>rule-based self-check]
    V -- steps still short and attempts left --> G
    V -- done or out of attempts --> H{{human review<br/>graph pauses here}}
    H --> PB[publish<br/>published or rejected]
```

- The state is a `TypedDict` holding the plan, accepted and rejected questions, the attempt count, the reviewer's decision and an append-only trace.
- Every node reads and writes **Pydantic models** (`StudyStep`, `Question`, `Verdict`), so a malformed model reply is dropped instead of breaking the run.
- The graph is compiled with a `MemorySaver` checkpointer and `interrupt_before=["publish"]`. The API returns at the pause; `POST /sessions/{id}/review` writes the decision into the state and resumes the same run.

More detail: [docs/architecture.md](docs/architecture.md).

# 4. Quick start

**Requirements:** Python 3.11+ and Node.js 20+. No API key needed.

```bash
git clone https://github.com/0-mostafa-rezaee-0/StudyGraph.git
cd StudyGraph

# 1) Backend
python -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements-dev.txt
cd backend && pytest && cd ..                  # 22 tests, about 1 second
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
# then approve, using the session_id from the reply:
curl -s localhost:8000/sessions/<session_id>/review -H 'Content-Type: application/json' \
  -d '{"approved": true, "feedback": "good"}' | python -m json.tool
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

# 6. Repository structure

```text
StudyGraph/
├── backend/            FastAPI service and the agent
│   ├── studygraph/     graph, writers, verifier, retriever, ingest, schemas, api
│   └── tests/          graph, retry loop, verifier, writers and API tests
├── data/notes/         original study notes the agent plans from
├── frontend/           Next.js review page
├── docs/               architecture notes
└── .github/workflows/  CI: backend tests, frontend type-check and build
```

Every folder has its own README that explains what is inside.

# 7. Testing and CI

- `backend/tests/` covers the plan, grounding of every accepted question, the pause and resume around human review, approve and reject paths, the no-match path, the **retry loop** (a fake writer returns an ungrounded question first, so the graph must reject it and retry), the attempt limit, every verifier rule, both LLM writers (calls mocked with `httpx.MockTransport`) and the API.
- GitHub Actions ([.github/workflows/ci.yml](.github/workflows/ci.yml)) runs the tests and type-checks and builds the frontend.

# 8. Design decisions

- **Checks in code, not in a second prompt.** The verifier is a few explainable rules. Each failure has a reason a person can read, and the same rules apply to every writer.
- **Bounded retries.** The loop stops at `STUDYGRAPH_MAX_ATTEMPTS`, and a step that still has no good question is shown as such instead of being padded.
- **Pause before side effects.** Publishing is the only step with consequences, so it is the step the graph pauses before.
- **Offline by default.** The template writer makes the whole agent runnable and testable without a model, a GPU or a key.
- **Same retriever as [CiteRAG](https://github.com/0-mostafa-rezaee-0/CiteRAG).** BM25 written from scratch is enough to rank a few dozen sections and keeps the project dependency-light.

# 9. Roadmap

- [ ] Use the reviewer's feedback: a "revise" action that sends the feedback back to the writer
- [ ] Persistent checkpoints (SQLite) so sessions survive a restart
- [ ] Tracing with Langfuse, next to the built-in trace
- [ ] Larger open corpus (an OpenStax textbook, CC BY 4.0)
- [ ] An MCP tool that exposes "make a study plan" to other agents
- [ ] Answer checking: the learner answers, the agent grades against the source sentence

# 10. License

MIT. See [LICENSE](LICENSE). The notes in `data/notes/` are original material written for this project.
