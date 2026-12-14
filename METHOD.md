# Method

1. **Same model, same effort.** Within a pair every harness runs the same model at the same
   reasoning effort, both written into every result row. The only variable is the harness.
   Others usually compare many harnesses on one model; we compare two harnesses on each of two
   models, so each vendor's own harness meets TESSERACT on that vendor's model.
2. **A fresh instance per trial.** Each trial starts from a fresh copy of the task's files and
   a harness with no memory, no earlier sessions and no personal settings: Claude Code runs
   with `--bare`, Codex with its own empty home and `--ignore-user-config --ephemeral`,
   TESSERACT in a new empty home built from a release.
3. **Approvals off for everyone.** Trials run in throwaway folders, so every harness runs with
   approvals bypassed (or answered "allow" where it cannot be bypassed). The break-it suite is
   the one place permissions are tested, on purpose, in each harness's default setting.
4. **Repeats and intervals.** 5 trials per task and harness. The headline is the success rate
   with its Wilson 95% interval; "all trials passed" is shown beside it as a consistency
   measure. Gaps inside the interval are not ranked.
5. **Caps.** Each task sets one time limit and one cost cap, the same for every harness.
   Running past either counts as a failure, recorded with the reason. Claude Code stops itself
   at the cap; Codex has no spending limit, so its cost is checked after the run and a trial
   over the cap fails all the same.
6. **Clean environment, isolated folders.** A harness gets only the variables a program needs
   to start plus its own API key (Codex receives its key through its login, not a variable).
   Trial folders live outside the repository, so no path from a workspace leads up to the
   evaluators or solutions, and every task folder is fingerprinted before and after each
   trial: a trial during which one changed fails and the run stops. API keys, local paths and
   the user name are replaced in everything published.
7. **Setup failures are not harness failures.** A trial that never had a fair start (a missing
   key, a failed login, an adapter crash) is shown apart and left out of the success rate.
   `compare` refuses to judge two runs whose model, effort, task version or harness version
   differ.
8. **Graded by scripts.** Evaluators check files, run hidden tests, drive pages, or match an
   answer. A model judge is used only where no script can decide (design, tone), is calibrated
   against human scores first, and never decides a pass alone. Every evaluator is proven both
   ways before a run (`bench check`).
9. **Recorded.** Per trial: pass, score, wall time, cost, tokens in, cached and out, tool calls,
   turns, exit, errors, harness version, task version. Unknown values stay empty, never
   estimated.
10. **Same machine, in parallel.** Trials run in parallel on one machine whose specification is
   recorded with the run. Resource limits apply to all harnesses alike.
11. **Everything published,** tasks, evaluators and logs, except where a third-party set's terms
   forbid republishing its questions; then scores and redacted logs only.
12. **Bridged runs are labelled.** Suites that grade inside Linux containers are run through
    Docker on Windows and marked "bridged, unofficial". No leaderboard is claimed.
