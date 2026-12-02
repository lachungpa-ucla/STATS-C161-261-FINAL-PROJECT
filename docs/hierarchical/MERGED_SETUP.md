# Exact Git Bash setup — merged team release

Use Git Bash on Windows. You can test independently of GitHub CLI authentication and the shared repository. This package is an overlay, not the official starter SDK. Use Python 3.11 or 3.12 if possible. The package requires 3.11+. No need to run the old `publish_to_target.py` before testing.

## 1. Extract and assemble

Extract `altruagent_merged_team.zip` in Downloads. Locate the inner folder containing `bootstrap.py` (depending on Windows extraction, there may be an extra enclosing folder). From that directory:

```bash
pwd
ls bootstrap.py
python --version
git --version
python bootstrap.py --dest "$HOME/Downloads/altruagent-merged-test"
cd "$HOME/Downloads/altruagent-merged-test"
python -m venv .venv
./.venv/Scripts/python.exe -m pip install -e ".[dev]"
./.venv/Scripts/python.exe -m pip install poke-env
./.venv/Scripts/python.exe scripts/preflight_hierarchical.py
```

The destination must not already exist. If it does, choose a new directory name and use it consistently. `poke-env` is optional (local public data only); if installation fails/conflicts, leave it out. The merged code uses server move and roster metadata as well. Expected test count for our suites: 57 total, with no skips. The authoring environment ran 53 and skipped the four requiring the actual SDK. Do not continue if preflight fails. No API keys are needed for offline preflight.

## 2. Configure the agent

At https://platform.altruagent-game.com/tournament sign in, configure a Self-hosted agent, provide your public team repo URL if required, generate its Official Agent Key. Obtain an OpenAI API key from https://platform.openai.com/api-keys, with API billing. If the platform requires the public repo to be populated before giving you a key, publish via the branch workflow below first.

```bash
[ -f .env ] || cp .env.example .env
notepad.exe .env
```

Replace placeholder values in the file (do not append duplicate keys):

```dotenv
ALTRUAGENT_CONTROL_URL=https://api.altruagent-game.com
ALTRUAGENT_OFFICIAL_AGENT_KEY=YOUR_REAL_OFFICIAL_AGENT_KEY
OPENAI_API_KEY=YOUR_REAL_OPENAI_API_KEY
OPENAI_MODEL=gpt-4o-mini
HIER_MODE=full
HIER_LOG_METRICS=1
HIER_CAPTURE_STATE=0
```

Any explicitly set `HIER_MANAGER_MODEL`, `HIER_ANALYZER_MODEL` and `HIER_CALCULATOR_MODEL` overrides the default. Use one compatible model initially. Never share or commit `.env` or logs.

```bash
git check-ignore .env
./.venv/Scripts/python.exe scripts/preflight_hierarchical.py --online
```

Expected: `.env` is ignored, all tests pass, structured model request succeeds and official connectivity succeeds.

## 3. Play test matches

Dashboard > Testing > Pokémon > create/join a test match with your seat set to **Mine (self-hosted)**. Run:

```bash
./.venv/Scripts/python.exe -m agent --match
```

Test through draft, lineup, battle, forced switches and outcome. Stop the runtime (`Ctrl+C` if it stays running). Create a Werewolf test match with the same setting (14 players if available) and run the same command. Test every role across games if possible. Only one runtime per Official Agent Key; do not launch two processes with the same key.

```bash
./.venv/Scripts/python.exe scripts/summarize_hierarchical_logs.py
```

Inspect Manager vs fallback decisions, latency and any rejected/automatic moves. The official starter baseline can be tested separately by stopping the current runtime and invoking `./.venv/Scripts/python.exe -m agent --match --agent examples.llm_agent` in a new test match. The original teammate mock tests can be run separately from `docs/hierarchical/contributions` if desired, but do not represent the merged agent or the actual game rules.

## 4. Put the tested code in the shared GitHub repository without overwriting teammates

**Recommended for an existing team repository:** clone it separately, make a new feature branch, and preserve existing commits. Review the existing starter and team files before overlaying; the script replaces `agent/agent.py`, our hierarchical modules and named project files, so review the diff. The branch is not the final default branch until the team reviews and merges the PR.

```bash
# In Git Bash; if gh is not found after installation:
export PATH="$PATH:/c/Program Files/GitHub CLI"
gh --version
gh auth status || gh auth login --hostname github.com
gh auth setup-git --hostname github.com
cd "$HOME/Downloads"
git clone https://github.com/lachungpa-ucla/STATS-C161-261-FINAL-PROJECT.git STATS-team-merge
git -C STATS-team-merge switch -c team-hierarchical-merge
```

The destination must not already exist; choose another fresh directory if needed. If the team's repo contains the official starter (`agent/__main__.py`, `altruagent/`, `examples/llm/providers.py`, `pyproject.toml`), return to the extracted overlay folder and run:

```bash
python bootstrap.py --starter "$HOME/Downloads/STATS-team-merge" --force
cd "$HOME/Downloads/STATS-team-merge"
python -m venv .venv
./.venv/Scripts/python.exe -m pip install -e ".[dev]"
./.venv/Scripts/python.exe scripts/preflight_hierarchical.py
```

If those starter files are missing, do not blindly overlay or replace the shared history. For an empty/README-only repo, instead use `python publish_to_target.py --local-only --dest "$HOME/Downloads/STATS-target-ready"` from the extracted package, then review that checkout. It intentionally refuses divergent custom repositories. Coordinate a normal merge of upstream if teammates have nonstarter files in an unrelated Git history. Do not force push.

Review and commit only relevant project files in the feature branch (not credentials, captured logs or teammate files you have not reviewed):

```bash
git status --short
git diff
git add agent/agent.py agent/hierarchical tests/test_hierarchical.py tests/test_v2.py tests/test_final.py tests/test_team_merge.py tests/test_upstream_integration.py scripts/preflight_hierarchical.py scripts/summarize_hierarchical_logs.py README.md HIERARCHICAL_README.md UPSTREAM_README.md docs/hierarchical .env.example .gitignore
git diff --cached --check
git diff --cached --stat
./.venv/Scripts/python.exe scripts/preflight_hierarchical.py
git commit -m "Merge team Pokemon and Werewolf heuristics into hierarchical agent"
git push -u origin team-hierarchical-merge
gh pr create --fill
```

Review the PR in GitHub and merge with team approval. If branch already exists, use a distinct new branch name consistently. If the branch is a fresh target-ready checkout from the README-only route, create a branch there and verify the target remote before pushing; the old script may already have made a commit, so do not re-commit unchanged files. Never force push. After merging, pull the reviewed default branch and repeat both live tests on that exact commit. Configure `.env` separately in each local checkout; never copy it to GitHub.

The repo URL to register is https://github.com/lachungpa-ucla/STATS-C161-261-FINAL-PROJECT. After both games pass live acceptance and team completes actual AI disclosure, use the official `python -m agent --tournament` from the tested checkout and keep only one runtime active. 
