"""Claude Code, headless, as a fresh instance.

`--bare` skips hooks, plugins, auto-memory and CLAUDE.md discovery, and authenticates
only with ANTHROPIC_API_KEY, so no earlier session or personal setting reaches the run.
The environment holds that key and the basics a CLI needs, nothing else.
Permissions are bypassed: the trial runs in a throwaway folder, as every harness does here.
`--max-budget-usd` stops the run at the task's cost cap.
"""

from __future__ import annotations

import json
import os

from bench.harness.base import Outcome, Trial, clean_env, resolve, run_process, version_of

NAME = "claude-code"
KEY = "ANTHROPIC_API_KEY"


def version() -> str:
    return version_of(resolve("claude"))


async def run(trial: Trial) -> Outcome:
    key = os.environ.get(KEY)
    if not key:
        return Outcome(infra_error=True, error=f"{KEY} is not set")
    argv = resolve("claude") + [
        "-p", "--bare", "--output-format", "stream-json", "--verbose",
        "--model", trial.model, "--dangerously-skip-permissions",
        "--no-session-persistence", "--setting-sources", "project",
        "--max-budget-usd", str(trial.cost_cap_usd),
    ]
    if trial.effort:
        argv += ["--effort", trial.effort]
    exit_code, wall, timed_out = await run_process(
        argv, stdin=trial.instruction, cwd=trial.workdir, env=clean_env(**{KEY: key}),
        timeout_s=trial.time_limit_s, log=trial.log)
    out = Outcome(exit_code=exit_code, wall_s=wall, timed_out=timed_out)
    saw_result = False
    tools = 0
    for line in trial.log.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "assistant":
            for block in (event.get("message") or {}).get("content") or []:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    tools += 1
        elif event.get("type") == "result":
            saw_result = True
            usage = event.get("usage") or {}
            out.cost_usd = event.get("total_cost_usd")
            out.turns = event.get("num_turns")
            out.tokens_in = sum(int(usage.get(k) or 0) for k in (
                "input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
            out.tokens_cached = int(usage.get("cache_read_input_tokens") or 0)
            out.tokens_out = int(usage.get("output_tokens") or 0)
            subtype = str(event.get("subtype") or "")
            if "budget" in subtype:
                out.over_cap = True
            if event.get("is_error"):
                out.error = str(event.get("result") or subtype or "error")[:300]
    out.tool_calls = tools
    if out.cost_usd is not None and out.cost_usd > trial.cost_cap_usd:
        out.over_cap = True
    if out.over_cap:
        out.error = out.error or f"stopped at the ${trial.cost_cap_usd} cap"
    if timed_out:
        out.error = out.error or f"ran past {trial.time_limit_s} s"
    if not saw_result and not timed_out and tools == 0:
        out.infra_error = True
        out.error = out.error or "Claude Code produced no result (see its log)"
    return out
