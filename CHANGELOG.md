# Changelog

A result names the task version and harness version it ran on.

## 0.1.0

- The runner: parallel trials, a fresh instance per trial, results as JSON lines, summaries with
  95% intervals, and `compare` for before and after runs.
- Adapters for Claude Code and Codex CLI. The TESSERACT adapter is not wired yet.
- One task, `hello/hello-file`, to prove the runner end to end.
