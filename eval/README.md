<h1 align="center">Evaluation</h1>

# 1. Purpose

Scores the agent stage by stage (plan, generate and verify, grounding) on a fixed set of goals, so changes to the planner, the writer or the verifier can be measured instead of guessed.

# 2. Contents

| Path | What it is |
| --- | --- |
| `goals.jsonl` | 16 goals: 12 with the section they should plan first, 4 off-topic goals that must end with no plan |
| `run_eval.py` | Runs every goal to the review pause and computes the metrics |
| `results/` | The latest results as JSON and as a Markdown report |

# 3. Usage

```bash
python eval/run_eval.py                                     # offline template writer
STUDYGRAPH_PROVIDER=ollama python eval/run_eval.py          # compare with a local model
```

Add a goal by appending one line to `goals.jsonl`; use `"expected_section": null` for an off-topic goal.
