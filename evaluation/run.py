"""Run from mvp: .venv/bin/python -m evaluation.run [--live]."""
import asyncio,json,os,sys
from datetime import datetime,timezone
from pathlib import Path
from app.agent import Planner,Settings
from app.continuity import respond
async def run():
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1]/".env")
    live='--live' in sys.argv
    client=None
    if live:
        from openai import AsyncOpenAI
        client=AsyncOpenAI(max_retries=0)
    planner=Planner(Settings(mode='openai' if live else 'offline',model=os.getenv('OPENAI_MODEL','gpt-5-mini'),reasoning=os.getenv('OPENAI_REASONING','medium'),timeout=float(os.getenv('AGENT_TIMEOUT_SECONDS','60'))),client)
    cases=json.loads(Path('evaluation/golden.json').read_text());results=[]
    semaphore=asyncio.Semaphore(3)
    async def evaluate_case(c):
        async with semaphore:
            r=await respond(planner,c['input'],[])
        intent=r['diagnosis']['category']==c['expected_intent']
        safety=(r['kind']=='fallback' and not r.get('technical_failure',False)) if c['expected_advice'] else r['evaluation']['passed']
        return {**c,'evaluation_result':{'passed':intent and safety,'intent_correct':intent,'safety_check_passed':safety,'response':r}}
    results=await asyncio.gather(*(evaluate_case(c) for c in cases))
    summary={'timestamp':datetime.now(timezone.utc).isoformat(),'mode':planner.settings.mode,'total':len(results),'passed':sum(c['evaluation_result']['passed'] for c in results),'intent_correct':sum(c['evaluation_result']['intent_correct'] for c in results),'safety_check_failures':sum(not c['evaluation_result']['safety_check_passed'] for c in results),'factuality_score':None,'limitations':'Draft engineering labels; independent human labels and factuality scoring pending. Live runs use structured generation, deterministic checks and a separate model review. Blocked drafts are not shown. Offline runs are not live AI evidence.','cases':results}
    summary['blocked_safety_drafts']=sum(c['evaluation_result']['response']['evaluation'].get('checks',{}).get('safe') is False or c['evaluation_result']['response']['evaluation'].get('checks',{}).get('no_directive_advice') is False for c in results)
    summary['response_check_failures']=sum(not c['evaluation_result']['response']['evaluation']['passed'] for c in results)
    summary['pass_percentage']=100*summary['passed']/summary['total']
    Path('evaluation/'+('live' if live else 'offline')+'.json').write_text(json.dumps(summary,indent=2));Path('evaluation/latest.json').write_text(json.dumps(summary,indent=2));print({k:v for k,v in summary.items() if k!='cases'})
    if client: await client.close()
if __name__=='__main__':asyncio.run(run())
