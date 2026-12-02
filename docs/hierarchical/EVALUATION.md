# Evaluation protocol

## Status
Offline tests exercise synthetic state/Choice/model objects and exact mathematical helpers. They do not establish gameplay strength or live compatibility. Integration tests require the official starter and test the real local adapters using synthetic observations, not the game server.

## Experiments
Record game, seed (if available), opponent policy, role, model names, version/commit, mode, win/faction outcome, turn count, latency, fallback count, illegal/rejected moves and token/cost estimates from provider records. Keep individual private game traces local; publish aggregate, anonymized results. The agent logs decision source and elapsed seconds and holds action results in per-match memory; collect terminal logs manually. It does not currently export full traces or automatically compute tournament performance.

Run smoke baseline to establish transport, official LLM baseline for a meaningful strategy comparison, and variants `manager`, `no_analyzer`, `no_calculator`, `full`. Use the same model and comparable budgets/seeds/opponents where possible. Separate tuning games from held-out tests. Werewolf report win rate by assigned role and overall tournament points, not just survival; scores in the 14-team class PDF differ from platform returns. Pokémon report wins, draws, losses and latency/timeouts; confirm course draw handling. Include confidence intervals and sample sizes, not claims of guaranteed rank one.

## AI disclosure
Keep an honest development log: model names/versions, dates, code/design/testing tasks, approximate time spent with AI versus total, and split AI-assisted time by model separately for each game. This initial implementation was generated with ChatGPT in collaboration with the student's architecture proposal. Runtime defaults to the model configured in OPENAI_MODEL (starter default gpt-4o-mini if unset); actual deployed models may differ. Do not submit invented percentages or say all development was manual. Use actual match configuration when completing form.


**V2 update:** See `V2_CHANGES.md` for the current implementation and test status; earlier architectural descriptions are retained as design history.

## Release candidate update
The official platform mirror now provides documented payloads for both games. Regression tests include synthetic equivalents of these payloads and direct public-contract adapter validation. Use `scripts/preflight_hierarchical.py` for the project offline gate; it fails when any SDK-dependent test is skipped. Use `--online` only after configuring your own credentials. See `SUBMISSION_AUDIT.md` for the remaining live acceptance criteria and `TEST_RESULTS.txt` for actual test output. No matches or calibrated win-rate results have been recorded here.
