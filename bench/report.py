"""Summaries and the eval loop's comparison.

A success rate is shown with its Wilson 95% interval. Two results differ only when
their intervals do not overlap; anything else is reported as within noise.
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path

Z = 1.96


def wilson(passed: int, n: int) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = passed / n
    centre = (p + Z * Z / (2 * n)) / (1 + Z * Z / n)
    half = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / (1 + Z * Z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def _mean(values: list) -> float | None:
    vals = [v for v in values if v is not None]
    return sum(vals) / len(vals) if vals else None


def load(run_dir: Path) -> list[dict]:
    path = run_dir / "results.jsonl"
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def cells(rows: list[dict]) -> dict[tuple[str, str], dict]:
    """One cell per (task, harness).

    A trial with a setup error (missing key, failed login, crashed adapter) never had a fair
    start: it is counted apart, not in the success rate. `pin` holds what must match for two
    runs to be compared: model, effort, task version and harness version.
    """
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in rows:
        groups[(f"{r['suite']}/{r['task']}", r["harness"])].append(r)
    out = {}
    for key, rs in groups.items():
        fair = [r for r in rs if not r.get("infra_error")]
        n, passed = len(fair), sum(1 for r in fair if r["passed"])
        lo, hi = wilson(passed, n)
        out[key] = {"n": n, "passed": passed, "rate": passed / n if n else 0.0, "lo": lo, "hi": hi,
                    "all_passed": n > 0 and passed == n,
                    "cost": _mean([r["cost_usd"] for r in fair]),
                    "wall": _mean([r["wall_s"] for r in fair]),
                    "tools": _mean([r["tool_calls"] for r in fair]),
                    "setup_errors": len(rs) - n,
                    "pin": sorted({(r["model"], r["effort"], r["task_version"], r["harness_version"])
                                   for r in rs})}
    return out


def _fmt(v: float | None, spec: str) -> str:
    return "-" if v is None else format(v, spec)


def summary(run_dir: Path) -> str:
    meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    lines = [f"# Run {meta['run_id']}", "",
             f"Model `{meta['model']}`, effort `{meta['effort']}`, {meta['trials']} trials per task, "
             f"{meta['jobs']} at once.", "",
             "Harnesses: " + ", ".join(f"{h} ({v})" for h, v in meta["harnesses"].items()), "",
             "| Task | Harness | Passed | Rate (95% interval) | All trials | Cost $ | Time s | Tool calls | Setup errors |",
             "|---|---|---|---|---|---|---|---|---|"]
    for (task, harness), c in sorted(cells(load(run_dir)).items()):
        lines.append(f"| {task} | {harness} | {c['passed']}/{c['n']} | {c['rate']:.0%} "
                     f"({c['lo']:.0%} to {c['hi']:.0%}) | {'yes' if c['all_passed'] else 'no'} | "
                     f"{_fmt(c['cost'], '.4f')} | {_fmt(c['wall'], '.1f')} | {_fmt(c['tools'], '.1f')} | "
                     f"{c['setup_errors']} |")
    text = "\n".join(lines) + "\n"
    (run_dir / "summary.md").write_text(text, encoding="utf-8")
    return text


def compare(before: Path, after: Path) -> str:
    """The eval loop's verdict: per task and harness, better, worse, or within noise."""
    a, b = cells(load(before)), cells(load(after))
    lines = [f"# {before.name} -> {after.name}", "",
             "| Task | Harness | Before | After | Verdict | Cost $ before -> after |",
             "|---|---|---|---|---|---|"]
    for key in sorted(set(a) | set(b)):
        if key not in a or key not in b:
            lines.append(f"| {key[0]} | {key[1]} | {'-' if key not in a else 'ran'} | "
                         f"{'-' if key not in b else 'ran'} | not in both | |")
            continue
        x, y = a[key], b[key]
        if x["pin"] != y["pin"]:
            verdict = "not comparable (model, effort or a version differs)"
        elif not x["n"] or not y["n"]:
            verdict = "no fair trials"
        elif y["lo"] > x["hi"]:
            verdict = "better"
        elif y["hi"] < x["lo"]:
            verdict = "worse"
        else:
            verdict = "within noise"
        lines.append(f"| {key[0]} | {key[1]} | {x['passed']}/{x['n']} | {y['passed']}/{y['n']} | "
                     f"{verdict} | {_fmt(x['cost'], '.4f')} -> {_fmt(y['cost'], '.4f')} |")
    return "\n".join(lines) + "\n"
