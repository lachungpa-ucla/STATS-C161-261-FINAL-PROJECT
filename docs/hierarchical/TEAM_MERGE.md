# Merged team implementation (release candidate)

## Source attribution and scope

This decision-layer overlay extends the latest `altruagent_target_publish` release. The user originated the Manager–Opponent Analyzer–Move Approach Calculator design; teammates provided Pokémon and Werewolf implementations. ChatGPT adapted them and added regression tests. Original teammate Python source, role tests and report script are archived under `docs/contributions/` (a Colab URL was omitted for public distribution). The uploaded CPython 3.14 bytecode is not used, imported, or distributed. The starter SDK and provider are assembled separately by bootstrap; no actual GitHub checkout or live match was accessible in the authoring environment.

## Integration map

| Source | Live integration | Adaptation |
|---|---|---|
| `pokemon_agent.py`: type chart, STAB, spread analysis | `agent/hierarchical/team_pokemon.py`, `dex.py`, `tactics.py` | Reuse existing Gen 9 type chart; normalized species IDs; use live move metadata, no fake HP or exact damage. Nominal power and spread warnings feed all LLMs; ordinal spread/lineup adjustments feed fallback. |
| Pokémon lineup and battle guidance | `prompts.py`, `team_pokemon.py` | Fake Out eligibility, Intimidate, speed control, team coverage, balanced offense, protect/switch, and focus fire; not mandatory actions. Preserve official joint action adapter. |
| `werewolf_agent.py`: state and opponent heuristics | `team_werewolf.py`, `memory.py` | Canonical seat map; completed public vote history; public role claims, accusation/defense patterns, plurality agreement and explicit inconsistencies. Bounded ordinal hints, not calibrated role probabilities; no claim treated as fact. |
| Werewolf role strategy and Seer policy | `team_werewolf.py`, `prompts.py` | Advisory disclosure policy based on actual checks and public claims; never auto-reveal or force a suspect vote. No Doctor in this game. Night wolf candidates ranked by claimed information/influence. |
| `test_roles.py`, `make_report.py` | `docs/contributions/` | Preserve standalone tests/report as historical mock harness, not the live merged agent or benchmark. |

## Why some logic is intentionally not copied verbatim

- Pokémon official doubles action templates use integer target IDs including `0` for no explicit target, disallow two passes, and prevent switching both slots into the same reserve. Keep our existing validated adapter instead of a second SDK-dependent adapter. Beneficial ally-targeting moves remain available. Unknown types/HP remain unknown. Effective power ignores actual attack/defense, field modifiers, spread damage, abilities, items and many other effects; it is not KO probability. Base Speed is not actual Speed.
- Werewolf: no Doctor exists; initial night is peaceful; day votes are hidden until completion; ties mean no elimination; three consecutive no-elimination days end in a wolf win. Teammate mock harness kills on night 1, broadcasts votes before the tally, and resolves a tied plurality by ordering. It also does not accurately implement all stalling rules. Do not use its win rates as competitive evidence. Its unit tests are tests of the original standalone policy only.
- The original Werewolf code forces some choices based on a declared suspect, and forces a reveal in some cases. These are useful guidelines, not universal rules. In the merged agent the LLM retains authority over legal choices; a prior suspect may become less appropriate after new evidence. Avoid accidental private-role leakage. Do not accumulate past-game wolf identity as evidence about a newly random role. Cross-match persistent teammate memory is disabled in the live implementation.
- Current soft suspicion flags are not posterior probabilities; they only break close hard-evidence rankings. Hard-evidence model remains the uniform posterior over recognized consistent role assignments. A public role claim may be false or quoted; regex extraction is imperfect and observed-day associations can be incomplete. The LLM must interpret context.
- Existing tests and public server contracts take priority over teammate mock assumptions. The Manager may override computed scores and Calculator candidates; forced actions and timeouts still use validated fallbacks. No exact battle simulator or calibrated opponent policy is claimed.

## Official references reviewed for this merge

- https://platform.altruagent-game.com/skill/pokemon (VGC draft, preview, doubles contracts and clock)
- https://platform.altruagent-game.com/skill/werewolf (seat map, public votes, private roles, discussion, stalling)
- Course Final Project Tournament Rules (14 teams), AI Use in the Agent Tournament disclosure, original self-hosting instructions; course scoring overrides generic platform scoring for grading.

## Tests and launch

Use `MERGED_SETUP.md` in the package for the complete Git Bash workflow. After bootstrap, run `python scripts/preflight_hierarchical.py` using the checkout's virtual environment. It includes `test_team_merge.py` and requires the SDK checks to pass without skips. The merge-specific tests check actual prompt inputs, legal final Manager selections, spread warning, STAB, normalized roster IDs, role claim versus private evidence, completed vote flags, Seer reveal advice and role-aware fallback. The initial mock harness is not used by the live decision engine. Live testing and benchmark wins remain unverified.
