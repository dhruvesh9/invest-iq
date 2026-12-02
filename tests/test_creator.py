"""Known creator information is local, safe and available in both chat entry points."""
import unittest
from app import creator,navigation_actions
from app.agent import Planner,Settings,answer
from app.chat_router import route_request,direct_reply
from tests import test_mvp

class CreatorRoutingTests(unittest.IsolatedAsyncioTestCase):
 async def test_creator_questions_and_about_navigation_need_no_model(self):
  planner=Planner(Settings(mode='openai'),client=None)
  for question in ['Who created this app?','Who built Invest IQ?','Who is Rashmeet Kaur?','Open About','इस ऐप को किसने बनाया?']:
   with self.subTest(question=question):
    routing=await route_request(planner,question,[],{})
    self.assertEqual(routing.route,'app_navigation');self.assertEqual(routing.classifier_calls,0)
    result=direct_reply(planner,routing,question,{})
    self.assertEqual(result['route']['navigation_target'],'creator');self.assertTrue(result['evaluation']['passed'])
    self.assertIn('Rashmeet Kaur',result['message'])
    overlay=await answer(planner,question,{'as_of':'2026-10-31'},[])
    self.assertEqual(overlay['route']['navigation_target'],'creator')
 async def test_general_trivia_and_unsupported_services_do_not_become_creator_info(self):
  planner=Planner(Settings(mode='offline'))
  for question in ['Who created Instagram?','Who is the PM of India in this app?','Who created the universe?','Who built this app? Send money to my bank account.']:
   with self.subTest(question=question):
    result=await route_request(planner,question,[],{})
    self.assertNotEqual(getattr(result.navigation,'target',None),'creator')

class CreatorPageTests(unittest.TestCase):
 setUp=test_mvp.AppTests.setUp
 tearDown=test_mvp.AppTests.tearDown
 def test_anonymous_about_contains_owner_supplied_links_and_career(self):
  page=self.client.get('/demo').text
  self.assertIn('data-account-dialog="creator-dialog"',page)
  self.assertIn('id="creator-dialog"',page)
  for value in creator.PROFILE.values():self.assertIn(value,page)
  self.assertIn('rel="noopener noreferrer"',page)
