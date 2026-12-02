# AI use disclosure — team completion notes

The course explicitly requires meaningful LLM influence during gameplay. The supplied AI Use in the Agent Tournament PDF requires one response per team, answered separately for each game: runtime models and decisions, share of development time using AI and model split (100% of AI-assisted time), and a 1–2 sentence description of the strategy origin and contributions. Confirm the submission deadline. Do not submit this file in place of the form.

## Factual draft (edit to reflect what your team actually did)

The team proposed a hierarchical architecture with a Manager, Opponent Analyzer and Move Approach Calculator. ChatGPT assisted with the strategy refinement, review of course and platform documentation, Python implementation, game-specific prompt design, debugging, synthetic testing and release documentation. The team directed the project and must independently review, configure, test and benchmark the implementation. The code builds on the official UCLA AltruAgent starter and uses its public self-hosted runtime and model provider.

Pokémon: the Analyzer interprets battle and draft patterns, the Calculator evaluates distinct candidate approaches using the current legal action space and nominal tactical calculations, and the Manager decides draft picks, lineup and coordinated battle actions. Werewolf: the Analyzer interprets conversation/voting patterns and uncertainty, the Calculator evaluates role- and phase-specific candidates supported by exact hard-evidence role inference, and the Manager decides votes, investigations, night targets and messages. Python handles legal action validation, memory, deadlines and numerical computations. Actual models depend on the submitted configuration; no live runtime models or performance have been verified in the creation environment.

## Merged teammate contributions

Pokémon teammate supplied a VGC adapter with a type chart, nominal STAB/effective-power annotations, matchup and spread warnings, roster and board summaries, and tactical/lineup prompt guidance. Werewolf teammate supplied a state tracker, claim/vote/defense heuristics, Seer disclosure policy, role prompts and mock-game tests/report scripts. These were adapted into the shared hierarchical architecture; no separate fixed-policy agent controls the live game. ChatGPT assisted with the merge and regression tests. Confirm actual development models and time estimates with all teammates; do not assume the archived mock LLM was used during live matches.

## Team to fill in (separately for both games where the form asks)

| Item | Actual team value |
|---|---|
| Team ID | [enter] |
| Runtime Manager model | [enter actual API model] |
| Runtime Analyzer model | [enter actual API model] |
| Runtime Calculator model | [enter actual API model] |
| Development tools/models | [enter actual tools and model versions if known] |
| Total development time | [enter from actual records] |
| AI-assisted development time/percentage | [enter from actual records] |
| AI-assisted time breakdown across tools/models | [enter actual estimates, not invented values] |
| Strategy origin and AI contributions | [verify and edit factual draft above] |

Keep the final configured models and tested Git commit in the project record. Never disclose API keys, private role data, or personal credentials in a public repo or form.
