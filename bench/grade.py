"""Run a task's evaluator on a finished workspace.

A grader is `grade.py <workspace>`. It prints one JSON object on its last line:
  {"passed": true|false, "score": 0.0 to 1.0, "detail": "one line"}
and exits 0. Anything else (a crash, no JSON, a timeout) counts as a failed grade,
recorded with the reason, never as a pass.
"""

from __future__ import annotations

import asyncio
import json
import sys
from dataclasses import dataclass
from pathlib import Path

GRADE_TIMEOUT_S = 300


@dataclass(frozen=True)
class Grade:
    passed: bool
    score: float
    detail: str


async def grade(grader: Path, workspace: Path) -> Grade:
    proc = await asyncio.create_subprocess_exec(
        sys.executable, "-I", str(grader), str(workspace),
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, cwd=str(grader.parent))
    try:
        out, err = await asyncio.wait_for(proc.communicate(), GRADE_TIMEOUT_S)
    except asyncio.TimeoutError:
        proc.kill()
        return Grade(False, 0.0, f"grader ran past {GRADE_TIMEOUT_S} s")
    lines = [ln for ln in out.decode("utf-8", "replace").splitlines() if ln.strip()]
    if proc.returncode != 0 or not lines:
        tail = err.decode("utf-8", "replace").strip().splitlines()[-1:] or ["no output"]
        return Grade(False, 0.0, f"grader failed (exit {proc.returncode}): {tail[0]}")
    try:
        data = json.loads(lines[-1])
        score = float(data.get("score", 1.0 if data["passed"] else 0.0))
        return Grade(bool(data["passed"]), max(0.0, min(1.0, score)), str(data.get("detail", "")))
    except (ValueError, KeyError, TypeError) as exc:
        return Grade(False, 0.0, f"grader output unreadable: {exc}")
