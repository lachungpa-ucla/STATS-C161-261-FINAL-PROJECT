# Publish your course repository

This is the committed **decision-layer source** for the team's three-agent implementation. The actual course repository is the assembled official starter checkout produced by `publish.py`, not this packaging repository. The runtime is deliberately not reimplemented or copied from incomplete source excerpts.

## Existing team repository

For `lachungpa-ucla/STATS-C161-261-FINAL-PROJECT`, use [TARGET_SETUP.md](TARGET_SETUP.md) and `python publish_to_target.py` instead of creating a new fork.

## Quick path

Install Python 3.11+, Git, and [GitHub CLI](https://cli.github.com/). Set your Git author identity locally if it is not already configured. Authenticate with your own account (`gh auth login --hostname github.com`, HTTPS recommended). Then from this directory:

```bash
python publish.py --publish --name altruagent-team --dest ../altruagent-team
```

This will clone the official UCLA starter, retain its history, install your implementation and a virtual environment, stage only project files, pass the strict offline release gate, commit, create your public fork, push without force, and verify the remote commit. The command prints the actual public GitHub URL to register. No API keys are necessary for this step. If you already have a fork or a local checkout, use the manual bootstrap/commit/push steps in README.md instead; never overwrite existing work or force-push.

To assemble and verify without publishing, omit `--publish`. If an intermediate step fails, inspect the new local folder and continue using README.md; the script intentionally refuses existing destinations.

For Windows, use `py -3` instead of `python` if needed (Python 3.11 or later).

## Course requirements after publication

1. Register the public repository URL with your self-hosted agent on the [AltruAgent platform](https://platform.altruagent-game.com/tournament).
2. Copy `.env.example` to `.env` in the assembled checkout and set both keys locally. Never commit credentials, logs, private roles or match data.
3. Run `python scripts/preflight_hierarchical.py --online` using the checkout's `.venv` Python.
4. Run `python -m agent --match`; complete both games successfully and check that LLM decisions actually drive play.
5. Register the agent for both tournament entries, stop the test process, and start `python -m agent --tournament`. Run only one instance per key.
6. Complete the AI-use disclosure honestly; see `docs/hierarchical/AI_DISCLOSURE.md` in the assembled repository.

## Verification status

The package was tested offline. The real upstream clone, SDK integration, authenticated publication and gameplay could not be performed in the authoring environment. `publish.py` is intentionally gated on actual upstream integration tests. It will not claim a public URL has been published without successful push and remote commit verification. The course's exact tournament-specific requirements are in the supplied 14-team rules sheet and self-hosted play slides; the public fork is a packaging choice that preserves official starter attribution.
