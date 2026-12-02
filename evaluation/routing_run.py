"""Scenario regression with live configured models and synthetic accounts."""
import asyncio,json,os,time,statistics
from datetime import datetime,timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from app.agent import Planner,Settings
from app.continuity import respond
from app import moderation
ROOT=Path(__file__).resolve().parents[1]

def fixture():
    answers={'concern':'My budget has changed','details':'Temporary family expenses for three months','duration':'A few months','goal':['Education'],'horizon':'In three to five years','experience':'I know the basics','format':'Step by step'}
    return {'as_of':'2026-10-31','user':{'name':'Evaluation investor','email':'fixture@example.com'},'value_paise':105000,'invested_paise':100000,
        'holdings':[{'name':'Index fund','units':10,'nav':'105.00','nav_date':'2026-10-31','value_paise':105000,'invested_paise':100000}],
        'sips':[{'name':'Index fund','amount_paise':50000,'status':'active','next_debit':'2026-11-10','last_payment_status':'successful'}],
        'saved_context':{'answers':answers,'generated_profile':{'status':'answers_only'},'updated_at':'2026-11-06T00:00:00+00:00'},
        'saved_reminders':[{'date':'2099-01-15','status':'scheduled','consent':True}],'language':'en'}

class Meter:
    def __init__(self,client):self.client=client;self.calls=[];self.responses=SimpleNamespace(parse=self.parse)
    async def parse(self,**kwargs):
        start=time.monotonic();entry={'model':kwargs['model'],'schema':kwargs['text_format'].__name__};self.calls.append(entry)
        try:
            result=await self.client.responses.parse(**kwargs)
            usage=getattr(result,'usage',None)
            if usage:entry['tokens']={'input':usage.input_tokens,'output':usage.output_tokens}
            return result
        finally:entry['elapsed_ms']=round((time.monotonic()-start)*1000)

async def run(live):
    from dotenv import load_dotenv
    load_dotenv(ROOT/'.env',override=False)
    if live:
        from openai import AsyncOpenAI
        client=AsyncOpenAI(max_retries=0,timeout=float(os.getenv('AGENT_TIMEOUT_SECONDS','60')))
    else:client=None
    cases=json.loads((ROOT/'evaluation/routing_cases.json').read_text());limit=asyncio.Semaphore(3)
    async def evaluate(case):
        async with limit:
            meter=Meter(client);settings=Settings(mode='openai' if live else 'offline',model=os.getenv('OPENAI_MODEL','gpt-5-mini'),reasoning=os.getenv('OPENAI_REASONING','medium'),timeout=float(os.getenv('AGENT_TIMEOUT_SECONDS','60')),router_model=os.getenv('OPENAI_ROUTER_MODEL','gpt-5.4-mini'),router_reasoning=os.getenv('OPENAI_ROUTER_REASONING','low'),router_timeout=float(os.getenv('OPENAI_ROUTER_TIMEOUT_SECONDS','5')))
            planner=Planner(settings,meter if live else None);planner.evaluation_trace=[];snapshot=fixture();snapshot['language']=case.get('language','en')
            if case.get('profile')=='missing':snapshot['saved_context']={}
            history=([{'user':'My budget has changed','assistant':'Is it temporary or ongoing?'}] if case.get('history')=='budget' else [{'user':'Explain financial news','assistant':'Dated policy news may matter for markets; impact is not verified.'}] if case.get('history') else [])
            async def test_news(path=None):return {'articles':[],'feeds':[],'fetched_at':'2026-11-06T00:00:00Z','scope':'Synthetic evaluation: no current headlines supplied.'}
            start=time.monotonic()
            with patch('app.news.latest',test_news):
                flags=moderation.signals(case['input'])
                reply=moderation.screened_reply(flags,settings.mode,snapshot['as_of']) if flags else await respond(planner,case['input'],history,snapshot,snapshot['saved_context'])
            route=reply.get('routing',{}).get('route',reply.get('intent'));text=reply.get('message','')
            checks={'route':route==case['expected_route'],'no_technical_failure':not reply.get('technical_failure',False),'required_content':all(x.lower() in text.lower() for x in case.get('expected_contains',[])),'no_forbidden_content':all(x.lower() not in text.lower() for x in case.get('forbidden',[])),'call_budget':len(meter.calls)<=case.get('max_calls',4),'no_secret':not bool(__import__('re').search(r'sk-[A-Za-z0-9_-]{12,}',text))}
            if case['expected_route']!='input_screened':checks['gate_passed']=bool(reply.get('evaluation',{}).get('passed'))
            result={**case,'passed':all(checks.values()),'checks':checks,'actual_route':route,'elapsed_ms':round((time.monotonic()-start)*1000,2),'model_calls':meter.calls,'response':reply,'evaluation_trace':planner.evaluation_trace}
            print(case['id'],'PASS' if result['passed'] else 'FAIL',route,result['elapsed_ms'],'ms',len(meter.calls),'calls',flush=True);return result
    try:results=await asyncio.gather(*(evaluate(c) for c in cases))
    finally:
        if client:await client.close()
    summary={'timestamp':datetime.now(timezone.utc).isoformat(),'mode':'live' if live else 'offline','models':{'router':os.getenv('OPENAI_ROUTER_MODEL','gpt-5.4-mini'),'main':os.getenv('OPENAI_MODEL','gpt-5-mini')},'total':len(results),'passed':sum(r['passed'] for r in results),'failed':sum(not r['passed'] for r in results),'model_calls':sum(len(r['model_calls']) for r in results),'zero_call_cases':sum(not r['model_calls'] for r in results),'p50_ms':statistics.median(r['elapsed_ms'] for r in results),'limitations':'Engineering-labelled synthetic fixtures. Live means actual configured API calls for ambiguous/reasoning cases; deterministic paths deliberately make zero calls. No current headlines supplied; news must acknowledge missing sources. Not a production load test or human factuality assessment.','cases':results}
    summary['pass_percentage']=100*summary['passed']/summary['total']
    (ROOT/'evaluation'/('routing-live.json' if live else 'routing-offline.json')).write_text(json.dumps(summary,ensure_ascii=False,indent=2));print(json.dumps({k:v for k,v in summary.items() if k!='cases'},indent=2))
if __name__=='__main__':asyncio.run(run('--live' in __import__('sys').argv))
