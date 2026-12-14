"""OpenAI Codex CLI, headless, as a fresh instance.

Each trial gets its own empty CODEX_HOME (outside the repo and outside the system temp
folder, which Codex refuses), logged in with the API key through stdin, so the key is in
no environment variable the agent can read. `--ignore-user-config --ephemeral` keep any
earlier session, memory or setting out. Approvals and the sandbox are bypassed: the
trial runs in a throwaway folder.

Codex has no spending limit of its own, so the cost cap is applied after the run: a
trial that spent more than the cap fails. Cost comes from config/models.toml.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess

from bench.harness.base import Outcome, Trial, clean_env, resolve, run_process, version_of
from bench.prices import cost_of

NAME = "codex"
KEY = "OPENAI_API_KEY"
TOOL_ITEMS = {"command_execution", "file_change", "mcp_tool_call", "web_search"}


def version() -> str:
    return version_of(resolve("codex"))


async def run(trial: Trial) -> Outcome:
    key = os.environ.get(KEY)
    if not key:
        return Outcome(infra_error=True, error=f"{KEY} is not set")
    home = trial.home
    home.mkdir(parents=True, exist_ok=True)
    env = clean_env(CODEX_HOME=str(home))
    try:
        login = await asyncio.to_thread(
            subprocess.run, resolve("codex") + ["login", "--with-api-key"], input=key.encode(),
            env=env, capture_output=True, timeout=120)
        if login.returncode != 0:
            return Outcome(infra_error=True, error="codex login failed: "
                           + login.stderr.decode("utf-8", "replace")[-300:])
        argv = resolve("codex") + [
            "exec", "--json", "--model", trial.model, "--skip-git-repo-check", "--ephemeral",
            "--ignore-user-config", "--dangerously-bypass-approvals-and-sandbox",
            "-C", str(trial.workdir),
        ]
        if trial.effort:
            argv += ["-c", f"model_reasoning_effort={trial.effort}"]
        argv.append("-")
        exit_code, wall, timed_out = await run_process(
            argv, stdin=trial.instruction, cwd=trial.workdir, env=env,
            timeout_s=trial.time_limit_s, log=trial.log)
    finally:
        shutil.rmtree(home, ignore_errors=True)
    out = Outcome(exit_code=exit_code, wall_s=wall, timed_out=timed_out)
    tools = turns = t_in = t_cached = t_out = 0
    saw_turn = False
    for line in trial.log.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.get("type")
        if kind == "item.completed" and (event.get("item") or {}).get("type") in TOOL_ITEMS:
            tools += 1
        elif kind == "turn.completed":
            saw_turn = True
            usage = event.get("usage") or {}
            turns += 1
            t_in += int(usage.get("input_tokens") or 0)
            t_cached += int(usage.get("cached_input_tokens") or 0)
            t_out += int(usage.get("output_tokens") or 0)
        elif kind in ("error", "turn.failed"):
            out.error = json.dumps(event)[:300]
    out.tool_calls = tools
    if saw_turn:
        out.turns, out.tokens_in, out.tokens_cached, out.tokens_out = turns, t_in, t_cached, t_out
        out.cost_usd = cost_of(trial.model, t_in, t_cached, t_out)
    if out.cost_usd is not None and out.cost_usd > trial.cost_cap_usd:
        out.over_cap = True
        out.error = out.error or f"spent ${out.cost_usd:.3f}, over the ${trial.cost_cap_usd} cap"
    if timed_out:
        out.error = out.error or f"ran past {trial.time_limit_s} s"
    if not saw_turn and not timed_out and tools == 0:
        out.infra_error = True
        out.error = out.error or "Codex produced no turn (see its log)"
    return out
