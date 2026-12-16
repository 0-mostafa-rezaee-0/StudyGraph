"""Evaluate the agent step by step on a fixed set of study goals.

For each goal the agent runs until its review pause, and every stage is scored:
- plan:     is the expected section the first step (top-1) and inside the plan (recall)?
- off-topic goals must end with no plan (no_match) instead of an unrelated one.
- generate/verify: questions per step, steps left with no question, attempts, rejection reasons.
- grounding: every accepted question's sentence must be in the notes and contain the answer.

Writes eval/results/latest.json and eval/results/report.md.

    python eval/run_eval.py                         # offline template writer
    STUDYGRAPH_PROVIDER=ollama python eval/run_eval.py
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from studygraph.config import get_settings  # noqa: E402
from studygraph.graph import StudyGraph  # noqa: E402

GOALS = ROOT / "eval" / "goals.jsonl"
RESULTS = ROOT / "eval" / "results"


def evaluate(agent: StudyGraph | None = None) -> dict:
    agent = agent or StudyGraph(get_settings())
    goals = [json.loads(line) for line in GOALS.read_text(encoding="utf-8").splitlines() if line.strip()]
    rows, reasons = [], Counter()
    for g in goals:
        _, state = agent.start(g["goal"])
        plan = [s["title"] for s in state.get("plan", [])]
        accepted, rejected = state.get("accepted", []), state.get("rejected", [])
        reasons.update(q["verdict"]["reason"] for q in rejected)
        grounded = all(
            q["source_sentence"] in agent.by_id[q["source_chunk_id"]].text
            and q["answer"].lower() in q["source_sentence"].lower()
            for q in accepted
        )
        per_step = Counter(q["step_id"] for q in accepted)
        rows.append({
            "id": g["id"],
            "goal": g["goal"],
            "expected_section": g["expected_section"],
            "plan": plan,
            "status": state.get("status"),
            "top1": bool(plan) and plan[0] == g["expected_section"],
            "in_plan": g["expected_section"] in plan,
            "accepted": len(accepted),
            "rejected": len(rejected),
            "empty_steps": sum(1 for s in state.get("plan", []) if per_step[s["step_id"]] == 0),
            "attempts": state.get("attempts", 0),
            "grounded": grounded,
        })

    on = [r for r in rows if r["expected_section"]]
    off = [r for r in rows if not r["expected_section"]]
    steps = sum(len(r["plan"]) for r in on)
    summary = {
        "plan_top1": round(sum(r["top1"] for r in on) / len(on), 3),
        "plan_recall": round(sum(r["in_plan"] for r in on) / len(on), 3),
        "off_topic_no_match": round(sum(r["status"] == "no_match" for r in off) / len(off), 3) if off else None,
        "questions_per_step": round(sum(r["accepted"] for r in on) / steps, 3) if steps else 0.0,
        "empty_step_rate": round(sum(r["empty_steps"] for r in on) / steps, 3) if steps else 0.0,
        "avg_attempts": round(sum(r["attempts"] for r in on) / len(on), 3),
        "grounding_rate": round(sum(r["grounded"] for r in on) / len(on), 3),
    }
    return {
        "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "config": {"provider": agent.writer.name, "max_steps": agent.settings.max_steps,
                   "questions_per_step": agent.settings.questions_per_step, "max_attempts": agent.settings.max_attempts},
        "summary": summary,
        "rejection_reasons": dict(reasons.most_common()),
        "rows": rows,
    }


def report(result: dict) -> str:
    s = result["summary"]
    lines = [
        f"# StudyGraph evaluation ({result['config']['provider']} writer)",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Plan top-1 (expected section is step 1) | {s['plan_top1']:.0%} |",
        f"| Plan recall (expected section in plan) | {s['plan_recall']:.0%} |",
        f"| Off-topic goals ending in no_match | {s['off_topic_no_match']:.0%} |",
        f"| Accepted questions per step | {s['questions_per_step']:.2f} |",
        f"| Steps with no accepted question | {s['empty_step_rate']:.0%} |",
        f"| Average generate-verify attempts | {s['avg_attempts']:.2f} |",
        f"| Grounding (accepted questions backed by the notes) | {s['grounding_rate']:.0%} |",
        "",
        "Rejection reasons: " + (", ".join(f"{k} ({v})" for k, v in result["rejection_reasons"].items()) or "none"),
        "",
        "| Goal | Expected | Plan | Accepted |",
        "| --- | --- | --- | --- |",
    ]
    for r in result["rows"]:
        mark = "ok" if (r["top1"] if r["expected_section"] else r["status"] == "no_match") else "MISS"
        lines.append(f"| {r['goal']} | {r['expected_section'] or '(off-topic)'} | {', '.join(r['plan']) or '-'} ({mark}) | {r['accepted']} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    result = evaluate()
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "latest.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    (RESULTS / "report.md").write_text(report(result), encoding="utf-8")
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
