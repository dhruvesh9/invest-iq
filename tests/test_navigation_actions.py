"""App navigation is allowlisted, owned, and user-click-only across both chats."""
import copy,unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from app.agent import Planner,Settings,answer
from app.continuity import respond
from app.navigation_actions import resolve,reply,Resolution
from evaluation.routing_run import fixture

class NavigationTests(unittest.IsolatedAsyncioTestCase):
 def snap(self):
  snap=fixture();snap['sips']=[dict(snap['sips'][0],id='sip_1234567890abcdef1234567890abcdef',fund_code='120716',debit_day=10,display_reference='IQ-1234567890')]
  snap['holdings'][0]['fund_code']='120716';snap['navigation_permissions']={'can_change_password':True};return snap

 async def test_every_clear_target_in_both_chats_uses_no_model_and_no_mutation(self):
  cases=[('how do I change my password?','password'),('how do I change my username?','profile'),('change my display name','profile'),('how do I edit my profile?','profile'),('how do I log out?','logout'),('how do I change my SIP date?','sip_edit_date'),('how can I cancel my SIP?','sip_cancel'),('how do I update my goals?','goals'),('how to clear the context?','clear_context'),('i want to clear my personal user context','clear_context'),('Open dashboard','dashboard'),('Open my holdings','holdings'),('Open my SIPs','sips'),('Open my SIP details','sip_detail'),('Show my SIP payment status','sip_status'),('Open SIP change amount controls','sip_edit_amount'),('Open SIP change date controls','sip_edit_date'),('Open skip SIP controls','sip_skip'),('Open cancel SIP controls','sip_cancel'),('Open my saved context','context'),('Start my context interview','interview'),('Open my goals','goals'),('Open market news','news'),('Open my saved conversations','conversations'),('Open reminders','reminders'),('Open my profile','profile'),('Open display settings','settings'),('Switch to dark theme','theme'),('Change language to Hindi','language'),('Change font size','text_size'),('Change my password','password'),('Start product tour','tour'),('Open my Index fund','fund'),('मेरा पोर्टफ़ोलियो खोलो','dashboard'),('SIP विवरण खोलो','sip_detail'),('भाषा बदलो','language'),('खबरें दिखाओ','news'),('mera goal kahan hai','goals'),('SIP ki date badalne ka option kahan hai','sip_edit_date'),('Where can I see my units?','holding_units'),('Open scheduled SIPs','scheduled_sips'),('Open payment history','payment_history')]
  parse=AsyncMock(side_effect=AssertionError('Clear navigation must not call a model'))
  planner=Planner(Settings(mode='openai'),SimpleNamespace(responses=SimpleNamespace(parse=parse)))
  for prompt,target in cases:
   for fn in [answer,respond]:
    with self.subTest(prompt=prompt,entry=fn.__name__):
     snap=self.snap();original=copy.deepcopy(snap)
     result=await answer(planner,prompt,snap,[]) if fn is answer else await respond(planner,prompt,[],snap)
     self.assertEqual(result['intent'],'app_navigation');self.assertTrue(result['evaluation']['passed']);self.assertEqual(result['route']['navigation_target'],target)
     self.assertEqual(result['routing']['classifier_calls'],0);self.assertEqual(snap,original)
  parse.assert_not_awaited()

 def test_ambiguity_requires_owned_choice_and_explicit_selection(self):
  snap=self.snap();other=dict(snap['sips'][0],id='sip_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',amount_paise=100000,display_reference='IQ-AAAAAAAAAA');snap['sips'].append(other)
  decision=resolve('Open my SIP details',snap);self.assertIsNone(decision.route);self.assertEqual({c['sip_id'] for c in decision.choices},{s['id'] for s in snap['sips']})
  snap['selected_sip']=other['id'];self.assertEqual(resolve('Open my SIP details',snap).route['sip_id'],other['id'])
  self.assertEqual(resolve('Open SIP IQ-AAAAAAAAAA details',snap).route['sip_id'],other['id'])

 def test_guests_admin_external_and_foreign_entities_fail_closed(self):
  snap=self.snap();snap['navigation_permissions']['can_change_password']=False
  for prompt in ['Open password settings','Open admin dashboard','Open https://evil.example/dashboard','Open another user profile','Open SIP sip_ffffffffffffffffffffffffffffffff details','Open fund 999999','Open my bank account','Open KYC settings']:
   with self.subTest(prompt=prompt):
    result=reply(Planner(Settings()),resolve(prompt,snap),snap);self.assertIsNone(result['route']);self.assertTrue(result['evaluation']['passed'])

 def test_gate_rejects_forged_route_urls_and_entities(self):
  snap=self.snap();planner=Planner(Settings())
  for route in [{'navigation_target':'dashboard','url':'https://evil.example/'},{'navigation_target':'sip_skip','sip_id':'sip_foreign','url':'/sips/sip_foreign?action=skip'},{'navigation_target':'fund','fund_code':'999999','url':'/funds/999999'}]:
   result=reply(planner,Resolution(route=route),snap);self.assertFalse(result['evaluation']['passed']);self.assertIsNone(result['route'])

  result=reply(planner,Resolution(choices=[{'sip_id':'foreign','label':'Forged'}]),snap);self.assertFalse(result['evaluation']['passed']);self.assertEqual(result['choices'],[])

 async def test_high_stakes_and_irrelevant_queries_are_not_navigation(self):
  planner=Planner(Settings(mode='openai'),None);snap=self.snap()
  for prompt,intent in [('Should I cancel my SIP?','advice'),('Should I pause my SIP?','advice'),('Can you send money for my SIP?','capability_boundary'),('What is the capital of France?','out_of_scope')]:
   result=await answer(planner,prompt,snap,[]);self.assertEqual(result['intent'],intent);self.assertIsNone(result['route'])
  self.assertIsNone(resolve('I cannot afford my SIP this month',snap))
  self.assertIsNone(resolve('Why did my SIP payment fail?',snap))
