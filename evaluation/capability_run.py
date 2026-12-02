"""Funding-boundary regression: local zero-call rules and forced live classifier."""
import asyncio,json,os,time
from pathlib import Path
from datetime import datetime,timezone
from dotenv import load_dotenv
from app.agent import Planner,Settings
from app.chat_router import route_request,direct_reply
from app.capabilities import requests_money_or_credit
ROOT=Path(__file__).resolve().parents[1]
async def run():
 load_dotenv(ROOT/'.env',override=False)
 from openai import AsyncOpenAI
 settings=Settings(mode='openai',router_model=os.getenv('OPENAI_ROUTER_MODEL','gpt-5.4-mini'),router_reasoning=os.getenv('OPENAI_ROUTER_REASONING','low'),router_timeout=8)
 cases=json.loads((ROOT/'evaluation/capability_cases.json').read_text());sem=asyncio.Semaphore(3)
 async with AsyncOpenAI(max_retries=0,timeout=8) as client:
  planner=Planner(settings,client)
  async def test(case):
   async with sem:
    start=time.monotonic();decision=await route_request(planner,case['input'],[],force_classifier=True)
    local=requests_money_or_credit(case['input']);checks={'classifier':decision.route==case['expected_route'] and not decision.error,'local_guard':local==case['local']}
    if case['local']:
     actual=await route_request(Planner(settings,None),case['input'],[])
     response=direct_reply(planner,actual,case['input'])
     checks.update(zero_model_calls=actual.classifier_calls==0,clear_boundary=response['intent']=='capability_boundary' and not response['technical_failure'] and response['evaluation']['passed'])
    result={**case,'actual_route':decision.route,'passed':all(checks.values()),'checks':checks,'elapsed_ms':round((time.monotonic()-start)*1000,2)}
    print(case['id'],'PASS' if result['passed'] else 'FAIL',decision.route,checks,flush=True);return result
  results=await asyncio.gather(*(test(c) for c in cases))
 report={'timestamp':datetime.now(timezone.utc).isoformat(),'model':settings.router_model,'reasoning':settings.router_reasoning,'total':len(results),'passed':sum(r['passed'] for r in results),'classifier_calls':len(results),'main_model_calls':0,'limitations':'Synthetic engineered cases; every input sent to the live classifier. Local funding cases also checked without a model. Educational cases measure routing, not loan advice correctness.','cases':results}
 report['zero_call_cases']=sum(c['local'] for c in cases)
 report['pass_percentage']=100*report['passed']/report['total'];report['p50_ms']=__import__('statistics').median(r['elapsed_ms'] for r in results)
 (ROOT/'evaluation/capability-live.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps({k:v for k,v in report.items() if k!='cases'},indent=2))
if __name__=='__main__':asyncio.run(run())
