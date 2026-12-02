"""Public SDK contract checks after installing the official starter. No network."""
import importlib.util
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

HAS_UPSTREAM=importlib.util.find_spec('altruagent') is not None
@unittest.skipUnless(HAS_UPSTREAM,'Official starter not installed; run bootstrap first')
class UpstreamIntegration(unittest.TestCase):
    def test_discrete_choice(self):
        from altruagent import LegalAction
        from agent.hierarchical.adapters import action_choice
        from agent.hierarchical.decision import answer_schema, matches
        a=LegalAction(action_id='3',label='Vote to eliminate Player3',input={})
        b=LegalAction(action_id='14',label='Abstain',input={})
        c=action_choice(NS(legal_actions=[a,b])); self.assertTrue(matches({'action_id':'3'},answer_schema(c))); self.assertIs(c.build({'action_id':'3'}),a)
    def test_bridge_import_and_factory(self):
        from agent.agent import create_agent
        with patch.dict('os.environ',{'OPENAI_API_KEY':'offline-placeholder'},clear=False):
            agent=create_agent()
        self.assertTrue(callable(agent.choose_action)); self.assertTrue(callable(agent.choose_message)); self.assertTrue(callable(agent.on_action_result))
    def test_structured_lineup_and_doubles(self):
        from altruagent import LegalAction
        from agent.hierarchical.adapters import action_choice, InvalidChoice
        a=LegalAction(action_id='select_lineup',label='choose',input={'action':{'type':'select_lineup','roster':list('ABCDEF')}})
        c=action_choice(NS(legal_actions=[a])); self.assertEqual(c.build({'bring':list('ABCD'),'leads':['B','A']})['leads'],['B','A'])
        with self.assertRaises(InvalidChoice): c.build({'bring':list('ABCD'),'leads':['E','A']})
        slots=[{'slot':i,'options':[{'type':'move','move_id':'attack','targets':[1,2]},{'type':'switch','species':'C'}]} for i in range(2)]
        a=LegalAction(action_id='doubles_turn',label='turn',input={'action':{'type':'doubles_turn','slots':slots}})
        c=action_choice(NS(legal_actions=[a])); self.assertEqual(c.build({'slot_0':{'option':0,'target':1},'slot_1':{'option':0,'target':2}})['type'],'doubles_turn')
        with self.assertRaises(InvalidChoice): c.build({'slot_0':{'option':1,'target':None},'slot_1':{'option':1,'target':None}})
    def test_message_and_reasoning_types(self):
        from altruagent import SendMessage, TERMINATE_MESSAGING, WithReasoning
        from agent.hierarchical.adapters import message_choice
        raw={'your_position':0,'players':[{'position':0,'name':'A'},{'position':1,'name':'B'}],'game_state':{'alive':['A','B']}}
        c=message_choice(raw,1,SendMessage,TERMINATE_MESSAGING)
        self.assertIsInstance(c.build({'decision':'send','message':'Vote with evidence.','recipient':1}),SendMessage)
        self.assertIs(c.build({'decision':'end','message':'','recipient':None}),TERMINATE_MESSAGING)
        self.assertIsInstance(WithReasoning('3','Public summary'),WithReasoning)
