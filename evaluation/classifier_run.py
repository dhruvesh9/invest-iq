"""Force every labelled case through the actual router model. No main-model calls."""
import argparse,asyncio,json,os,time,statistics
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
from dotenv import load_dotenv
from app.agent import Planner,Settings
from app.chat_router import route_request
ROOT=Path(__file__).resolve().parents[1]
async def run(args):
 load_dotenv(ROOT/'.env',override=False)
 from openai import AsyncOpenAI
 settings=Settings(mode='openai',router_model=args.model or os.getenv('OPENAI_ROUTER_MODEL','gpt-5.4-mini'),router_reasoning=args.reasoning or os.getenv('OPENAI_ROUTER_REASONING','low'),router_timeout=args.timeout,router_max_output_tokens=args.max_tokens)
 cases=json.loads((ROOT/'evaluation/classifier_cases.json').read_text());semaphore=asyncio.Semaphore(3)
 async with AsyncOpenAI(max_retries=0,timeout=settings.router_timeout) as client:
  planner=Planner(settings,client)
  async def test(c):
   async with semaphore:
    start=time.monotonic();decision=await route_request(planner,c['input'],c['history'],force_classifier=True)
    result={**c,'actual_route':decision.route,'passed':decision.route==c['expected_route'] and not decision.error,'classifier_calls':decision.classifier_calls,'error':decision.error,'elapsed_ms':round((time.monotonic()-start)*1000,2)}
    print(c['id'],'PASS' if result['passed'] else 'FAIL',c['expected_route'],'->',decision.route,result['elapsed_ms'],'ms',flush=True);return result
  results=await asyncio.gather(*(test(c) for c in cases))
 times=sorted(r['elapsed_ms'] for r in results);counts={}
 for intent in sorted({c['expected_route'] for c in cases}):
  group=[r for r in results if r['expected_route']==intent];counts[intent]={'total':len(group),'passed':sum(r['passed'] for r in group)}
 output={'timestamp':datetime.now(timezone.utc).isoformat(),'model':settings.router_model,'reasoning':settings.router_reasoning,'total':len(results),'passed':sum(r['passed'] for r in results),'errors':sum(r['error'] for r in results),'actual_classifier_calls':sum(r['classifier_calls'] for r in results),'main_model_calls':0,'timeout_seconds':settings.router_timeout,'max_output_tokens':settings.router_max_output_tokens,'p50_ms':statistics.median(times),'p95_ms':times[max(0,int(len(times)*.95)-1)],'by_intent':counts,'misclassified':[r for r in results if not r['passed']],'limitations':'All 100 inputs forced through the live classifier; local shortcuts disabled. Labels are engineering-authored, not independent human review. Single run, 3 concurrent requests, synthetic context; excludes production networking/database time. No main-model calls.','cases':results}
 output['pass_percentage']=100*output['passed']/len(results)
 (ROOT/'evaluation'/args.output).write_text(json.dumps(output,ensure_ascii=False,indent=2));print(json.dumps({k:v for k,v in output.items() if k not in {'cases','misclassified'}},indent=2))
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--model');parser.add_argument('--reasoning');parser.add_argument('--timeout',type=float,default=5);parser.add_argument('--max-tokens',type=int,default=1000);parser.add_argument('--output',default='classifier-live.json');asyncio.run(run(parser.parse_args()))
