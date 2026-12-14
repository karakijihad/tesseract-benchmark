"""What every harness adapter returns, and the shared process plumbing."""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

#: Variables a CLI needs to start on Windows, macOS or Linux. Nothing else from the
#: caller's environment reaches a trial: no other key, no personal setting.
_PASS_THROUGH = (
    "PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "TEMP", "TMP",
    "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA",
    "PROGRAMFILES", "PROGRAMFILES(X86)", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE",
    "OS", "HOME", "USER", "USERNAME", "LANG", "TERM",
)


@dataclass
class Outcome:
    """One trial as the harness reported it. Unknown numbers stay None, never guessed.

    infra_error: the harness never got a fair start (a missing key, a failed login, a
    crashed adapter). Such a trial is shown apart and left out of the success rate.
    """
    exit_code: int | None = None
    wall_s: float = 0.0
    cost_usd: float | None = None
    tokens_in: int | None = None
    tokens_cached: int | None = None
    tokens_out: int | None = None
    tool_calls: int | None = None
    turns: int | None = None
    timed_out: bool = False
    over_cap: bool = False
    infra_error: bool = False
    error: str = ""
    extra: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Trial:
    instruction: str
    workdir: Path
    home: Path
    model: str
    effort: str
    time_limit_s: int
    cost_cap_usd: float
    log: Path


def clean_env(**extra: str) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k.upper() in _PASS_THROUGH}
    env.update(extra)
    return env


def resolve(program: str) -> list[str]:
    """The argv prefix that starts a program. An npm `.cmd` shim is replaced by node and the
    script it names, so arguments with spaces are passed as they are, not re-parsed by cmd."""
    found = shutil.which(program)
    if not found:
        raise FileNotFoundError(f"{program} is not on PATH")
    if os.name == "nt" and found.lower().endswith((".cmd", ".bat")):
        text = Path(found).read_text(encoding="utf-8", errors="replace")
        script = re.search(r'"%(?:~?dp0%?|dp0%)\\?([^"]+\.js)"', text)
        node = shutil.which("node")
        if script and node:
            return [node, str(Path(found).parent / script.group(1))]
        return ["cmd", "/s", "/c", found]
    return [found]


def _kill_tree(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True)
    else:
        try:
            os.killpg(pid, 9)
        except OSError:
            pass


async def run_process(argv: list[str], *, stdin: str, cwd: Path, env: dict[str, str],
                      timeout_s: int, log: Path) -> tuple[int | None, float, bool]:
    """Run argv, feed stdin, write stdout and stderr to log. Returns (exit, seconds, timed_out)."""
    log.parent.mkdir(parents=True, exist_ok=True)
    # The input is a file, not a pipe written after the start: under parallel load a
    # pipe can be read before the parent writes it, and a CLI then sees no input.
    feed = log.with_suffix(".input.txt")
    feed.write_text(stdin, encoding="utf-8")
    start = time.monotonic()
    with log.open("wb") as sink, feed.open("rb") as source:
        proc = await asyncio.create_subprocess_exec(
            *argv, cwd=str(cwd), env=env, stdin=source,
            stdout=sink, stderr=subprocess.STDOUT,
            start_new_session=(os.name != "nt"))
        try:
            await asyncio.wait_for(proc.wait(), timeout_s)
            timed_out = False
        except asyncio.TimeoutError:
            _kill_tree(proc.pid)
            await proc.wait()
            timed_out = True
    return proc.returncode, time.monotonic() - start, timed_out


def version_of(argv: list[str]) -> str:
    try:
        out = subprocess.run(argv + ["--version"], capture_output=True, timeout=60)
        return out.stdout.decode("utf-8", "replace").strip().splitlines()[0]
    except (OSError, subprocess.SubprocessError, IndexError):
        return "unknown"
