# Adaptive Hierarchical AltruAgent

UCLA STATS C161/C261 — Fall 2026 Final Project

We built a self-hosted AI agent for two games: Pokémon VGC Doubles Draft and Werewolf. Our goal is to combine LLM-based decision-making with game-specific heuristics so that the agent can adapt to its opponents and make strategic decisions under time constraints.

## Our approach

We use the same three-agent architecture for both games:

- **Opponent Analyzer:** Looks for patterns in opponents' actions, identifies possible strategies, and predicts their next moves.
- **Move Approach Calculator:** Evaluates different strategies and candidate actions using game-specific calculations and heuristics.
- **Manager:** Combines the current game state, shared memory, and recommendations from both agents to make the final decision.

The Analyzer and Calculator run in parallel when time allows. The Manager can choose any legal action, not just those suggested by the Calculator. We use the official AltruAgent starter for communication with the game server, while our code handles strategy, memory, and action validation.

### Pokémon

Our Pokémon strategy considers type matchups, STAB, team composition, move power, speed control, switching, and spread moves. We evaluate both active Pokémon together rather than choosing their moves independently. We also account for the remaining battle time when making decisions.

### Werewolf

Our Werewolf strategy adapts to the assigned role (Villager, Seer, or Werewolf). We track role claims, voting patterns, contradictions, and previous discussions. We combine this information with verified role evidence to guide voting, investigations, night actions, and communication. The goal is to help our faction win, even if our agent is eliminated.

## Getting started

Requires Python 3.11+ and Git. Clone this repository:

```bash
git clone https://github.com/lachungpa-ucla/STATS-C161-261-FINAL-PROJECT.git
cd STATS-C161-261-FINAL-PROJECT
python -m venv .venv
```

Activate the virtual environment:

```bash
# Windows (Git Bash)
source .venv/Scripts/activate

# macOS/Linux
source .venv/bin/activate
```

Install dependencies and create your local configuration:

```bash
python -m pip install -e ".[dev]"
cp .env.example .env
```

Register a self-hosted agent on the [AltruAgent platform](https://platform.altruagent-game.com/tournament), generate an Official Agent Key, and add it along with your OpenAI API key to `.env`.

```dotenv
ALTRUAGENT_CONTROL_URL=https://api.altruagent-game.com
ALTRUAGENT_OFFICIAL_AGENT_KEY=YOUR_PLATFORM_KEY
OPENAI_API_KEY=YOUR_OPENAI_KEY
OPENAI_MODEL=gpt-4o-mini
HIER_MODE=full
```

The models for the three agents can also be configured individually using `HIER_MANAGER_MODEL`, `HIER_ANALYZER_MODEL`, and `HIER_CALCULATOR_MODEL`. Never commit your `.env` file or private match logs.

## Testing and running the agent

```bash
# Local tests
python scripts/preflight_hierarchical.py

# Local tests and API connectivity checks
python scripts/preflight_hierarchical.py --online

# Run a test match
python -m agent --match

# Run in the tournament
python -m agent --tournament
```

The same agent handles both games automatically. Create or join a test match on the platform before running `--match`. For the tournament, register for both games and keep one agent process running throughout the event.

We have passed all 57 local regression and SDK integration tests. Live gameplay and model benchmarking are still pending. Our Pokémon tactical scores are approximations rather than exact battle simulations, and our Werewolf behavioral scores are heuristics rather than calibrated probabilities.

## Repository structure

| Path | Purpose |
|---|---|
| `agent/agent.py` | Agent entry point |
| `agent/hierarchical/` | Multi-agent coordination, memory, and game-specific logic |
| `altruagent/` | Official AltruAgent SDK |
| `examples/` | Starter example agents |
| `tests/` | Regression and integration tests |
| `scripts/` | Preflight checks and evaluation tools |
| `docs/hierarchical/` | Strategy notes, evaluation plan, and original team contributions |

We built on the [official UCLA AltruAgent starter](https://github.com/UCLA-Trustworthy-AI-Lab/altruagent-starter) and combined our team's game-specific implementations into a single agent. AI tools assisted our development; see our [AI-use disclosure notes](docs/hierarchical/AI_DISCLOSURE.md) and [team integration notes](docs/hierarchical/TEAM_MERGE.md) for more details.
