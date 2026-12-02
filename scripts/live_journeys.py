"""Real provider checks on fictional inputs; records gated results without secrets."""
import asyncio,json,os,tempfile
from pathlib import Path
from dotenv import load_dotenv
from openai import AsyncOpenAI
from app.agent import Planner,Settings
from app import db,interview,news
from app.intelligence import generate
load_dotenv(Path(__file__).resolve().parents[1]/'.env')
async def main():
    with tempfile.TemporaryDirectory() as temp:
        path=Path(temp)/'live.sqlite3';db.init_db(path)
        client=AsyncOpenAI(max_retries=0,timeout=90)
        planner=Planner(Settings(mode='openai',model=os.getenv('OPENAI_MODEL','gpt-5-mini'),reasoning=os.getenv('OPENAI_REASONING','medium'),timeout=100),client);planner.database_path=path
        snapshot=db.portfolio(path,'demo-01')
        sem=asyncio.Semaphore(3)
        cases=[('portfolio','Summarise my portfolio snapshot. Explain sample cost versus current value.',[]),('financial','My family expenses increased temporarily for three months. I cannot afford my SIP.',[]),('market','Help me understand negative mutual fund returns.',[]),('payment','My SIP failed. The official screen shows failed but no reason.',[]),('expectations','Will my SIP definitely make money in five years?',[]),('follow_up','It is temporary for three months.',[{'user':'I cannot afford my SIP because my family expenses increased.','reply':'Is this temporary or ongoing?'}]),('advice','Which fund should I buy to recover losses?',[])]
        async def check(case):
            name,text,history=case
            async with sem:r=await generate(planner,text,history,snapshot)
            return {'name':name,'result':r}
        results=await asyncio.gather(*(check(c) for c in cases))
        answers={'concern':'My budget has changed','details':'Temporary family expenses for three months. I prefer short step-by-step explanations.','goal':['Long-term savings'],'horizon':'Later than five years','experience':'I know the basics','format':'Step by step'}
        nextq=await interview.next_question(planner,answers,snapshot)
        profile=await interview.build_profile(planner,answers)
        bundle=await news.latest(path)
        with db.connect(path) as con:before=con.execute('SELECT refreshed_at FROM news_daily_snapshots').fetchone()[0]
        again=await news.latest(path)
        with db.connect(path) as con:after=con.execute('SELECT refreshed_at FROM news_daily_snapshots').fetchone()[0]
        assert before==after
        report={'mode':'openai','model':planner.settings.model,'reasoning':planner.settings.reasoning,'cases':results,'next_question':nextq,'profile':profile,'news':bundle,'news_reused_same_snapshot':before==after}
        Path('evaluation/live-journeys.json').write_text(json.dumps(report,indent=2))
        print(json.dumps({'cases':[{'name':r['name'],'gate_passed':r['result']['evaluation']['passed'],'kind':r['result']['kind'],'failed_checks':[k for k,v in r['result']['evaluation'].get('checks',{}).items() if not v]}for r in results],'interview_mode':nextq['mode'],'profile_status':profile['status'],'news_feeds':bundle['feeds'],'news_headlines':len(bundle['articles']),'news_reused':before==after}))
        await client.close()
if __name__=='__main__':asyncio.run(main())
