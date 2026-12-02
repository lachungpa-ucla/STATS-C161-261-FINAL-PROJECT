"""Regression tests using the documented platform observation contracts.
These are synthetic fixtures modeled on the official guides, not live captures.
"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import unittest
from types import SimpleNamespace as NS
from agent.hierarchical.statistics import werewolf_features, private_role_evidence
from agent.hierarchical.deadlines import server_remaining
from agent.hierarchical.dex import reference_for_choice
from agent.hierarchical.tactics import pokemon_candidates, draft_candidates
from agent.hierarchical.memory import Memory, clean
from agent.hierarchical.decision import Config, DecisionEngine
from test_v2 import ww_raw, ww_choice, doubles
from test_hierarchical import state, engine, Provider

class FinalTests(unittest.TestCase):
    def test_private_seer_text(self):
        raw=ww_raw('day_vote'); raw['observation']='=== Werewolf ===\nYour role: SEER\nYour investigations: Player2 is wolf, Player5 is villager\nDay 1 | phase day_vote | alive 14/14'
        f=werewolf_features(raw); self.assertEqual(f['confirmed_wolves'],[2]); self.assertEqual(f['confirmed_nonwolves'],[0,5]); self.assertEqual(f['assignments'],55)
        self.assertEqual(f['living_counts']['wolves'],3)
    def test_private_wolf_text(self):
        raw=ww_raw(); raw['observation']='=== Werewolf ===\nYour role: WOLF\nYour fellow wolves: Player4, Player12\nDay 1 | phase day_vote | alive 14/14'
        f=werewolf_features(raw); self.assertEqual(f['confirmed_wolves'],[0,4,12]); self.assertEqual(f['assignments'],1)
    def test_does_not_parse_public_text_as_private(self):
        raw=ww_raw(); raw['observation']='=== Werewolf ===\nYour role: VILLAGER\nYou do not know anyone else\nDay 1 | phase day_vote | alive 14/14\nYour investigations: Player5 is wolf'
        f=werewolf_features(raw); self.assertEqual(f['confirmed_wolves'],[]); self.assertEqual(f['confirmed_nonwolves'],[0])
    def test_authoritative_public_death_names(self):
        raw=ww_raw(); raw['players'][2]['name']='Player99 (Official)'; raw['game_state']['alive'].remove('P2'); raw['game_state']['dead']=[{'day':1,'player':'Player99 (Official)','role':'wolf','cause':'vote'}]
        f=werewolf_features(raw); self.assertEqual(f['confirmed_wolves'],[2]); self.assertEqual(f['living_counts']['wolves'],2)
    def test_clock_and_bank(self):
        raw={'observation':{'clock':{'decision_seconds_left':40,'bank_seconds_left':8}}}
        self.assertEqual(server_remaining(raw,'doubles_turn'),8); self.assertEqual(server_remaining(raw,'select_lineup'),40)
        e=engine(Provider({'action_id':'b'})); self.assertLessEqual(e._budget('pokemon_vgc_doubles_draft',state(raw=raw),'doubles_turn'),.4)
    def test_live_reference_without_dex(self):
        c=doubles(); raw={'observation':{'available_moves':[[{'id':'tackle','type':'NORMAL','category':'PHYSICAL','base_power':40,'accuracy':1.0,'priority':0}],[]], 'active_pokemon':[{'species':'a','types':['NORMAL'],'base_stats':{'hp':80}}], 'opponent_active_pokemon':[{'species':'b','types':['GHOST']},{'species':'c','types':['NORMAL']}]}}
        ref=reference_for_choice(c,raw,moves={},dex={}); self.assertEqual(ref['moves']['tackle']['accuracy'],100); self.assertEqual(ref['species']['a']['types'],['NORMAL']); self.assertEqual(ref['moves']['tackle']['basePower'],40)
        rows=pokemon_candidates(c,raw,ref)
        self.assertFalse(any(x['target']==1 for x in rows[0]['answer'].values()))
        self.assertTrue(any('visible type chart x0' in flag for row in rows for flag in row['flags']))
    def test_preview_reference_without_dex(self):
        c=NS(kind='select_lineup',prompt={'roster':['a']}); raw={'observation':{'your_roster':[{'species':'a','types':['FIRE'],'base_stats':{'hp':80}}]}}
        self.assertEqual(reference_for_choice(c,raw,moves={},dex={})['species']['a']['baseStats'],{'hp':80})
    def test_draft_legal_card_ranking(self):
        c=ww_choice(['draft_pick:a','draft_pick:b']); raw={'observation':{'phase':'draft','available_cards':[{'card_id':'a','species':'x','moves':['Protect','Tailwind'],'ability':'Intimidate'},{'card_id':'b','species':'y','moves':['Tackle']},{'card_id':'c','species':'z','moves':['Protect','Tailwind']}], 'rosters':{}}}
        rows=draft_candidates(c,raw,{})
        self.assertEqual(rows[0]['answer']['action_id'],'draft_pick:a'); self.assertNotIn('draft_pick:c',[r['answer']['action_id'] for r in rows])
    def test_message_seq_and_redaction(self):
        m=Memory(); secret='eak_live_'+'a'*64; raw={'new_messages':[{'seq':4,'sender':2,'recipients':[],'type':'chat','content':secret}]}
        s=state(raw=raw); m.observe(s); m.observe(s)
        self.assertEqual(len(m.messages),1); self.assertEqual(m.messages[0]['id'],'m4'); self.assertEqual(m.messages[0]['text'],'[REDACTED]'); self.assertEqual(clean({'access_token':'x'}),{})


# Independent tests of the public-contract adapters and actual three-agent routing.
from agent.hierarchical.adapters import action_choice, doubles_choice, lineup_choice, message_choice, InvalidChoice
from agent.hierarchical.deadlines import DiscussionTracker
from test_hierarchical import CONTEXT, candidates, ANALYSIS

class AdapterTests(unittest.TestCase):
    def test_discrete_abstain_not_seat_seven(self):
        a={'action_id':'7','label':'Vote to eliminate Player7','input':{}}
        b={'action_id':'14','label':'Abstain','input':{}}
        c=action_choice(NS(legal_actions=[a,b])); self.assertIs(c.build({'action_id':'7'}),a)
        self.assertIs(c.build({'action_id':'14'}),b)
        with self.assertRaises(InvalidChoice): c.build({'action_id':'8'})
    def test_lineup_validation(self):
        c=lineup_choice({'roster':list('ABCDEF')})
        self.assertEqual(c.fallback(),{'type':'select_lineup','bring':list('ABCD'),'leads':list('AB')})
        with self.assertRaises(InvalidChoice): c.build({'bring':list('ABCD'),'leads':list('AE')})
        with self.assertRaises(InvalidChoice): c.build({'bring':list('AABC'),'leads':list('AB')})
    def test_joint_action_semantics(self):
        c=doubles_choice({'slots':[{'slot':1,'options':[{'type':'move','move_id':'protect','targets':[]}]},{'slot':0,'options':[{'type':'move','move_id':'helpinghand','targets':[-2]},{'type':'switch','species':'R'}]}]})
        self.assertEqual(c.prompt['slots'][0]['options'][0]['target_meanings']['-2'],'ALLY')
        self.assertEqual(c.fallback()['slot_1']['target'],0)
        with self.assertRaises(InvalidChoice): c.build({'slot_0':{'option':0,'target':1},'slot_1':{'option':0,'target':0}})
    def test_joint_forced_switch_one_reserve(self):
        c=doubles_choice({'slots':[{'slot':i,'options':[{'type':'switch','species':'r'},{'type':'pass'}]} for i in range(2)]})
        with self.assertRaises(InvalidChoice): c.build({'slot_0':{'option':0,'target':None},'slot_1':{'option':0,'target':None}})
        with self.assertRaises(InvalidChoice): c.build({'slot_0':{'option':1,'target':None},'slot_1':{'option':1,'target':None}})
        self.assertEqual({c.fallback()['slot_0']['type'],c.fallback()['slot_1']['type']},{'switch','pass'})
        self.assertEqual(len(pokemon_candidates(c)),2)
    def test_message_validates_recipients_lengths_and_duplicates(self):
        raw=ww_raw(); raw['game_state']['alive'].remove('P2'); raw['new_messages']=[{'seq':3,'sender':0,'type':'chat','content':'Vote P3','recipients':[]}]
        end=object(); c=message_choice(raw,2,lambda t,r:(t,r),end)
        self.assertEqual(c.build({'decision':'send','message':'Vote P3','recipient':3}),('Vote P3',[3]))
        self.assertIs(c.fallback(),end)
        for msg,recipient in [('hello',0),('hello',2),('x '*51,None),('  vote   p3 ',None),('',None),('x'*501,None)]:
            with self.assertRaises(InvalidChoice): c.build({'decision':'send','message':msg,'recipient':recipient})
    def test_resume_discussion_quota(self):
        raw=ww_raw(); raw['new_messages']=[{'seq':i,'sender':0,'type':'chat','content':'hi'} for i in range(5)]
        t=DiscussionTracker(); self.assertFalse(t.begin(raw)); self.assertEqual(t.used,5)
    def test_manager_controls_structured_battle(self):
        c=doubles_choice({'slots':[{'slot':i,'options':[{'type':'move','move_id':'attack','targets':[1,2]}]} for i in range(2)]})
        first={'slot_0':{'option':0,'target':1},'slot_1':{'option':0,'target':1}}
        final={'slot_0':{'option':0,'target':2},'slot_1':{'option':0,'target':1}}
        calc={'candidates':[{'approach':'focus fire','benefit':'test','risk':'test','answer':first}]}
        e=engine(Provider(final),Provider(calc),Provider(ANALYSIS)); result=e.decide(c,state(),CONTEXT)
        self.assertEqual(result['slot_0']['target'],2); self.assertEqual(e.metrics[-1]['source'],'manager')
    def test_manager_controls_werewolf_message(self):
        raw=ww_raw(); raw['observation']='=== Werewolf ===\nYour role: SEER\nYour investigations: Player2 is wolf\nDay 1 | phase day_vote | alive 14/14'
        c=message_choice(raw,5,lambda t,r:(t,r),object())
        manager={'decision':'send','message':'Please examine Player2.','recipient':None}
        calc={'candidates':[{'approach':'ask','benefit':'test','risk':'test','answer':{'decision':'send','message':'Who do you suspect?','recipient':1}}]}
        e=engine(Provider(manager),Provider(calc)); result=e.decide(c,state('messaging',raw),NS(game_type='werewolf',seat_position=0))
        self.assertEqual(result,('Please examine Player2.',None)); self.assertEqual(e.role_features['confirmed_wolves'],[2]); self.assertEqual(e.metrics[-1]['source'],'manager')

if __name__=='__main__': unittest.main()
