"""Role-by-role tests with scripted LLM outputs (Phase 2/4). Run: python3 test_roles.py"""
import json
from werewolf_agent import WerewolfAgent, run_practice_game, SharedMemory

NAMES = [f"P{i}" for i in range(6)]

def scripted(**fields):
    return lambda prompt: json.dumps(fields)

def make(role, llm, teammates=None):
    return WerewolfAgent("P0", role, llm, NAMES, teammates or [])

def test_villager_cannot_claim_seer():
    a = make("villager", scripted(speech="I am the seer. P1 is lying.", suspect="P1", evidence=["x"], claim="seer"))
    out = a.speak()
    assert "seer" not in out.lower(), out

def test_seer_reveals_when_wolf_found_and_votes_it():
    a = make("seer", scripted(speech="Let's be careful.", suspect="P2", vote="P3", target="P1"))
    a.observe_seer_result("P4", True); a.observe_seer_result("P2", False)
    out = a.speak()
    assert "I am the seer" in out and "P4 is a werewolf" in out, out
    assert a.my_suspect[1] == "P4"                    # never accuse verified-innocent P2
    assert a.vote() == "P4"                           # vote follows results despite LLM saying P3

def test_seer_hides_with_no_results():
    a = make("seer", scripted(speech="I am the seer and trust me.", suspect="P1", evidence=["x"]))
    assert "seer" not in a.speak().lower()

def test_seer_counterclaims_against_rival():
    a = make("seer", scripted(speech="P1 is fake.", suspect="P1", evidence=["x"]))
    a.observe_seer_result("P3", False)
    a.observe_speech("P1", "I am the seer, P5 is a wolf.")
    assert "I am the seer" in a.speak()

def test_wolf_never_votes_or_accuses_teammate():
    a = make("werewolf", scripted(speech="P1 seems sus.", suspect="P1", vote="P1", target="P1"), ["P1"])
    a.speak(); assert a.my_suspect.get(1) != "P1"
    assert a.vote() != "P1"
    assert a.night_action() != "P1"

def test_wolf_claims_stay_consistent():
    a = make("werewolf", scripted(speech="I am a villager. P2 voted weirdly.", suspect="P2", evidence=["x"]))
    a.speak(); assert a.claimed_role == "villager"
    a.llm = scripted(speech="I am the seer. P2 is a wolf.", suspect="P2", evidence=["x"])
    assert "seer" not in a.speak().lower()            # no rival seer, and contradicts earlier claim

def test_wolf_does_not_leak_identity():
    a = make("werewolf", scripted(speech="We wolves should win. P2 is sus.", suspect="P2", evidence=["x"]))
    assert "wolves" not in a.speak().lower()

def test_invalid_outputs_still_valid_actions():
    for bad in ["not json at all", '{"vote": "Nobody"}', '{"vote": null}', ""]:
        a = make("villager", lambda p, b=bad: b)
        assert a.vote() in NAMES[1:] and a.invalid_actions == 1

def test_vote_matches_stated_suspect():
    a = make("villager", scripted(speech="P2 is sus.", suspect="P2", evidence=["x"], vote="P5"))
    a.speak(); assert a.vote() == "P2"

def test_full_games_no_crash():
    mem = SharedMemory()
    for seed in range(10):
        r = run_practice_game(seed=seed, memory=mem); assert r["winner"] in ("villagers", "werewolves")

if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t(); print("PASS", t.__name__)
    print(f"{len(tests)} tests passed")
