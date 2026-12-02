"""V2 regression tests, independent of official SDK/network."""
from types import SimpleNamespace as NS
from datetime import datetime, timezone
import sys, unittest, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent.hierarchical.tactics import effectiveness, ordinary_damage, ko_probability, pokemon_candidates, tactical_shortlist, lineup_candidates
from agent.hierarchical.statistics import werewolf_features, werewolf_candidates
from agent.hierarchical.deadlines import DiscussionTracker, server_remaining
from agent.hierarchical.beliefs import HypothesisLedger
from agent.hierarchical.memory import Memory
from agent.hierarchical.dex import reference_for_choice
from agent.hierarchical.decision import DecisionEngine, Config
from test_hierarchical import Provider, candidates, ANALYSIS, choice, state, CONTEXT, engine

def ww_raw(phase='day_vote',role='villager'):
    return {'players':[{'position':i,'name':f'P{i}'} for i in range(14)],'your_position':0,'observation':{'role':role},'game_state':{'phase':phase,'alive':[f'P{i}' for i in range(14)],'dead':{}}}

def ww_choice(ids):
    def build(x):
        if x['action_id'] not in ids: raise ValueError('bad')
        return x['action_id']
    return NS(kind='choose_action',prompt={},schema={'type':'object','properties':{'action_id':{'type':'string','enum':ids}},'required':['action_id'],'additionalProperties':False},build=build,fallback=lambda:ids[0])

def doubles():
    opts=[{'type':'move','move_id':'tackle','targets':[1,2,-2]},{'type':'move','move_id':'protect','targets':[0]},{'type':'switch','species':'C'}]
    slots=[{'options':opts},{'options':opts}]
    def build(ans):
        out={}
        for key in ('slot_0','slot_1'):
            a=ans[key]; o=dict(opts[a['option']]); o.pop('targets',None)
            if o['type']=='move': o['target']=a['target']
            out[key]=o
        if all(x['type']=='switch' for x in out.values()): raise ValueError('duplicate reserve')
        return out
    return NS(kind='doubles_turn',prompt={'slots':slots},build=build)

class V2(unittest.TestCase):
    def test_type_chart(self):
        self.assertEqual(effectiveness('ice',['dragon','flying']),4)
        self.assertEqual(effectiveness('electric',['water','ground']),0)
        self.assertEqual(effectiveness('fire',['rock','dragon']),.25)
        self.assertIsNone(effectiveness('unknown',['water']))
    def test_damage_and_ko(self):
        d=ordinary_damage(50,100,120,100,1.5,2,.8)
        self.assertEqual(len(d['rolls']),16); self.assertTrue(all(x<=y for x,y in zip(d['rolls'],d['rolls'][1:])))
        self.assertAlmostEqual(ko_probability(d,1),.8); self.assertEqual(ko_probability(d,1000),0)
        self.assertEqual(ordinary_damage(50,100,120,100,1.5,0)['expected_damage'],0)
        with self.assertRaises(ValueError): ordinary_damage(50,100,120,0,1,1)
    def test_valid_joint_shortlist(self):
        rows=pokemon_candidates(doubles()); self.assertEqual(len(rows),24)
        self.assertTrue(all(x['answer']['slot_0']['option']!=2 or x['answer']['slot_1']['option']!=2 for x in rows))
        best=rows[0]['answer']; self.assertGreater(best['slot_0']['target'],0); self.assertGreater(best['slot_1']['target'],0)
        self.assertLessEqual(len(tactical_shortlist(rows)),6)
        self.assertGreater(len(set(tuple(x['flags']) for x in tactical_shortlist(rows))),1)
    def test_dex_annotations(self):
        c=doubles(); r=reference_for_choice(c,{},moves={'tackle':{'basePower':40,'accuracy':100,'category':'Physical','type':'Normal'}},dex={'c':{'types':['Fire'],'baseStats':{'spe':100}}})
        self.assertEqual(r['moves']['tackle']['basePower'],40); self.assertEqual(r['species']['C']['types'],['Fire'])
        self.assertTrue(any('nominal power/accuracy only' in x['flags'] for x in pokemon_candidates(c,{},r)))
    def test_lineup_proxy(self):
        roster=list('ABCDEF'); ref={'species':{x:{'types':[t],'baseStats':dict.fromkeys(('hp','atk','def','spa','spd','spe'),80)} for x,t in zip(roster,['Fire','Water','Grass','Steel','Ground','Flying'])}}
        def build(a):
            if len(set(a['bring']))!=4 or len(set(a['leads']))!=2 or not set(a['leads'])<=set(a['bring']): raise ValueError('bad')
            return a
        c=NS(kind='select_lineup',prompt={'roster':roster},build=build); rows=lineup_candidates(c,ref)
        self.assertEqual(len(rows),90); self.assertEqual(len(tactical_shortlist(rows)),6)
        self.assertEqual(lineup_candidates(c,{}),[])
    def test_real_parallel_deadline(self):
        e=engine(Provider({'action_id':'b'}),Provider(candidates('a'),delay=3),Provider(ANALYSIS,delay=3),budget=2.2)
        start=time.monotonic(); self.assertEqual(e.decide(choice(),state(),CONTEXT),'b')
        self.assertLess(time.monotonic()-start,2.5); self.assertEqual(len(e.providers['analyzer'].calls),1); self.assertEqual(len(e.providers['calculator'].calls),1)
    def test_role_inference_from_night_legal_actions(self):
        raw=ww_raw('night_wolf','werewolf'); c=ww_choice([str(i) for i in range(14) if i not in (0,3,7)])
        result=werewolf_features(raw,c); self.assertEqual(result['confirmed_wolves'],[0,3,7]); self.assertEqual(result['assignments'],1)
        later=ww_raw('day_vote','werewolf'); self.assertEqual(werewolf_features(later,None,result)['confirmed_wolves'],[0,3,7])
    def test_seer_hard_evidence_ranking(self):
        raw=ww_raw('night_seer','seer'); raw['game_state']['dead']={'P1':{'role':'wolf'}}; c=ww_choice(['1','2','3'])
        feat=werewolf_features(raw,c); rows=werewolf_candidates(c,feat,raw); self.assertNotEqual(rows[0]['answer']['action_id'],'1')
    def test_villager_hard_evidence_ranking(self):
        raw=ww_raw(); raw['game_state']['dead']={'P1':{'role':'villager'}}; c=ww_choice(['1','2','14'])
        rows=werewolf_candidates(c,werewolf_features(raw,c),raw); self.assertEqual(rows[0]['answer']['action_id'],'2'); self.assertNotIn('14',[x['answer']['action_id'] for x in rows])
    def test_no_village_ranking_for_wolf(self):
        raw=ww_raw(role='werewolf'); c=ww_choice(['1','2']); self.assertEqual(werewolf_candidates(c,werewolf_features(raw,c),raw),[])
    def test_seven_player_test_prior(self):
        raw=ww_raw(); raw['players']=raw['players'][:7]; result=werewolf_features(raw); self.assertEqual(result['assignments'],15)
    def test_discussion_limits_stable_across_updates(self):
        t=DiscussionTracker(2); self.assertTrue(t.begin({'state_version':1})); self.assertTrue(t.begin({'state_version':2})); self.assertFalse(t.begin({'state_version':3})); t.leave(); self.assertTrue(t.begin({'state_version':4}))
    def test_draft_deadline(self):
        now=1800000000; ts=datetime.fromtimestamp(now+4,timezone.utc).isoformat(); self.assertAlmostEqual(server_remaining({'observation':{'decision_deadline_at':ts}},'draft',now),4)
        self.assertEqual(server_remaining({'messaging_seconds_left':2},'message'),2); self.assertIsNone(server_remaining({},'draft',now))
        e=engine(Provider({'action_id':'b'})); s=state('draft',{'observation':{'decision_deadline_at':time.time()-1}})
        self.assertEqual(e.decide(choice(),s,CONTEXT),'a'); self.assertEqual(e.providers['manager'].calls,[])
    def test_evidence_dedup(self):
        m=Memory(); m.observe(state()); h=HypothesisLedger(); f={'opponent':'p','pattern':'switches','evidence_ids':['s0'],'confidence':'low'}
        h.update([f],m); h.update([f],m); self.assertEqual(len(h.context()['p']),1)
        h.update([{**f,'evidence_ids':['fake']}],m); self.assertEqual(len(h.context()['p']),1)
    def test_ww_computed_fallback(self):
        raw=ww_raw(); raw['game_state']['dead']={'P1':{'role':'villager'}}; c=ww_choice(['1','2','14'])
        e=engine(Provider({'action_id':'bad'}),Provider(candidates('1')),mode='full'); ctx=NS(game_type='werewolf',seat_position=0)
        self.assertEqual(e.decide(c,state(raw=raw),ctx),'2'); self.assertEqual(e.metrics[-1]['source'],'computed_fallback')

if __name__=='__main__': unittest.main()
