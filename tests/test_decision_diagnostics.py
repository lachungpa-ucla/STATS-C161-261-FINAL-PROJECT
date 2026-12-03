"""Regression checks for deadline and sanitized diagnostic changes."""
import os
import time
import unittest
from unittest.mock import patch
from agent.hierarchical.decision import Config, error_diagnostic
from test_hierarchical import Provider, ANALYSIS, candidates, choice, state, CONTEXT, engine

class DiagnosticsTests(unittest.TestCase):
    def test_quota_before_rate_limit(self):
        class FakeError(Exception):
            status_code=429
        diagnostic=error_diagnostic(FakeError('insufficient_quota; private text'))
        self.assertEqual(diagnostic['category'],'insufficient_quota')
        self.assertEqual(diagnostic['http_status'],429)
        self.assertNotIn('private text',str(diagnostic))

    def test_nested_timeout(self):
        outer=RuntimeError('provider failed')
        outer.__cause__=TimeoutError('timed out')
        self.assertEqual(error_diagnostic(outer)['category'],'timeout')

    def test_provider_error_and_valid_manager(self):
        e=engine(Provider({'action_id':'b'}),analyzer=Provider(RuntimeError('HTTP 429 private text')),budget=3)
        records=[]
        e.telemetry.write=lambda kind,data:records.append((kind,data))
        self.assertEqual(e.decide(choice(),state(),CONTEXT),'b')
        metrics=e.metrics[-1]
        self.assertEqual(metrics['stage_status']['analyzer'],'provider_error')
        self.assertEqual(metrics['stage_status']['manager'],'valid')
        until=time.monotonic()+.5
        while not any(k=='provider_error' for k,d in records) and time.monotonic()<until:
            time.sleep(.005)
        errors=[d for k,d in records if k=='provider_error']
        self.assertEqual(errors[0]['http_status'],429)
        self.assertNotIn('private text',str(records))

    def test_local_deadline_and_busy(self):
        e=engine(Provider({'action_id':'b'}),analyzer=Provider(ANALYSIS,delay=1.4),budget=2.2)
        self.assertEqual(e.decide(choice(),state(),CONTEXT),'b')
        self.assertEqual(e.metrics[-1]['stage_status']['analyzer'],'local_deadline')
        self.assertEqual(e.decide(choice(),state(),CONTEXT),'b')
        self.assertEqual(e.metrics[-1]['stage_status']['analyzer'],'skipped_busy')

    def test_invalid_result_distinguished_from_provider_error(self):
        e=engine(Provider({'action_id':'bad'}),calculator=Provider(candidates('b')),analyzer=Provider({'bad':True}))
        self.assertEqual(e.decide(choice(),state(),CONTEXT),'b')
        self.assertEqual(e.metrics[-1]['stage_status']['analyzer'],'invalid_response')
        self.assertEqual(e.metrics[-1]['stage_status']['manager'],'invalid_response')
        self.assertEqual(e.metrics[-1]['source'],'calculator_fallback')

    def test_capture_records_selected_answer(self):
        e=engine(Provider({'action_id':'b'}))
        records=[]
        e.telemetry.capture=True
        e.telemetry.write=lambda kind,data:records.append((kind,data))
        self.assertEqual(e.decide(choice(),state(),CONTEXT),'b')
        outcome=next(d for k,d in records if k=='decision_outcome')
        self.assertEqual(outcome['selected_answer'],{'action_id':'b'})
        self.assertTrue(outcome['candidate_actions'])
        self.assertNotIn('_private',e.metrics[-1])

    def test_config_caps(self):
        with patch.dict(os.environ,{'HIER_DRAFT_SECONDS':'12','HIER_PREVIEW_SECONDS':'65','HIER_BATTLE_SECONDS':'18','HIER_WEREWOLF_SECONDS':'30'}):
            c=Config.from_env()
            self.assertEqual((c.draft_seconds,c.preview_seconds,c.battle_seconds,c.werewolf_seconds),(12,65,18,30))

    def test_nonfinite_config_rejected(self):
        with patch.dict(os.environ,{'HIER_BATTLE_SECONDS':'nan'}):
            with self.assertRaises(ValueError): Config.from_env()

if __name__=='__main__': unittest.main()
