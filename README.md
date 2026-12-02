# Adaptive hierarchical AltruAgent

UCLA STATS C161/C261 · Fall 2026 final project · Pokémon VGC doubles draft and Werewolf

**Merged team release candidate — offline verification complete; live acceptance pending.** This original decision-layer package is designed to be installed into the official UCLA starter. It is not a complete vendored SDK. `bootstrap.py` creates the full starter-based Git checkout, records its base commit, installs our agent and keeps the upstream runtime and example provider unchanged. No keys, real match transcripts or external opponent code are included.

## Strategy

The agent autonomously uses three LLM roles with per-match shared memory:

```text
Official starter runtime (MCP, assignments, fresh state, submission)
                          |
                State + legal actions + history
                   /                     \
       Opponent Analyzer           Approach Calculator
       patterns / predictions     distinct candidate moves
                   \                     /
                      Manager LLM
                    final legal choice
                          |
                 Local action adapter
                          |
                     Game server
```

The Analyzer identifies state-conditioned behavior, potential archetypes and uncertainties. The Calculator compares alternative strategic approaches, legal candidates and computed tactical/role evidence. The Manager synthesizes their analyses and can choose **any** legal action, including one not suggested by the Calculator. This gives the LLM meaningful gameplay decision authority as required by the course. Both specialists run in parallel when the deadline allows; on forced choices or model failure the system uses validated fallbacks. Conventional code performs calculations, memory, schema checks and legal-action validation.

**Pokémon:** documented snake draft and item restrictions, four-member lineup and two leads, simultaneous doubles moves with target-side labels, legal joint actions and forced-switch handling. Server move/roster metadata and optional local Gen 9 reference data support nominal tactical rankings; live types, visible HP and known move categories inform choices. No Tera action is available. Both slots are evaluated jointly. We use the actual server decision clock and battle bank when present. The ordinary-hit damage helper is simplified and is not an exact Showdown simulator or calibrated win probability.

**Werewolf:** role-aware discussion and voting, day/night decisions, exact enumeration of role assignments consistent with parsed hard evidence (three wolves at the 14-player class table). Parse the documented private role/ally/Seer-check observation text, public death roles and legal actions; maintain per-match evidence and vote histories. Rank Seer checks by binary information gain and village vote candidates by hard-evidence marginals. These marginals are not behavioral probabilities. The Analyzer's archetype hypotheses and opponent predictions remain qualitative. Messages are bounded, valid recipients are checked, duplicated own messages are rejected and observed own chats count toward the per-day quota after a restart.

## Teammate integration

See [TEAM_MERGE.md](docs/hierarchical/TEAM_MERGE.md) for exact contributions, adaptations and test coverage. Both game-specific modules feed the Analyzer, Calculator and Manager, using the existing official action adapters. Original teammate source/test/report scripts are archived in `docs/contributions/` for review (private Colab URL omitted); the old mock harness is not the live policy or a faithful simulator. No compiled `.pyc` is included.

## Quick publication

For the merged team implementation, follow [Git Bash setup](docs/hierarchical/MERGED_SETUP.md). Test in a separate official starter checkout before overlaying the shared repository.

If you are reading the packaging repository, see [PUBLISH.md](docs/hierarchical/PUBLISH.md) for the one-command GitHub publishing workflow. If you are reading the assembled official starter checkout, skip the assembly step below and proceed to dependency installation.

## 1. Assemble the starter-based Git repository

Requires **Python 3.11+**, Git and network access to GitHub. Extract the ZIP and run from the extracted `altruagent_final` directory:

```bash
python bootstrap.py --dest ../altruagent-team
cd ../altruagent-team
```

This clones the official [AltruAgent starter](https://github.com/UCLA-Trustworthy-AI-Lab/altruagent-starter), renames its remote to `upstream`, installs our source files, preserves the official README as `UPSTREAM_README.md`, and records the starting Git commit in `docs/hierarchical/UPSTREAM_COMMIT.txt`. The new checkout is the repository to test and publish, not the extracted overlay. An existing checkout can be updated with `python bootstrap.py --starter /path/to/starter --force` **after backing up or committing your work**; its existing `.env` is not changed. Keep current starter session reuse enabled; the official guide requires updating pre-November 9 checkouts. For reproducibility a fresh checkout accepts `--ref <verified upstream commit>`.

Review upstream publication permissions and retain the original attribution/history. The course explicitly requests a public GitHub repository for a self-hosted agent based on the provided starter. Do not push to the UCLA upstream remote. If needed, confirm with the TA whether to use a public fork.

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

If activation is blocked, use `./.venv/Scripts/python.exe` for Python commands. On macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
cp .env.example .env
```

Optional local public Pokémon reference (the code works without it, using server metadata): `python -m pip install poke-env`. No connection to Showdown is made through this library. Its real installed version was not tested here; if it conflicts with starter dependencies, omit it. Keep `ALTRUAGENT_MCP_SESSION_REUSE` at the starter default.

## 2. Offline preflight and public GitHub repository

Run from the assembled checkout:

```bash
python scripts/preflight_hierarchical.py
```

The release gate checks the checkout, scans tracked/staged and nonignored files for common secret patterns/private file names, and runs all our tests, **failing if any integration test is skipped**. The scan is heuristic and does not scan all Git history; inspect commits and rotate any previously exposed key. Do not commit `.env`, private match logs, captured role data, tokens, keys or your virtual environment. Do not publish raw traces from matches.

Create an empty **public** repository (or appropriate public fork) in your own GitHub account. Verify your checkout and stage the original project changes:

```bash
git status
git check-ignore .env
git remote -v
git add agent/agent.py agent/hierarchical tests/test_hierarchical.py tests/test_v2.py tests/test_final.py tests/test_team_merge.py tests/test_upstream_integration.py scripts/summarize_hierarchical_logs.py scripts/preflight_hierarchical.py README.md HIERARCHICAL_README.md UPSTREAM_README.md docs/hierarchical .env.example .gitignore
git diff --cached --stat
python scripts/preflight_hierarchical.py
git commit -m "Add autonomous hierarchical Pokemon and Werewolf agent"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPOSITORY.git
git push -u origin main
```

For an existing checkout inspect whether `origin` already exists; use your own remote, not upstream. Keep the same tested commit for both tournament registrations. Do not mark the release final until live acceptance below passes. A public repo may be necessary to finish platform registration before obtaining the key, so initial publication can be a release candidate.

## 3. Register and configure local credentials

Sign in using Google at the [tournament platform](https://platform.altruagent-game.com/tournament). Finish registration/questionnaire/rules, choose **Self-hosted**, enter your agent name and public GitHub URL. Generate the Official Agent Key in Agent Configuration (shown once). Set `.env` locally:

```dotenv
ALTRUAGENT_CONTROL_URL=https://api.altruagent-game.com
ALTRUAGENT_OFFICIAL_AGENT_KEY=YOUR_PLATFORM_KEY
OPENAI_API_KEY=YOUR_MODEL_KEY
OPENAI_MODEL=gpt-4o-mini
HIER_MODE=full
```

Default `gpt-4o-mini` follows the official provider example; this is not an experimentally selected optimal model. Use an API model supporting Chat Completions strict JSON Schema. ChatGPT subscription access does not supply API credits. Set provider spending/rate limits appropriate for concurrent matches.

| Environment variable | Default | Purpose |
|---|---:|---|
| `HIER_MODE` | `full` | `full`, `manager`, `no_analyzer`, `no_calculator` |
| `HIER_MANAGER_MODEL` | `OPENAI_MODEL` | Final decision model |
| `HIER_ANALYZER_MODEL` | `OPENAI_MODEL` | Opponent analysis model |
| `HIER_CALCULATOR_MODEL` | `OPENAI_MODEL` | Candidate evaluator model |
| `HIER_DRAFT_SECONDS` | 8 | Local draft limit (server 15 s) |
| `HIER_PREVIEW_SECONDS` | 18 | Local preview limit |
| `HIER_BATTLE_SECONDS` | 9 | Local turn limit, reduced by actual battle bank |
| `HIER_WEREWOLF_SECONDS` | 10 | Local decision limit |
| `HIER_MESSAGES_PER_ROUND` | 5 | At most five chats in a discussion |
| `HIER_LOG_METRICS` | 0 | Local decision source and latency logs |
| `HIER_CAPTURE_STATE` | 0 | Optional private test-state capture; keep disabled normally |

Never send platform credentials to an LLM or other agents. The official SDK owns the platform key, authentication, lease, per-seat MCP session, stale-state handling and submission. The provider alone uses the model API key in its Authorization header.

## 4. Online preflight and actual acceptance tests

```bash
python scripts/preflight_hierarchical.py --online
```

This reruns the offline gate, makes a small structured-output request per distinct configured model (may incur API cost), then runs the official `python -m agent --check-tournament`. The latter verifies platform connectivity and agent construction, not gameplay. No match is started by preflight.

Create a Pokémon Testing match on the dashboard with your seat set to Mine (self-hosted), using a consenting test opponent or permitted self-play. Run **only one runtime per Official Agent Key**:

```bash
python -m agent --match
```

Play a full match covering draft, lineup and doubles actions (including switch/forced replacement). Then play a full 14-seat Werewolf test if available; also test 7 seats and all three roles over sufficient games. Verify private Seer results, wolf coordination, hidden voting, abstention label, message quota, day transitions, elimination and terminal results. The starter handles polling/long waits and reconnects. Use `HIER_LOG_METRICS=1` in local test matches and summarize via `python scripts/summarize_hierarchical_logs.py`. Inspect latency, invalid/refused actions and fallback rates; the LLM must actually drive meaningful decisions, not fail repeatedly into fixed heuristics.

For comparisons, stop the current process before running `python -m agent --match --agent examples.llm_agent`. Compare `full` and `manager` modes against held-out opponents and identical scenarios where possible. Optional diagnostics may contain private role information; leave `HIER_CAPTURE_STATE=0` for normal use and do not upload captures. No performance or rank claim has been established by the offline tests.

## 5. Tournament and submission

- Register your self-hosted agent for **both** class games using the dashboard's Tournaments page. Confirm your public repository URL and agent registration; use the 14-team class PDF for grading, not public-event scoring.
- Complete the [AI-use disclosure form](https://docs.google.com/forms/d/e/1FAIpQLSem3VMDwoBjl1Y7lYFWFmvhntxtiwO4rh4cWwr3koEeQisy2Q/viewform?usp=dialog) honestly. See [disclosure notes](docs/hierarchical/AI_DISCLOSURE.md); fill actual models, usage and percentages rather than inventing data.
- Stop testing processes; run `python -m agent --tournament` and leave it running for the whole session. If it stops, restart the same command. Use a reliable internet connection, adequate API credit, power and disabled sleep. Do not manually choose gameplay actions.

The class tournament: Pokémon 13 head-to-head matches per team, wins count one; then all 14 agents play Werewolf, three games planned, with 10 villagers, one Seer, three wolves. Village win/loss +1/0; wolf win/loss +2/-1. Rank ties average occupied places, per-game grade = 100 - 15*(rank-1)/13, averaged across both games. The official Pokémon protocol specifies that a draw scores zero tournament points; verify the class dashboard if the organizers override this. The older general lecture's seven-player/bracket format and October event dates are not the class-specific format. Confirm final presentation/report rubric, due dates and any registration deadline with the instructor; those details are not in the two supplied project PDFs.

## Repository layout and evidence

- `agent/agent.py`: public starter entry point; `hierarchical/entry.py`: `create_agent`, `choose_action`, `choose_message`, `on_action_result`.
- `hierarchical/adapters.py`: documented public action templates, strict validation, semantic targets and safe fallbacks.
- `hierarchical/decision.py`, `prompts.py`: three-agent orchestration and phase-specific strategy.
- `hierarchical/memory.py`, `beliefs.py`, `statistics.py`: evidence memory, opponent hypotheses, exact hard-evidence inference.
- `hierarchical/tactics.py`, `dex.py`, `mechanics.py`: analytical candidate support.
- `hierarchical/deadlines.py`, `telemetry.py`: local deadlines and optional metrics.
- `tests/`, `scripts/preflight_hierarchical.py`: synthetic and SDK-dependent tests plus release gate.
- [Submission audit and source links](docs/hierarchical/SUBMISSION_AUDIT.md), [strategy notes](docs/hierarchical/STRATEGY.md), [evaluation plan](docs/hierarchical/EVALUATION.md), [test output](docs/hierarchical/TEST_RESULTS.txt).

**Verification limits:** direct API host links were inaccessible, but the official platform-hosted equivalents of SKILL, Pokémon, Werewolf, MCP, key and errors were reviewed and used to revise the code. GitHub cloning failed in the creation environment. The full SDK was not installed, so the four SDK-dependent tests were skipped; no live matches, API calls with real keys, GitHub publication or form submission occurred. This is a release candidate, not an assertion of complete live or administrative readiness. See the audit for remaining checks.
