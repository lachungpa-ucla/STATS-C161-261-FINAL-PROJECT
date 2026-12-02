"""Merged teammate features exercised through the actual decision layer."""
from types import SimpleNamespace as NS
import json, unittest
from agent.hierarchical import team_pokemon as pk, team_werewolf as ww
from agent.hierarchical.adapters import doubles_choice, discrete_choice, lineup_choice, message_choice
from agent.hierarchical.dex import reference_for_choice
from agent.hierarchical.memory import Memory
from agent.hierarchical.statistics import werewolf_features, werewolf_candidates
from agent.hierarchical.tactics import pokemon_candidates, lineup_candidates
from test_hierarchical import state, engine, Provider, ANALYSIS, CONTEXT
from test_v2 import ww_raw

WW=NS(game_type='werewolf',seat_position=0)
def vote_choice(*ids):
    return discrete_choice([{'action_id':str(i),'label':'Abstain' if i==14 else f'Vote to eliminate Player{i}'} for i in ids])
def raw_wolf(role='VILLAGER',phase='day_vote'):
    r=ww_raw(phase); r['game_state'].update(day=1,dead=[],vote_history=[]); r['observation']='=== Werewolf ===\nYour role: '+role+'\nDay 1 | phase '+phase+' | alive 14/14'; return r

def battle():
    c=doubles_choice({'slots':[{'slot':0,'options':[{'type':'move','move_id':'earthquake','move_type':'GROUND','category':'PHYSICAL','base_power':100,'accuracy':1.,'targets':[0]},{'type':'move','move_id':'tackle','move_type':'NORMAL','category':'PHYSICAL','base_power':40,'targets':[1,2]}]},{'slot':1,'options':[{'type':'move','move_id':'protect','targets':[0]}]}]})
    r={'observation':{'active_pokemon':[{'species':'a','types':['GROUND'],'current_hp_fraction':.8},{'species':'b','types':['FIRE']}],'opponent_active_pokemon':[{'species':'c','types':['FIRE','STEEL']},{'species':'d','types':['FLYING']}]}}
    return c,r

class TeamMergeTests(unittest.TestCase):
    def test_pokemon_stab_matchup_and_ally_warning(self):
        c,r=battle(); ref=reference_for_choice(c,r,{},{}); ctx=pk.context(c,r,ref); m=ctx['move_matchups'][0]
        self.assertEqual(m['nominal_stab'],1.5); self.assertEqual(m['opponent_matchups'][0]['nominal_effective_power'],600.)
        self.assertEqual(m['opponent_matchups'][1]['type_multiplier'],0.); self.assertEqual(m['ally_type_multiplier'],2.)
        self.assertEqual(m['spread'],'may hit ally'); self.assertNotIn('current_hp',ctx['board']['own'][1])
        ranked=pk.rerank_battle(pokemon_candidates(c,r,ref),ctx)
        self.assertTrue(any('teammate spread warning' in f for a in ranked for f in a['flags']))
    def test_lineup_normalizes_and_rewards_support(self):
        ids=['incineroar','rillaboom','c','d','e','f']; c=lineup_choice({'roster':ids}); stats=dict.fromkeys(('hp','atk','def','spa','spd','spe'),90)
        own=[{'species':x.title(),'types':['FIRE'],'base_stats':stats,'moves':['Fake Out'] if x=='incineroar' else [],'ability':'Intimidate' if x=='incineroar' else ''} for x in ids]
        r={'observation':{'your_roster':own,'opponent_roster':[{'species':'opp','types':['GRASS']}]}}
        ref=reference_for_choice(c,r,{},{}); ranked=lineup_candidates(c,ref); self.assertEqual(len(ranked),90)
        self.assertIn('incineroar',pk.rerank_lineup(ranked,r,ref)[0]['answer']['leads'])
    def test_pokemon_manager_keeps_decision_authority(self):
        c,r=battle(); ans={'slot_0':{'option':1,'target':2},'slot_1':{'option':0,'target':0}}
        e=engine(Provider(ans)); result=e.decide(c,state(raw=r),CONTEXT)
        self.assertEqual(result['slot_0']['target'],2)
        for role in ('manager','analyzer','calculator'):
            d=json.loads(e.providers[role].calls[0][0][1]['content']); self.assertIn('teammate_pokemon_analysis',d)
    def test_wolf_public_claims_private_excluded_and_no_substring(self):
        r=raw_wolf(); m=Memory(); m.observe(state('messaging',r,[{'seq':1,'sender':2,'type':'chat','content':'I am the seer. I suspect Player10.'},{'seq':2,'sender':3,'type':'chat','content':'I am the seer','recipients':[0]}]))
        ctx=ww.features(r,m,werewolf_features(r)); self.assertEqual(ctx['living_seer_claimants'],[2]); self.assertEqual(ctx['profiles']['2']['recent_accusations'],[10]); self.assertEqual(ctx['profiles']['3']['claims'],[])
    def test_vote_history_contradictions_are_soft(self):
        r=raw_wolf(); m=Memory(); m.observe(state('messaging',r,[{'seq':1,'sender':2,'type':'chat','content':'I suspect Player10.'}]))
        r['game_state']['vote_history']=[{'day':1,'votes':{'P2':'P3','P4':'abstain'},'eliminated':'P3'}]
        r['game_state']['dead']=[{'day':1,'player':'P3','role':'villager','cause':'vote'}]; r['game_state']['alive'].remove('P3')
        hard=werewolf_features(r); ctx=ww.features(r,m,hard); self.assertGreater(ctx['profiles']['2']['heuristic_suspicion'],0)
        self.assertTrue(any('accusation/vote' in x for x in ctx['profiles']['2']['flags'])); self.assertNotIn(2,hard['confirmed_wolves'])
        c=vote_choice(1,2,14); ranked=ww.rank(c,r,hard,ctx,werewolf_candidates(c,hard,r)); self.assertEqual(ranked[0]['answer']['action_id'],'2'); self.assertEqual(ranked[0]['wolf_probability'],hard['marginals']['2'])
    def test_seer_reveal_is_advisory_and_verified_vote_first(self):
        r=raw_wolf('SEER'); r['observation']='=== Werewolf ===\nYour role: SEER\nYour investigations: Player2 is wolf, Player5 is villager\nDay 1 | phase day_vote | alive 14/14'; hard=werewolf_features(r); ctx=ww.features(r,Memory(),hard)
        self.assertIn('verified wolf',ctx['seer_reveal_guidance']); c=vote_choice(2,5,6,14); ranked=ww.rank(c,r,hard,ctx,werewolf_candidates(c,hard,r)); self.assertEqual(ranked[0]['answer']['action_id'],'2'); self.assertEqual(ranked[-1]['score'],0)
        e=engine(Provider({'action_id':'6'})); res=e.decide(c,state(raw=r),WW); self.assertEqual(res['action_id'],'6'); self.assertEqual(e.metrics[-1]['source'],'manager')
        for role in ('manager','analyzer','calculator'):
            d=json.loads(e.providers[role].calls[0][0][1]['content']); self.assertIn('teammate_werewolf_analysis',d)
    def test_wolf_night_fallback_prefers_claimed_seer(self):
        r=raw_wolf('WOLF','night_wolf'); r['observation']='=== Werewolf ===\nYour role: WOLF\nYour fellow wolves: Player4, Player12\nDay 1 | phase night_wolf | alive 14/14'; c=vote_choice(*[i for i in range(1,14) if i not in (4,12)])
        m=Memory(); m.observe(state('messaging',r,[{'seq':1,'sender':3,'type':'chat','content':'I am the seer'}])); hard=werewolf_features(r,c); ctx=ww.features(r,m,hard); ranked=ww.rank(c,r,hard,ctx,[])
        self.assertEqual(ranked[0]['answer']['action_id'],'3'); self.assertTrue(all(x['answer']['action_id'] not in ('4','12') for x in ranked))
    def test_wolf_message_manager_override(self):
        r=raw_wolf('SEER'); c=message_choice(r,4,lambda msg,rec:(msg,rec),object())
        answer={'decision':'send','message':'Let us compare the voting record.','recipient':None}; e=engine(Provider(answer))
        self.assertEqual(e.decide(c,state('messaging',r),WW),(answer['message'],None)); self.assertEqual(e.metrics[-1]['source'],'manager')

if __name__=='__main__': unittest.main()
