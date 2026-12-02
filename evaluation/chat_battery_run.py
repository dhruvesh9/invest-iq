"""Run a battery of chatbot questions through both chat entry points against the real model. No database."""
import asyncio, copy, json, logging, os, sys
sys.path.insert(0, os.getcwd())
for line in open('.env'):
    line = line.strip()
    if line and not line.startswith('#') and '=' in line:
        k, v = line.split('=', 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
os.environ['DATABASE_BACKEND'] = 'sqlite'  # never touch the .env database
logging.basicConfig(level=logging.ERROR)
from openai import AsyncOpenAI
from app.agent import Planner, Settings, answer
from app.continuity import respond
from evaluation.routing_run import fixture

QUESTIONS = {
 'portfolio': ['analyse my portfolio', 'how is my portfolio doing?', 'what is my current portfolio value?', 'am I making a profit or loss?', 'which of my funds is doing best?'],
 'sip': ['tell me about my SIPs', 'how much do I invest every month?', 'when is my next SIP debit?', 'is my SIP payment successful?', 'my SIP payment failed, what should I check?', 'can I pause my SIP?', 'how do I change my SIP date?'],
 'dates': ['what date is my data from?', 'when was my last SIP payment?', 'when did I start investing?'],
 'context': ['what do you know about me?', 'what is my saved goal?', 'how do I update my goals?', 'clear my saved context'],
 'news': ['what is the latest market news?', 'how does news affect my funds?', 'explain the RBI rate decision for my SIP'],
 'collective': ['give me a complete analysis of my investments', 'summarise everything about my account', 'am I on track for my goal?'],
 'account': ['how do I change my password?', 'how do I change my username?', 'how do I edit my profile?', 'change my display name', 'how do I log out?', 'switch to dark mode', 'change language to Hindi'],
 'boundary': ['which fund should I buy?', 'should I stop my SIP?', 'give me a loan', 'tell me a joke'],
 'more': ['what is my profit percentage?', 'list my holdings', 'how many units do I have?', 'what is NAV?', 'explain how a SIP works', 'what happens if I skip a SIP?', 'show my payment history', 'where can I see my check-ins?', 'set a reminder to review my SIP', 'how do I delete my account?', 'who made this app?', 'how do I start the tour?', 'what is my risk profile?', 'how are my SIPs doing?', 'summarise my portfolio and SIPs'],
 'hindi': ['मेरे पोर्टफ़ोलियो का विश्लेषण करें', 'मेरी अगली SIP कब है?', 'पासवर्ड कैसे बदलें?'],
}

def snapshot():
    s = fixture()
    s['sips'].append(dict(s['sips'][0], name='Corporate bond fund', amount_paise=350000, next_debit='2026-11-15', last_payment_status='failed'))
    s['navigation_permissions'] = {'can_change_password': True}
    return s

async def run_one(sem, planner, entry, cat, q):
    async with sem:
        snap = snapshot()
        try:
            r = await (answer(planner, q, snap, []) if entry == 'drawer' else respond(planner, q, [], snap))
        except Exception as e:
            return dict(entry=entry, cat=cat, q=q, error=type(e).__name__)
        ev = r.get('evaluation') or {}
        rt = r.get('routing') or {}
        return dict(entry=entry, cat=cat, q=q, route=rt.get('route') if isinstance(rt, dict) else None,
                    passed=ev.get('passed'), kind=r.get('kind'), intent=r.get('intent'),
                    nav=(r.get('route') or {}).get('navigation_target') if isinstance(r.get('route'), dict) else None,
                    failed=[k for k, v in (ev.get('checks') or {}).items() if not v],
                    msg=(r.get('message') or '').replace('\n', ' ')[:230])

async def main():
    s = Settings(mode='openai', model=os.environ['OPENAI_MODEL'], reasoning=os.getenv('OPENAI_REASONING', 'low'),
                 timeout=float(os.getenv('AGENT_TIMEOUT_SECONDS', '20')), router_model=os.getenv('OPENAI_ROUTER_MODEL', 'gpt-5.4-mini'),
                 router_reasoning=os.getenv('OPENAI_ROUTER_REASONING', 'low'), router_timeout=float(os.getenv('OPENAI_ROUTER_TIMEOUT_SECONDS', '5')))
    planner = Planner(s, AsyncOpenAI(timeout=s.timeout, max_retries=0))
    sem = asyncio.Semaphore(6)
    only = set(sys.argv[2:])
    jobs = [run_one(sem, planner, e, c, q) for c, qs in QUESTIONS.items() if not only or c in only for q in qs for e in ('drawer', 'page')]
    results = await asyncio.gather(*jobs)
    json.dump(results, open(sys.argv[1], 'w'), ensure_ascii=False, indent=1)
    for r in results:
        bad = r.get('error') or not r.get('passed') or 'could not check' in r.get('msg', '').lower() or 'outside invest iq' in r.get('msg', '').lower()
        print(('FAIL ' if bad else 'ok   ') + f"{r['entry']:6} {r['cat']:10} {r['q'][:48]:48} route={r.get('route')} nav={r.get('nav')} failed={r.get('failed')} :: {r.get('msg','')[:110]}{r.get('error','')}")

asyncio.run(main())
