"""Offline tests of original modules; no SDK/network/key required."""
import sys, time
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent.hierarchical.decision import DecisionEngine, Config, obj, matches
from agent.hierarchical.memory import Memory, compact, dumps
from agent.hierarchical.statistics import wolf_marginals, werewolf_features, entropy
from agent.hierarchical.mechanics import pokemon_features

class Provider:
    def __init__(self,reply,delay=0): self.reply=reply; self.delay=delay; self.calls=[]
    def complete_structured(self,messages,schema_name,schema,*,timeout=None):
        self.calls.append((messages,schema_name)); time.sleep(self.delay)
        if isinstance(self.reply,Exception): raise self.reply
        return self.reply

def state(phase='moving',raw=None,messages=()): return NS(raw=raw or {},phase=phase,state_version=1,new_messages=messages)
CONTEXT=NS(game_type='pokemon_vgc_doubles_draft',seat_position=0)
ANALYSIS={'findings':[],'predictions':['opponent may attack'],'uncertainties':[]}
def choice():
    def build(a):
        if a['action_id'] not in ('a','b'): raise ValueError('invalid')
        return a['action_id']
    return NS(kind='choose_action',schema=obj({'action_id':{'type':'string','enum':['a','b']}}),prompt={'legal_actions':[{'action_id':'a'},{'action_id':'b'}]},build=build,fallback=lambda:'a')
def candidates(*ids): return {'candidates':[{'approach':'robust','benefit':'test','risk':'test','answer':{'action_id':i}} for i in ids]}
def engine(manager,calculator=None,analyzer=None,mode='full',budget=2):
    return DecisionEngine({'manager':manager,'calculator':calculator or Provider(candidates('b')),'analyzer':analyzer or Provider(ANALYSIS)},Config(mode=mode,battle_seconds=budget),log=lambda _:None)

class Tests(unittest.TestCase):
    def test_manager_overrides_calculator(self):
        e=engine(Provider({'action_id':'a'})); self.assertEqual(e.decide(choice(),state(),CONTEXT),'a'); self.assertEqual(e.metrics[-1]['source'],'manager')
        self.assertIn('candidate_actions',e.providers['manager'].calls[0][0][1]['content'])
    def test_calculator_fallback_rejects_invalid(self):
        e=engine(Provider({'action_id':'bad'}),Provider(candidates('not-legal','b'))); self.assertEqual(e.decide(choice(),state(),CONTEXT),'b'); self.assertEqual(e.metrics[-1]['source'],'calculator_fallback')
    def test_full_fallback(self):
        e=engine(Provider(RuntimeError('secret')),Provider(candidates('bad'))); self.assertEqual(e.decide(choice(),state(),CONTEXT),'a'); self.assertEqual(e.metrics[-1]['source'],'adapter_fallback')
    def test_manager_only(self):
        e=engine(Provider({'action_id':'b'}),mode='manager'); self.assertEqual(e.decide(choice(),state(),CONTEXT),'b'); self.assertEqual(e.providers['analyzer'].calls,[])
    def test_parallel_and_deadline(self):
        e=engine(Provider({'action_id':'b'}),Provider(candidates('a'),delay=3),Provider(ANALYSIS,delay=3),budget=1.5)
        start=time.monotonic(); self.assertEqual(e.decide(choice(),state(),CONTEXT),'b'); self.assertLess(time.monotonic()-start,1.8)
    def test_analyzer_cache(self):
        e=engine(Provider({'action_id':'a'})); s=state(); e.decide(choice(),s,CONTEXT); e.decide(choice(),s,CONTEXT); self.assertEqual(len(e.providers['analyzer'].calls),1)
    def test_dedup_and_secret_removal(self):
        m=Memory(); msg=NS(index=2,sender=3,recipients=[],content='hello',type='chat',move_index=1); s=state(raw={'api_key':'secret','observation':{'role':'seer'}},messages=[msg]); r=m.observe(s); m.observe(s); self.assertNotIn('api_key',r); self.assertEqual(len(m.messages),1); self.assertEqual(len(m.snapshots),1)
    def test_schema(self):
        self.assertFalse(matches(True,{'type':'integer'})); self.assertFalse(matches({'x':'a','extra':1},obj({'x':{'type':'string'}})))
    def test_role_prior(self):
        p=wolf_marginals(range(14),3,confirmed_nonwolves=[0]); self.assertEqual(p['assignments'],286); self.assertEqual(p['marginals']['0'],0); self.assertAlmostEqual(sum(p['marginals'].values()),3,places=4); self.assertAlmostEqual(entropy(.5),1.)
    def test_role_hard_constraints(self):
        p=wolf_marginals(range(14),3,confirmed_wolves=[1],confirmed_nonwolves=[0,2]); self.assertEqual(p['assignments'],55); self.assertEqual(p['marginals']['1'],1); self.assertEqual(p['marginals']['2'],0)
        with self.assertRaises(ValueError): wolf_marginals(range(4),1,[0],[0])
    def test_parser_only_server_roles(self):
        raw={'players':[{'position':i,'name':f'P{i}'} for i in range(14)],'your_position':0,'observation':{'your_role':'seer'},'game_state':{'dead':{'P1':{'role':'wolf'}},'phase':'day_vote'},'chat':'P2 says wolf'}
        p=werewolf_features(raw); self.assertEqual(p['confirmed_wolves'],[1]); self.assertEqual(p['confirmed_nonwolves'],[0]); self.assertNotEqual(p['marginals']['2'],1)
    def test_lineup_count(self):
        self.assertEqual(pokemon_features(NS(kind='select_lineup',prompt={'roster':list('ABCDEF')}))['ordered_lead_pairs_across_four_member_sets'],180)
    def test_compact_is_json(self):
        self.assertIn('omitted_count',compact(list(range(10000)),100)); self.assertIsInstance(dumps(compact({'state':'x'*5000},300)),str)

if __name__=='__main__': unittest.main()
