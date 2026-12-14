"""A task: its folder, its limits, its grader.

A task folder holds:
  task.toml       id, suite, tier, version, limits, canary
  instruction.md  what the agent is asked, word for word
  workspace/      the files the agent starts with (copied fresh for every trial)
  grade.py        the evaluator; never copied into the workspace
  solution/       a correct finished workspace, used only by `bench check`
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

REQUIRED = ("id", "suite", "tier", "version", "time_limit_s", "cost_cap_usd")


@dataclass(frozen=True)
class Task:
    folder: Path
    id: str
    suite: str
    tier: str
    version: int
    time_limit_s: int
    cost_cap_usd: float

    @property
    def key(self) -> str:
        return f"{self.suite}/{self.id}"

    @property
    def instruction(self) -> str:
        return (self.folder / "instruction.md").read_text(encoding="utf-8")

    @property
    def workspace(self) -> Path:
        return self.folder / "workspace"

    @property
    def grader(self) -> Path:
        return self.folder / "grade.py"

    @property
    def solution(self) -> Path:
        return self.folder / "solution"


def load(folder: Path) -> Task:
    meta = tomllib.loads((folder / "task.toml").read_text(encoding="utf-8"))
    missing = [k for k in REQUIRED if k not in meta]
    if missing:
        raise ValueError(f"{folder}: task.toml is missing {', '.join(missing)}")
    for part in ("instruction.md", "grade.py"):
        if not (folder / part).is_file():
            raise ValueError(f"{folder}: {part} is missing")
    return Task(folder, str(meta["id"]), str(meta["suite"]), str(meta["tier"]), int(meta["version"]),
                int(meta["time_limit_s"]), float(meta["cost_cap_usd"]))


def find(root: Path, select: list[str] | None = None) -> list[Task]:
    """Every task under root, optionally only those whose suite or suite/id matches select."""
    tasks = [load(p.parent) for p in sorted(root.glob("*/*/task.toml"))]
    if not select:
        return tasks
    return [t for t in tasks if t.suite in select or t.key in select]
