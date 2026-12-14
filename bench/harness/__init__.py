"""The harness adapters, by name."""

from bench.harness import claude_code, codex, tesseract

ADAPTERS = {m.NAME: m for m in (tesseract, claude_code, codex)}
