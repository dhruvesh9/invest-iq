"""Exercise the running app with synthetic context and real AI; no secrets printed."""
import json,httpx
from pathlib import Path
from dotenv import dotenv_values
settings=dotenv_values(Path(__file__).resolve().parents[1]/'.env')
with httpx.Client(base_url='http://127.0.0.1:8000',timeout=120) as client:
    client.post('/api/login',json={'email':'demo1@example.com','password':'demo@123'}).raise_for_status()
    status=client.get('/api/invest-iq/status').json();assert status['mode']=='openai' and status['configured']
    answers={'concern':'My budget has changed','details':'Temporary family expenses for three months.','goal':['Long-term savings'],'horizon':'Later than five years','experience':'I know the basics','format':'Step by step'}
    nextq=client.post('/api/invest-iq/interview',json={'answers':answers});nextq.raise_for_status()
    saved=client.post('/api/invest-iq/items',json={'kind':'profile','answers':answers});saved.raise_for_status()
    rows=client.get('/api/invest-iq/items').json();profile=next(r for r in rows if r['kind']=='profile')
    cases=[]
    for name,message in [('portfolio','Summarise my portfolio snapshot.'),('budget','My family expenses increased temporarily for three months. I cannot afford my SIP.'),('news','Explain the latest available official policy news as background, without claiming it caused changes in my dated sample portfolio.')]:
        cid=client.post('/api/conversations',json={}).json()['id']
        response=client.post('/api/invest-iq/chat',json={'message':message,'conversation_id':cid});response.raise_for_status();reply=response.json()
        cases.append({'name':name,'reply':reply})
    bundle=client.get('/api/invest-iq/news').json()
    summary={'status':status,'interview_mode':nextq.json()['mode'],'profile_status':saved.json()['profile']['generated_profile']['status'],'profile_persisted':bool(profile),'cases':cases,'news_count':len(bundle['articles'])}
    if settings.get('ADMIN_DEMO_PASSWORD'):
        admin=client.post('/api/login',json={'email':'admin@example.com','password':settings['ADMIN_DEMO_PASSWORD']});admin.raise_for_status()
        listed=client.get('/api/admin/profiles');listed.raise_for_status();assert any(p['id']==profile['id'] for p in listed.json())
        reset=client.post('/api/admin/profiles/'+profile['id']+'/reset',json={'confirm':True});reset.raise_for_status();summary['admin_reset_verified']=True
    Path('evaluation/live-http.json').write_text(json.dumps(summary,indent=2))
    print(json.dumps({k:v for k,v in summary.items() if k!='cases'}))
    print(json.dumps([{'name':c['name'],'gate_passed':c['reply']['evaluation']['passed'],'category':c['reply']['diagnosis']['category'],'quality':c['reply']['quality']} for c in cases]))
