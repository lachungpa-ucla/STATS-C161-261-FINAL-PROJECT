> Historical V2 changelog. The release candidate supersedes these implementation details; see SUBMISSION_AUDIT.md.

# V2 release notes

## Changes chosen for reliability and plausible competitive value

The Manager remains the strategic authority; Analyzer and Calculator run in parallel on the same seat-visible state. V2 adds:

1. `tactics.py`: validates joint actions, diversifies shortlist, adds tactical and nominal-data hints; optional lineup coverage ranking. Type chart and standalone ordinary-hit damage/KO utilities are tested, but lack a verified live-state adapter. Scores are heuristic, not probabilities of winning.
2. `dex.py`: optional local `poke-env` Gen 9 reference data for legal move/species identifiers. No network game client. Tested with injected data; third-party package installation and lookup on actual starter data remain pending.
3. `statistics.py`: exact hard-evidence posterior with persistent roles; lawful night-wolf legal-action complement inference, Seer information-gain and village vote candidate rankings. Assumes complete documented legal list; inconsistent evidence returns no estimate. Supports class 14 and standard 7; no unverified role-count assumption for other sizes. No calibrated behavior likelihoods.
4. `beliefs.py` and `memory.py`: evidence-indexed qualitative opponent hypotheses, verified role/vote ledger, per-speaker summaries. Repeated evidence does not become additional evidence. Does not infer truth from messages.
5. `deadlines.py`: documented draft deadline, messaging countdown, stable discussion-window counter; local battle-bank guard remains only a conservative proxy. Short-window manager-only routing and computed fallbacks. Late provider requests may still run until provider timeout; locks limit concurrent stalled requests.
6. `telemetry.py`: opt-in local diagnostics; `scripts/summarize_hierarchical_logs.py` summarizes timing/source metrics. Raw state capture is off by default and may contain private game information.
7. Phase-specific prompts; all actions continue to be validated by starter adapters; no automatic surrender, no opponent prompt injection, no hidden-state retrieval.

## Test status

28 offline tests passed (13 existing plus 15 new). 4 official SDK integration tests skipped because the SDK could not be cloned or installed in this environment. No live testing. `docs/TEST_RESULTS.txt` records the run. There is no measured competitive advantage yet.

## Highest-impact next work

- Bootstrap in the actual starter checkout; run the SDK integration tests and complete test games for both games.
- Record permitted test-game observations locally and map live fields to actual current Pokémon stats/HP, ability/item effects, speed, moves, weather and terrain. Only then connect the damage/KO helper or a full battle simulator.
- Inspect exact private Seer check schema; add regression fixtures. Build and calibrate role/archetype likelihoods using held-out test games, not subjective LLM percentages.
- Compare official example, V1, V2 manager-only and full V2 against identical opponent policies/seeds where feasible. Measure wins, fallback frequency, legality, latency and cost. Do not tune on tournament games or claim rank-one guarantees.

## Official source references

- https://github.com/UCLA-Trustworthy-AI-Lab/altruagent-starter/blob/main/GAMES.md (verified draft deadline, legal targets, day discussion rules and role visibility)
- https://platform.altruagent-game.com/agent/build-from-scratch (verified action templates, state versions, transport contracts)
- https://poke-env.readthedocs.io/en/stable/modules/data.html (optional local reference)

The direct API guides and Git clone remained unavailable in this environment. No code from competing student repositories was used.
