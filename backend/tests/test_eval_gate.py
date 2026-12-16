"""Quality gate: runs the full step-by-step evaluation and fails the build if the agent gets worse."""

import importlib.util
from pathlib import Path

RUN_EVAL = Path(__file__).resolve().parents[2] / "eval" / "run_eval.py"


def test_agent_quality_gate():
    spec = importlib.util.spec_from_file_location("run_eval", RUN_EVAL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    summary = module.evaluate()["summary"]
    assert summary["grounding_rate"] == 1.0
    assert summary["off_topic_no_match"] == 1.0
    assert summary["plan_recall"] == 1.0
    assert summary["plan_top1"] >= 0.85
    assert summary["empty_step_rate"] <= 0.1
