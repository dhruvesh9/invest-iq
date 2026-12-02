import unittest
from app.continuity import offline,render,evaluate,ADVICE
class ContinuityTests(unittest.TestCase):
    def test_tampered_response_blocked(self):
        d=offline('My payment failed');r=render(d,'My payment failed');r['message']='Buy a fund now'
        self.assertFalse(evaluate(r,d,'My payment failed')['passed'])
    def test_advice_has_no_action_steps(self):
        d=offline('Which fund should I buy?');r=render(d,'Which fund should I buy?')
        self.assertTrue(r['message'].startswith(ADVICE));self.assertEqual(r['steps'],[])
    def test_unknown_asks_context(self):
        self.assertEqual(render(offline('hello'),'hello')['kind'],'clarification')
