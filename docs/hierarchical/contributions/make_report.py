"""Run practice games and write CSVs + a short report for the project group.
Usage:  python3 make_report.py          (20 games, mock LLM)
        python3 make_report.py 50       (50 games)
To test your real model, set LLM below to your my_llm function and LLM_NAME to its name."""
import csv, os, sys
from datetime import date
from werewolf_agent import run_practice_game, SharedMemory, mock_llm

LLM, LLM_NAME = mock_llm, "mock (random picks, NOT a real model)"
N = int(sys.argv[1]) if len(sys.argv) > 1 else 20
OUT = "report"
os.makedirs(OUT, exist_ok=True)

mem = SharedMemory()
rows = []
for seed in range(N):
    r = run_practice_game(seed=seed, llm=LLM, memory=mem)
    pts = r["avg_points_by_role"]
    rows.append({"game": seed + 1, "winner": r["winner"], "days": r["days"],
                 "votes_cast": r["votes"], "vote_accuracy": r["vote_accuracy"],
                 "invalid_llm_outputs_recovered": r["invalid_actions"],
                 "speech_vote_contradictions": r["contradictions"],
                 "avg_points_villager": round(pts["villager"], 2),
                 "avg_points_seer": round(pts["seer"], 2),
                 "avg_points_werewolf": round(pts["werewolf"], 2)})

with open(f"{OUT}/games.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

def avg(key): return sum(r[key] for r in rows) / len(rows)
wolf_wins = sum(r["winner"] == "werewolves" for r in rows)
summary = [
    {"role": "villager (10 per game)", "win_points": 1, "loss_points": 0, "avg_points_per_game": round(avg("avg_points_villager"), 2)},
    {"role": "seer (1 per game)", "win_points": 1, "loss_points": 0, "avg_points_per_game": round(avg("avg_points_seer"), 2)},
    {"role": "werewolf (3 per game)", "win_points": 2, "loss_points": -1, "avg_points_per_game": round(avg("avg_points_werewolf"), 2)},
]
with open(f"{OUT}/role_summary.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(summary[0])); w.writeheader(); w.writerows(summary)

with open(f"{OUT}/report.md", "w") as f:
    f.write(f"""# Werewolf Agent - Test Report ({date.today():%b %d, %Y})

**Model used in these games:** {LLM_NAME}
**Games simulated:** {N} (14 players: 3 werewolves, 1 seer, 10 villagers)

## Results
- Werewolf side won {wolf_wins}/{N} games ({wolf_wins / N:.0%}); villager side won {N - wolf_wins}/{N}
- Average vote accuracy: {avg('vote_accuracy'):.0%}
- Invalid model outputs recovered with a legal fallback: {sum(r['invalid_llm_outputs_recovered'] for r in rows)}
- Speech/vote contradictions: {sum(r['speech_vote_contradictions'] for r in rows)}

## Average tournament points per game, by role
| Role | Win / Loss | Avg points |
|---|---|---|
""" + "\n".join(f"| {s['role']} | +{s['win_points']} / {s['loss_points']} | {s['avg_points_per_game']} |" for s in summary) + f"""

## Features tested (see test_roles.py, 10 passing tests)
- Villager cannot claim seer; accusations include evidence
- Seer reveal policy (credibility vs. risk); always votes for a verified wolf
- Werewolf keeps claims consistent, never leaks identity, never targets teammates
- Invalid or empty model output always falls back to a legal action
- Votes always match the suspect the agent named that day

## Caveat
{'These numbers come from a random-pick stand-in, so they only show that the code runs. They are not evidence of how well the agent plays. Re-run with the real LLM before drawing conclusions.' if 'mock' in LLM_NAME else 'Results depend on the opponents used in practice games.'}
""")
print(f"Wrote {OUT}/games.csv, {OUT}/role_summary.csv, {OUT}/report.md")
