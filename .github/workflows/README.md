<h1 align="center">workflows</h1>

# 1. Purpose

Continuous integration: every push is tested and built.

# 2. Contents

| File | What it does |
| --- | --- |
| `ci.yml` | Backend: installs pinned dependencies and runs `pytest` (offline writer, no key, includes the evaluation gate), then runs `eval/run_eval.py` and posts its report to the job summary. Frontend: `npm ci`, type-check, build |

# 3. Usage

Results show in the repository's **Actions** tab. Run the same checks locally with `cd backend && pytest` and `cd frontend && npm run typecheck && npm run build`.
