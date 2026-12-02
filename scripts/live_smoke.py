"""Real provider smoke test; never prints credentials or SDK error bodies."""
import asyncio,json,os,time
from pathlib import Path
from dotenv import load_dotenv
from openai import AsyncOpenAI
from app.agent import Planner,Settings
from app.intelligence import generate
from app import db
load_dotenv(Path(__file__).resolve().parents[1]/'.env')
async def main():
    client=AsyncOpenAI(max_retries=0,timeout=60)
    p=Planner(Settings(mode='openai',model=os.getenv('OPENAI_MODEL','gpt-5-mini'),reasoning=os.getenv('OPENAI_REASONING','medium'),timeout=90),client)
    path=Path('/tmp/invest-iq-live-smoke.sqlite3');db.init_db(path);snapshot=db.portfolio(path,'demo-01')
    started=time.monotonic()
    r=await generate(p,'Summarise my portfolio snapshot. Explain contributions versus current value.',[],snapshot)
    print(json.dumps({'kind':r['kind'],'passed':r['evaluation']['passed'],'checks':r['evaluation']['checks'],'message':r['message'],'explanation':r.get('explanation'),'elapsed_seconds':round(time.monotonic()-started,1)}))
    await client.close()
if __name__=='__main__':asyncio.run(main())
