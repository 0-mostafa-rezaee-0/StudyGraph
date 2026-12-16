# Architecture

## State

`StudyState` (in `graph.py`) is a `TypedDict`:

| Key | Meaning |
| --- | --- |
| `goal` | What the learner asked for |
| `plan` | `StudyStep` list: section title, document title, chunk ids |
| `candidates` | Questions from the latest `generate`, not yet checked |
| `accepted` / `rejected` | Checked questions, each with its `Verdict` |
| `attempts` | How many generate-and-verify rounds have run since the last review |
| `revisions` | How many times the reviewer asked for a revision |
| `decision`, `feedback`, `remove` | The reviewer's decision (`approve`, `reject`, `revise`), feedback and the prompts to drop, written while the graph is paused |
| `status` | `awaiting_review`, `revising`, `published`, `rejected` or `no_match` |
| `trace` | Append-only list of `{node, detail}` (a reducer adds, never overwrites) |

## Nodes

1. **make_plan:** BM25 ranks every chunk against the goal; the first chunk from each new section opens a step, up to `STUDYGRAPH_MAX_STEPS`. A step then covers all chunks of its section in reading order. No hit at all means `no_match`, and the graph ends.
2. **generate:** for each step that has fewer than `STUDYGRAPH_QUESTIONS_PER_STEP` accepted questions, the writer is asked for the missing number. Prompts already seen (accepted or rejected) are passed as "do not repeat", and the reviewer's feedback, if any, is passed too.
3. **verify:** every candidate is checked; accepted questions fill each step's quota, failures are kept with their reason.
4. **review:** the graph pauses before this node. On `revise`, the questions named in `remove` move to `rejected` with the reason "removed by reviewer: <feedback>", the attempt count resets and the graph goes back to `generate`. On `approve` or `reject` it goes on to `publish`.
5. **publish:** sets `published` or `rejected` from the reviewer's decision.

## Routing

- After `make_plan`: to `generate`, or to the end when the plan is empty.
- After `verify`: back to `generate` while some step is short and `attempts < STUDYGRAPH_MAX_ATTEMPTS`; otherwise to `review`.
- After `review`: to `generate` on `revise`, otherwise to `publish`.

## Pause and resume

The graph is compiled with `MemorySaver()` and `interrupt_before=["review"]`. Each session is a LangGraph thread (`thread_id` = session id).

- `POST /sessions` runs the graph until it stops before `review` and returns the state.
- `POST /sessions/{id}/review` calls `update_state` with `decision`, `feedback` and `remove`, then `invoke(None, ...)` to continue the same run. After a revision the graph pauses at `review` again.
- Reviewing a session that is not paused, or asking for more than `STUDYGRAPH_MAX_REVISIONS` revisions, returns `409`.

By default `MemorySaver` keeps sessions in memory, so they end when the server restarts. With `STUDYGRAPH_CHECKPOINT_DB=<file>` the graph uses LangGraph's `SqliteSaver` instead: every step's state is written to that file, and a new server process can read and resume any paused session (see `test_sqlite_checkpoints_survive_a_restart`).

## MCP server

`studygraph/mcp_server.py` wraps the same `StudyGraph` object in three FastMCP tools (`start_study_session`, `review_study_session`, `get_study_session`). It adds no logic of its own, so the HTTP API, the web page and MCP clients all run the same graph and the same checks. A calling agent still has to make the review decision explicitly.

## Verifier rules

In order; the first failure is the reason shown.

| Rule | Reason shown |
| --- | --- |
| The source chunk belongs to this step | source is not part of this study step |
| The quoted sentence is really in that chunk | source sentence is not in the notes (possible hallucination) |
| The answer appears in the quoted sentence | answer is not supported by the source sentence |
| The prompt does not contain the answer | prompt gives away the answer |
| The answer has at most 5 words | answer is too long to grade reliably |
| The answer does not start with a number or a vague word ("many", "some"...) | answer is a vague phrase, not a term |
| The prompt is new in this session | duplicate question |
