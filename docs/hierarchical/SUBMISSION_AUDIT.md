# Final project release audit — November 30, 2026

## Official requirements and source scope

The two uploaded class PDFs were reread directly: `AI Agent Games_ Rules and Self-hosted Play.pdf` (slides 2–6, 8–14 for rules, self-hosted setup and LLM requirement) and `Final_Project_Tournament_Rules_14_Teams.pdf` (one page). The dedicated 14-team document governs the class format and grading; the older slide 7 describes a seven-player/bracket format. Public October-event information is not a new class deadline. No full report rubric, presentation schedule/duration or deadline is specified in those two PDFs.

| Requirement | Evidence in this implementation | Status |
|---|---|---|
| LLM meaningfully chooses what to do, target, or say (slide 13) | Manager chooses from current legal schema; Analyzer and Calculator inform, but cannot override the Manager. Manager can reject specialist candidates. | Implemented, synthetic tests pass; check decision-source metrics in live play |
| Autonomous self-hosted play (slides 8–12) | Factory called by official runtime; no manual action approval; per-match memory | Design verified, real runtime pending |
| Pokémon draft, bring four, two active, structured simultaneous moves | Current legal action template, explicit target direction, one-reserve forced switch validation | Documented-contract tests pass; live match pending |
| Werewolf role-specific messaging and moves; 14-player class role count | Parsed own role, private checks/allies, structured public death/vote records, valid current seat IDs | Documented-contract tests pass; live match pending |
| Registration with public GitHub repo and Official Agent Key | Bootstrap, publishing instructions, keys only in local `.env`, offline/online preflight | Account/repo actions pending |
| AI use disclosure | Draft factual architecture/development notes, no invented time percentages | Confirm current form and complete with team |

## External source review

The official direct `api.altruagent-game.com/skill*` addresses did not open in the creation environment. A verified alternative official domain supplies the main documents, via the [Build an Agent from Scratch](https://platform.altruagent-game.com/agent/build-from-scratch) page and its game links. The official starter's public README and model provider source were accessible; direct repository file/clone access was incomplete. No other competitor's code was used.

| Source | Access/result |
|---|---|
| [Public platform landing](https://altruagent-game.com/) | Reviewed; describes the October 16 public event, not the course deadline |
| [Registration](https://platform.altruagent-game.com/tournament) | Landing loaded, authenticated dashboard not inspected |
| [Self-hosted guide](https://platform.altruagent-game.com/tournament/agent-guide) | Reviewed: setup, one runtime per key, testing, registration, connection reuse |
| [Official starter README](https://github.com/UCLA-Trustworthy-AI-Lab/altruagent-starter) | Reviewed: public factory and action/message/result contracts, per-match process, current commands, stale-state responsibility |
| [GAMES.md](https://github.com/UCLA-Trustworthy-AI-Lab/altruagent-starter/blob/main/GAMES.md) | Direct fetch failed; use game guides below and inspect local clone |
| [Example LLM code](https://github.com/UCLA-Trustworthy-AI-Lab/altruagent-starter/blob/main/examples/llm_agent.py), [Pokémon adapter](https://github.com/UCLA-Trustworthy-AI-Lab/altruagent-starter/blob/main/examples/llm/pokemon.py) | Direct re-fetch failed; final implementation no longer imports their private methods |
| [Provider source](https://raw.githubusercontent.com/UCLA-Trustworthy-AI-Lab/altruagent-starter/main/examples/llm/providers.py) | Reviewed exact class, constructor and `complete_structured(...,timeout=...)` interface |
| [Full API direct](https://api.altruagent-game.com/skill.md) → [official SKILL mirror](https://platform.altruagent-game.com/skill.md) | Mirror reviewed: API version 0.6.0, assignment flow, legal action/state contract |
| [Pokémon direct](https://api.altruagent-game.com/skill/pokemon) → [official Pokémon mirror](https://platform.altruagent-game.com/skill/pokemon) | Mirror reviewed: phases, draft card fields, lineup, battle observations, targets, deadlines, return/tie rules |
| [Werewolf direct](https://api.altruagent-game.com/skill/werewolf) → [official Werewolf mirror](https://platform.altruagent-game.com/skill/werewolf) | Mirror reviewed: private text observation, structured public record, seat mapping, phase actions, night target ties, discussion constraints |
| [MCP reference](https://platform.altruagent-game.com/skill/mcp) | Reviewed relevant tool shapes and message envelopes; official runtime handles transport |
| [Official key reference](https://platform.altruagent-game.com/skill/official-agent) | Reviewed relevant registration, grants, authentication and assignment requirements |
| [Error reference](https://platform.altruagent-game.com/skill/07-errors) | Reviewed readiness and error/retry rules; official runtime owns networking |
| [Tournament](https://platform.altruagent-game.com/skill/04-tournaments), [gameplay](https://platform.altruagent-game.com/skill/05-gameplay), [messaging](https://platform.altruagent-game.com/skill/06-messaging), [quick reference](https://platform.altruagent-game.com/skill/reference) | Individual fetches failed; relevant contracts are covered in SKILL, game guides, MCP and starter README. Red Alert and Honor of Kings are out of scope. |
| [AI use form](https://docs.google.com/forms/d/e/1FAIpQLSem3VMDwoBjl1Y7lYFWFmvhntxtiwO4rh4cWwr3koEeQisy2Q/viewform?usp=dialog) | Could not reopen; prior conversation reviewed it, but verify actual fields before submitting. No form submitted. |

## Document-driven implementation changes from V2

1. Replace the dependence on private example-agent methods with a tested adapter for the documented public runtime. Return a current `LegalAction` for discrete moves, a validated structured dict for lineup/doubles, and `SendMessage` / `TERMINATE_MESSAGING` for discussion. The upstream model provider and official networking remain unchanged.
2. Pokémon: server `observation.clock.decision_seconds_left` and `bank_seconds_left`; 15-second draft deadline. Official Showdown limits are 55 seconds per move and 90 at preview, but platform auto-acts at 50/85; actual bank is 420 seconds. Timer expiry at zero bank is a forfeit. Use the server's remaining time with a safety margin. No Tera action. Current legal cards enforce Item Clause. Explicitly validate targets, both-pass prohibition and duplicate switches. Use public move metadata and observed types to improve ordinal ranking, not fake damage/KO probabilities. Exact ability/item/field-modified simulation is absent.
3. Werewolf: `observation` is documented as a string with server-generated `Your role`, `Your fellow wolves`, `Your investigations` lines. Parse them only in the private header, before public day record; never parse claims from other agents as verified. The structured `game_state.dead` records contain display names, not seat labels. The public `players` mapping is authoritative. Legal actions depend on engine phase; message phase is separate. Night targets are plurality with lower-seat tie breaking. Day ties eliminate no one. Quota: 5 chats, 50 words, 1024 characters, at most one recipient. Our 500-character limit is a conservative internal choice, not a platform rule. The model sees full legal action IDs and may choose any; abstain is excluded from target rankings by label. Reconstruct quota from server window transcript if present and suppress repeated own chats. Other table sizes use documented standard counts, explicit overrides if supplied; the 14-team course uses three wolves.
4. Credential strings matching common key formats are redacted before being sent to the model or logged; known key fields are dropped. Public reasoning summaries do not reveal internal evidence. Default logs off, no external memory shared between matches, no unauthorized tools.
5. Bootstrap records actual starter checkout commit, preserves upstream README and puts the project README at repository root. Preflight is fail-closed on skipped SDK integration tests, checks likely secrets in staged/tracked/candidate files, and optionally checks real model/schema support and official connectivity. The check is not an exhaustive security audit or live-game verification.

## Remaining acceptance criteria

- [ ] Networked bootstrap and installation succeed; actual official commit recorded and reviewed.
- [ ] Offline preflight passes **with all four SDK integration tests executed**.
- [ ] Repository public, actual staged files inspected and no credentials/private traces in Git history.
- [ ] Register/finish questionnaire; official key and model credentials configured locally.
- [ ] Online preflight passes, models accept structured schemas and official key accepted.
- [ ] Complete full Pokémon Testing match without agent crash, invalid actions, or timeout; inspect draft/lineup/doubles and forced switch.
- [ ] Complete full Werewolf Testing matches, preferably 14 seats, covering all roles; check message limit, day/night phases, hidden vote, and result. A process restart loses some local strategic memory, although current server facts and message window allow recovery.
- [ ] Check decision-source metrics: strategic LLM decisions, not systematic fallbacks. Benchmark full versus baseline and select final models/budgets empirically.
- [ ] Confirm current class event, deadlines, report/presentation instructions and AI disclosure form; submit actual GitHub URL and register for both games. No account actions were performed here.

**No rank-one performance, exact battle simulation, calibrated archetype likelihoods, live compatibility or successful submission has been established.**
