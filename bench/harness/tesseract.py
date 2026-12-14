"""TESSERACT, as a fresh instance per trial.

Not wired yet. The adapter will start the app from a release build with a fresh home
(no memory, no earlier chats) on its own port, open one chat in the trial workspace,
send the instruction over the app's own window connection, answer any approval it asks
with "allow" (the same footing as the other harnesses, which run with approvals
bypassed), wait for the turn to end, and read cost, tokens and tool calls from the
app's own record.
"""

from __future__ import annotations

from bench.harness.base import Outcome, Trial

NAME = "tesseract"


def version() -> str:
    return "not wired"


async def run(trial: Trial) -> Outcome:
    return Outcome(infra_error=True, error="the TESSERACT adapter is not wired yet")
