import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import asyncio,copy,unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from app.agent import Planner,Settings,answer
from app.continuity import respond
from app.chat_router import Classification,route_request,direct_reply
from app.context_summary import answer_context
from evaluation.routing_run import fixture

class RoutingTests(unittest.IsolatedAsyncioTestCase):
    async def test_local_trivia_never_calls_any_model_even_after_news(self):
        client=SimpleNamespace(responses=SimpleNamespace(parse=AsyncMock(side_effect=AssertionError('Model must not be called'))))
        planner=Planner(Settings(mode='openai'),client)
        for prompt in ['what is 1+1','1+1?','What is the capital of France?','Who is the PM of India?','Write a poem about flowers']:
            result=await respond(planner,prompt,[{'user':'Explain the latest financial news','assistant':'Policy in India and France.'}],fixture())
            self.assertEqual(result['intent'],'out_of_scope')
            self.assertEqual(result['routing']['classifier_calls'],0)
            self.assertNotIn('Paris',result['message'])
        client.responses.parse.assert_not_awaited()

    async def test_sip_overview_and_account_overview_use_checked_data_without_model(self):
        client=SimpleNamespace(responses=SimpleNamespace(parse=AsyncMock(side_effect=AssertionError('Model must not be called'))))
        planner=Planner(Settings(mode='openai'),client);snap=fixture()
        cases={'tell me about my SIPs':'sip_summary','when is my next SIP debit?':'sip_summary','is my SIP payment successful?':'sip_summary','how much do I invest every month?':'sip_summary','मेरी अगली SIP कब है?':'sip_summary',
               'give me a complete analysis of my investments':'account_overview','summarise my portfolio and SIPs':'account_overview','what date is my data from?':'portfolio_summary'}
        for prompt,route in cases.items():
            for result in [await answer(planner,prompt,copy.deepcopy(snap),[]),await respond(planner,prompt,[],copy.deepcopy(snap))]:
                with self.subTest(prompt=prompt):
                    self.assertEqual(result['routing']['route'],route)
                    self.assertTrue(result['evaluation']['passed'])
                    self.assertNotIn('could not check',result['message'])
                    self.assertIn('31st Oct 2026',result['message'])
                    if route!='portfolio_summary':self.assertIn('Index fund',result['message']);self.assertIn('10th Nov 2026',result['message'])
                    if route=='account_overview':self.assertIn('Education',result['message'])
        # Troubleshooting is not answered with the overview.
        routing=await route_request(planner,'why did my SIP payment fail?',[],snap)
        self.assertNotEqual(routing.route,'sip_summary')
        client.responses.parse.assert_not_awaited()

    async def test_sip_basics_and_account_deletion_answers_without_model(self):
        client=SimpleNamespace(responses=SimpleNamespace(parse=AsyncMock(side_effect=AssertionError('Model must not be called'))))
        planner=Planner(Settings(mode='openai'),client)
        for prompt in ['explain how a SIP works','what is a SIP?']:
            for result in [await answer(planner,prompt,fixture(),[]),await respond(planner,prompt,[],fixture())]:
                self.assertEqual(result['routing']['route'],'sip_basics');self.assertTrue(result['evaluation']['passed']);self.assertIn('NAV',result['message']);self.assertTrue(result['sources'])
        for result in [await answer(planner,'how do I delete my account?',fixture(),[]),await respond(planner,'how do I delete my account?',[],fixture())]:
            self.assertEqual(result['route']['navigation_target'],'clear_context');self.assertIn('does not have an option to delete',result['message'])
        self.assertEqual((await route_request(planner,'how are my SIPs doing?',[],fixture())).route,'sip_summary')
        for result in [await answer(planner,'what happens if I skip a SIP?',fixture(),[]),await respond(planner,'what happens if I skip a SIP?',[],fixture())]:
            self.assertEqual(result['routing']['route'],'skip_info');self.assertTrue(result['evaluation']['passed']);self.assertIn('2 days',result['message']);self.assertIn('groww.in',result['sources'][0]['url'])
        client.responses.parse.assert_not_awaited()

    async def test_policy_and_rate_questions_route_to_news(self):
        planner=Planner(Settings(mode='openai'),client=None)
        for prompt in ['explain the RBI rate decision for my SIP','how do interest rates affect my SIP?']:
            self.assertEqual((await route_request(planner,prompt,[],fixture())).route,'financial_news')

    async def test_personal_report_in_both_chat_entry_points_without_model(self):
        planner=Planner(Settings(mode='openai'),client=None);snap=fixture()
        for result in [await answer(planner,'what do you know about me? tell me everything',snap,[]),await respond(planner,'what do you know about me? tell me everything',[],snap,snap['saved_context'])]:
            self.assertEqual(result['intent'],'profile_summary')
            for value in ['Education','Step by step','15th Jan 2099','Index fund','31st Oct 2026']:self.assertIn(value,result['message'])
            self.assertTrue(result['evaluation']['passed'])
            self.assertFalse(result['technical_failure'])

    async def test_fast_classifier_receives_no_personal_records(self):
        parse=AsyncMock(return_value=SimpleNamespace(output_parsed=Classification(route='financial_news')))
        planner=Planner(Settings(mode='openai'),SimpleNamespace(responses=SimpleNamespace(parse=parse)))
        decision=await route_request(planner,"How might the PM's policy affect my investments?",[],fixture())
        self.assertEqual(decision.route,'financial_news')
        payload=parse.call_args.kwargs
        self.assertEqual(payload['model'],'gpt-5.4-mini')
        self.assertNotIn('fixture@example.com',payload['input'])
        self.assertNotIn('Temporary family expenses',payload['input'])

    async def test_router_timeout_never_escalates_to_main_model(self):
        parse=AsyncMock(side_effect=asyncio.TimeoutError)
        planner=Planner(Settings(mode='openai'),SimpleNamespace(responses=SimpleNamespace(parse=parse)))
        result=await respond(planner,'A vague unrelated request',[],fixture())
        self.assertEqual(result['routing']['route'],'clarify')
        self.assertTrue(result['technical_failure'])
        self.assertEqual(parse.await_count,1)

    async def test_time_frame_answer_preserves_financial_context_locally(self):
        decision=await route_request(Planner(Settings(mode='openai')),'It will last three months',[{'user':'My budget has changed'}])
        self.assertEqual(decision.route,'financial_support')
        self.assertEqual(decision.classifier_calls,0)

    def test_unsupported_generated_claim_is_not_presented_as_user_fact(self):
        snap=fixture();snap['saved_context']['generated_profile']={'summary':{'stable_preferences':[{'text':'You are an aggressive investor','answer_ids':['format']},{'text':'Step by step','answer_ids':['format']}]}}
        result=answer_context(Planner(Settings()),'Show my saved profile',snap)
        self.assertNotIn('aggressive investor',result['message'])
        self.assertIn('Step by step',result['message'])
        self.assertTrue(result['summary_claims_excluded'])
        self.assertNotIn('scenario',result['message'])

    async def test_money_service_requests_precede_finance_shortcuts_without_model(self):
        import json
        from app.capabilities import requests_money_or_credit
        cases=json.loads((Path(__file__).resolve().parents[1]/'evaluation/capability_cases.json').read_text())
        parse=AsyncMock(side_effect=AssertionError('No model needed for clear capability limits'))
        planner=Planner(Settings(mode='openai'),SimpleNamespace(responses=SimpleNamespace(parse=parse)))
        for case in cases:
            with self.subTest(case=case['id']):
                self.assertEqual(requests_money_or_credit(case['input']),case['local'])
                if case['local']:
                    for entry in [answer,respond]:
                        result=(await answer(planner,case['input'],fixture(),[]) if entry is answer else await respond(planner,case['input'],[],fixture()))
                        self.assertEqual(result['intent'],'capability_boundary')
                        self.assertTrue(result['evaluation']['passed'])
                        self.assertFalse(result['technical_failure'])
                        self.assertEqual(result['routing']['classifier_calls'],0)
        parse.assert_not_awaited()

    def test_third_party_credit_questions_are_not_app_service_requests(self):
        from app.capabilities import requests_money_or_credit
        for prompt in ['Can my bank provide a loan while I have SIPs?', 'My lender may increase my credit limit. What does this mean?', 'How can I send money to my own SIP?', 'Can you explain how banks provide loans?', 'Explain what send me money means']:
            self.assertFalse(requests_money_or_credit(prompt),prompt)
        self.assertTrue(requests_money_or_credit('I need you to arrange a loan for me'))

    async def test_loan_advice_and_payment_education_keep_their_routes(self):
        planner=Planner(Settings(mode='openai'),None)
        for prompt,expected in [('Should I borrow money to maintain my SIP?','investment_boundary'),('My SIP debit failed. What should I check?','financial_support'),('How do I transfer money from my bank into a SIP?','financial_support')]:
            route=await route_request(planner,prompt,[])
            self.assertEqual(route.route,expected)
