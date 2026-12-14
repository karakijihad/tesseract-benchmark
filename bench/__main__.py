"""python -m bench <command>

  doctor                      what is installed and which keys are set
  check  [--tasks ...]        prove every evaluator both ways
  run    --pair NAME [--tasks ...] [--trials 5] [--jobs 4] [--harness ...] [--label x]
  report RUN_DIR              the summary table for one run
  compare RUN_DIR RUN_DIR     the eval loop: what changed between two runs
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import tomllib
from pathlib import Path

from bench import report
from bench.harness import ADAPTERS
from bench.run import ROOT, check, new_run_id, run_all
from bench.task import find

KEYS = {"claude-code": "ANTHROPIC_API_KEY", "codex": "OPENAI_API_KEY"}


def _pairs() -> dict:
    return tomllib.loads((ROOT / "config" / "pairs.toml").read_text(encoding="utf-8"))["pairs"]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="bench")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor")
    c = sub.add_parser("check")
    c.add_argument("--tasks", nargs="*")
    r = sub.add_parser("run")
    r.add_argument("--pair", required=True)
    r.add_argument("--tasks", nargs="*")
    r.add_argument("--harness", nargs="*", help="only these harnesses of the pair")
    r.add_argument("--trials", type=int, default=5)
    r.add_argument("--jobs", type=int, default=4)
    r.add_argument("--label", default="")
    rp = sub.add_parser("report")
    rp.add_argument("run_dir", type=Path)
    cp = sub.add_parser("compare")
    cp.add_argument("before", type=Path)
    cp.add_argument("after", type=Path)
    args = p.parse_args(argv)

    if args.cmd == "doctor":
        for name, adapter in ADAPTERS.items():
            key = KEYS.get(name)
            state = "" if not key else (f"{key} set" if os.environ.get(key) else f"{key} MISSING")
            print(f"{name:12} {adapter.version():40} {state}")
        return 0
    if args.cmd == "check":
        problems = asyncio.run(check(find(ROOT / "tasks", args.tasks)))
        print("\n".join(problems) or "every evaluator passes its solution and fails the empty workspace")
        return 1 if problems else 0
    if args.cmd == "run":
        pair = _pairs()[args.pair]
        harnesses = [h for h in pair["harnesses"] if not args.harness or h in args.harness]
        tasks = find(ROOT / "tasks", args.tasks)
        if not tasks:
            print("no tasks matched", file=sys.stderr)
            return 2
        run_dir = asyncio.run(run_all(tasks, harnesses, pair["model"], pair.get("effort", ""),
                                      args.trials, args.jobs, new_run_id(args.label or args.pair)))
        print(report.summary(run_dir))
        return 0
    if args.cmd == "report":
        print(report.summary(args.run_dir))
        return 0
    if args.cmd == "compare":
        print(report.compare(args.before, args.after))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
