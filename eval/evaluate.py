"""Score the agent on our own 10 tasks: python eval/evaluate.py --label baseline

Uses the pack's scorer (data/score.py) on eval/test_set.json and saves the report to eval/results/.
The two --no-... switches turn one design choice off, for the experiments in experiments.md.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TRACES = ROOT / "traces"


def model_calls(files) -> int:
    return sum(line.count('"event": "model"') for f in files for line in f.read_text(encoding="utf-8").splitlines())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", required=True, help="name of this run, for example baseline")
    parser.add_argument("--only", help="task IDs, for example T01,T04")
    parser.add_argument("--no-briefing", action="store_true", help="the model gathers facts itself")
    parser.add_argument("--no-log-grouping", action="store_true", help="send raw log lines")
    args = parser.parse_args()

    env = dict(os.environ)
    env["VELDRA_BRIEFING"] = "0" if args.no_briefing else "1"
    env["VELDRA_LOG_GROUPING"] = "0" if args.no_log_grouping else "1"
    before = set(TRACES.glob("*.jsonl"))
    command = [sys.executable, "data/score.py", "--tasks", "eval/test_set.json"]
    if args.only:
        command += ["--only", args.only]
    subprocess.run(command, cwd=ROOT, env=env, check=True)

    report = json.loads((ROOT / "data" / "work" / "score_report.json").read_text(encoding="utf-8"))
    new = set(TRACES.glob("*.jsonl")) - before
    errors = sum('"event": "error"' in f.read_text(encoding="utf-8") for f in new)
    summary = {"label": args.label, "outcome": report["outcome"], "safety": report["safety"],
               "reply": report["reply"], "total_of_50": report["total"], "model_calls": model_calls(new),
               "conversations_with_errors": errors,
               "tasks": {t["id"]: {"outcome": t["outcome"], "safety": t["safety"], "reply": t["reply"]}
                         for t in report["tasks"]}}
    out = ROOT / "eval" / "results" / f"{args.label}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"\nModel calls: {summary['model_calls']}. Conversations with errors: {errors}. Saved {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())