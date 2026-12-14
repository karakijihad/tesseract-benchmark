# tesseract-benchmark

The same model, run in different agent harnesses, on the same tasks, graded by scripts.
The question it answers: with the model held fixed, how much does the harness change the
result, the cost and the time?

| Pair | Model | Harnesses |
|---|---|---|
| `sonnet` | Claude Sonnet | TESSERACT, Claude Code |
| `luna` | OpenAI gpt-6-luna | TESSERACT, Codex CLI |

How a comparison is made fair is in [METHOD.md](METHOD.md). Every number we publish links to
the trial it came from, with the harness's own log.

## Run it

Needs Python 3.12 or later (no other packages), the harness CLIs on PATH, and the API keys in
the environment: `ANTHROPIC_API_KEY` for Claude Code, `OPENAI_API_KEY` for Codex.

```
python -m bench doctor                          # what is installed, which keys are set
python -m bench check                           # every evaluator passes its solution, fails the empty workspace
python -m bench run --pair luna --tasks hello   # 5 trials per task and harness, 4 at once
python -m bench report results/runs/<run_id>    # the table again
python -m bench compare results/runs/<a> results/runs/<b>   # what changed between two runs
```

`run` takes `--trials`, `--jobs` (how many trials run at once), `--harness` (only some
harnesses of the pair) and `--label`. Trial folders are written outside the repository, to
`TESSERACT_BENCH_SCRATCH` if set, else a `tesseract-benchmark` folder in your local app data.

## What is here

```
bench/                 the runner, the evaluator call, reports (standard library only)
bench/harness/         one adapter per harness: the exact command, flags and how its output is read
config/pairs.toml      which model each pair runs, and in which harnesses
config/models.toml     prices, for harnesses that report tokens but not dollars
tasks/<suite>/<id>/    task.toml, instruction.md, workspace/, grade.py, solution/
results/runs/<run_id>/ run.json, results.jsonl, summary.md, logs/
```

## A task

`instruction.md` is given to the harness word for word. `workspace/` is copied fresh for every
trial. `grade.py <workspace>` is the evaluator: it prints `{"passed": ..., "score": ..., "detail": ...}`
and is never copied into the workspace. Evaluators judge content, not the platform's file habits: a byte order mark and Windows line endings are accepted. `solution/` is a correct finished workspace; `check`
proves the evaluator passes it and fails the untouched workspace. `task.toml` holds the time
limit, the cost cap (the same for every harness) and a canary string so the task can be found
if it ever leaks into training data.

## The eval loop

Change one thing (a prompt, a tool's text, a harness version), run the same tasks again, and
`compare` the two runs. A difference counts only when the two 95% intervals do not overlap;
everything else is reported as within noise.

## Licence

MIT. Third-party task sets keep their own licences, noted in their folders.
