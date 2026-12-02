import asyncio,json,os
from pathlib import Path
from dotenv import load_dotenv
from openai import AsyncOpenAI
from app.agent import Planner,Settings
from app.interview import build_profile
load_dotenv(Path(__file__).resolve().parents[1]/'.env')
async def main():
    client=AsyncOpenAI(max_retries=0,timeout=60)
    planner=Planner(Settings(mode='openai',model=os.getenv('OPENAI_MODEL','gpt-5-mini'),reasoning=os.getenv('OPENAI_REASONING','medium'),timeout=60),client)
    answers={'concern':'My budget has changed','details':'Temporary family expenses for three months.','goal':['Long-term savings'],'horizon':'Later than five years','experience':'I know the basics','format':'Step by step'}
    result=await build_profile(planner,answers)
    Path('evaluation/live-profile.json').write_text(json.dumps({'answers':answers,'profile':result},indent=2))
    print(json.dumps({'profile_status':result['status'],'summary_groups':list(result['summary'] or {}),'method':result['method']}))
    await client.close()
if __name__=='__main__':asyncio.run(main())
