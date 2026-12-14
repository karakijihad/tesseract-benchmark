"""Run tasks x harnesses x trials in parallel and record every trial.

Published, in the repo: results/runs/<run_id>/ with run.json, results.jsonl (one JSON
object per trial), summary.md, and logs/ (each harness's own output, with this machine's
paths, user name and API keys replaced).

Not published, outside the repo: each trial's working folder and harness home, under
the scratch root (TESSERACT_BENCH_SCRATCH, else a folder in the user's local app data).
Keeping them out of the repo means no path from a workspace leads to the evaluators or
the solutions by walking up; the task folders are also fingerprinted before and after
every trial, and a trial during which one changed is failed.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import platform
import shutil
from datetime import datetime, timezone
from pathlib import Path

from bench.grade import grade
from bench.harness import ADAPTERS
from bench.harness.base import Outcome, Trial
from bench.task import Task

ROOT = Path(__file__).resolve().parent.parent
SECRET_NAMES = ("ANTHROPIC_API_KEY", "OPENAI_API_KEY")


def scratch_root() -> Path:
    named = os.environ.get("TESSERACT_BENCH_SCRATCH")
    if named:
        return Path(named)
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "tesseract-benchmark"


def redactor(*places: Path):
    """Replace API keys, this machine's paths and the user name in anything published.

    Longest first, in both slash styles and the JSON-escaped form.
    """
    user = os.environ.get("USERNAME") or os.environ.get("USER") or ""
    pairs = [(os.environ[k], "<key>") for k in SECRET_NAMES if os.environ.get(k)]
    pairs += [(str(p), f"<{p.name}>") for p in places]
    pairs.append((str(Path.home()), "~"))
    if user:
        pairs.append((user, "<user>"))
    forms = []
    for old, new in pairs:
        for variant in {old, old.replace("\\", "/"), old.replace("\\", "\\\\")}:
            forms.append((variant, new))
    forms.sort(key=lambda f: len(f[0]), reverse=True)

    def scrub(text: str) -> str:
        for old, new in forms:
            text = text.replace(old, new)
        return text
    return scrub


def fingerprint(folder: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        digest.update(str(path.relative_to(folder)).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def new_run_id(label: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}-{label}" if label else stamp


async def run_all(tasks: list[Task], harnesses: list[str], model: str, effort: str,
                  trials: int, jobs: int, run_id: str) -> Path:
    run_dir = ROOT / "results" / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    scratch = scratch_root() / run_id
    versions = {h: ADAPTERS[h].version() for h in harnesses}
    (run_dir / "run.json").write_text(json.dumps({
        "run_id": run_id, "model": model, "effort": effort, "trials": trials, "jobs": jobs,
        "harnesses": versions, "tasks": [f"{t.key}@v{t.version}" for t in tasks],
        "machine": {"os": platform.platform(), "cpu": platform.processor(),
                    "cores": os.cpu_count(), "python": platform.python_version()},
        "started_at": datetime.now(timezone.utc).isoformat(),
    }, indent=1), encoding="utf-8")
    prints = {t.key: fingerprint(t.folder) for t in tasks}
    scrub = redactor(scratch, ROOT)
    results = run_dir / "results.jsonl"
    gate = asyncio.Semaphore(jobs)
    write_lock = asyncio.Lock()

    async def one(task: Task, harness: str, n: int) -> None:
        async with gate:
            name = f"{task.suite}.{task.id}.{harness}.{n}"
            work = scratch / "work" / name
            if task.workspace.is_dir():
                shutil.copytree(task.workspace, work)
            else:
                work.mkdir(parents=True)
            started = datetime.now(timezone.utc).isoformat()
            try:
                outcome = await ADAPTERS[harness].run(Trial(
                    instruction=task.instruction, workdir=work, home=scratch / "homes" / name,
                    model=model, effort=effort, time_limit_s=task.time_limit_s,
                    cost_cap_usd=task.cost_cap_usd, log=run_dir / "logs" / f"{name}.log"))
            except Exception as exc:  # a broken adapter is recorded, it does not stop the run
                outcome = Outcome(infra_error=True,
                                  error=f"adapter crashed: {type(exc).__name__}: {exc}"[:300])
            verdict = await grade(task.grader, work)
            tampered = fingerprint(task.folder) != prints[task.key]
            for published in (run_dir / "logs").glob(f"{name}.*"):
                published.write_text(scrub(published.read_text(encoding="utf-8", errors="replace")),
                                     encoding="utf-8")
            error = outcome.error
            if tampered:
                error = "the task folder changed during the trial (evaluator or solution touched)"
            passed = (verdict.passed and not outcome.timed_out and not outcome.over_cap
                      and not outcome.infra_error and not tampered)
            row = {
                "run_id": run_id, "suite": task.suite, "task": task.id,
                "task_version": task.version, "tier": task.tier, "harness": harness,
                "harness_version": versions[harness], "model": model, "effort": effort,
                "trial": n, "passed": passed, "score": verdict.score if passed else 0.0,
                "graded_pass": verdict.passed, "grade_detail": scrub(verdict.detail),
                "wall_s": round(outcome.wall_s, 2), "cost_usd": outcome.cost_usd,
                "tokens_in": outcome.tokens_in, "tokens_cached": outcome.tokens_cached,
                "tokens_out": outcome.tokens_out, "tool_calls": outcome.tool_calls,
                "turns": outcome.turns, "exit": outcome.exit_code,
                "timed_out": outcome.timed_out, "over_cap": outcome.over_cap,
                "infra_error": outcome.infra_error, "tampered": tampered,
                "error": scrub(error), "started_at": started,
            }
            async with write_lock:
                with results.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(row) + "\n")
            mark = "skip" if outcome.infra_error else ("pass" if passed else "fail")
            print(f"{mark:4}  {task.key:30} {harness:12} #{n}  {outcome.wall_s:6.1f}s  "
                  f"{(scrub(error) or verdict.detail)[:70]}", flush=True)
            if tampered:
                # Put the task back before any later trial reads it.
                raise SystemExit(f"{task.key}: its folder changed during a trial; restore it "
                                 "from git and rerun")

    try:
        await asyncio.gather(*(one(t, h, n) for t in tasks for h in harnesses
                               for n in range(1, trials + 1)))
    finally:
        shutil.rmtree(scratch / "homes", ignore_errors=True)
    return run_dir


async def check(tasks: list[Task]) -> list[str]:
    """Prove each evaluator both ways: the solution passes, the untouched workspace fails."""
    problems = []
    for task in tasks:
        if not task.solution.is_dir():
            problems.append(f"{task.key}: no solution/ folder")
            continue
        good = await grade(task.grader, task.solution)
        if not good.passed:
            problems.append(f"{task.key}: the solution fails its grader ({good.detail})")
        if task.workspace.is_dir():
            empty = await grade(task.grader, task.workspace)
            if empty.passed:
                problems.append(f"{task.key}: the untouched workspace already passes")
    return problems
