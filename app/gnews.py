"""Bounded GNews import. Shared durable budget; key sent only in an HTTP header."""
import asyncio
from datetime import datetime,timedelta,timezone
import hashlib
import ipaddress
import logging
import os
import re
import secrets
import time
from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode
import httpx
from starlette.concurrency import run_in_threadpool
from . import db

QUERIES = [
 ('india_economy','India · economy','(India OR RBI) AND (inflation OR rates OR economy OR rupee)'),
 ('india_markets','India · markets','(Nifty OR Sensex OR FII OR DII) AND (market OR investors OR flows)'),
 ('mutual_funds','Mutual funds','"mutual fund" OR AMFI OR "mutual fund SIP"'),
 ('global_rates','World · rates','("Federal Reserve" OR inflation OR "interest rates") AND (economy OR markets)'),
 ('global_risks','World · trade & energy','(oil OR energy OR tariffs OR conflict) AND (economy OR inflation OR markets)'),
 ('technology','World · technology','("artificial intelligence" OR semiconductors) AND (markets OR economy OR stocks)'),
]
FREE_DELAY_HOURS = 12
log=logging.getLogger('mvp.gnews')


def configured():return bool(os.getenv('GNEWS_API_KEY') and os.getenv('GNEWS_ENABLED','true').lower()=='true')
def budget_limit():return max(1,min(90,int(os.getenv('GNEWS_DAILY_BUDGET','12'))))
def provider_key():return hashlib.sha256(os.getenv('GNEWS_API_KEY','').encode()).hexdigest()[:24]
def day_now():return datetime.now(timezone.utc).date().isoformat()


def state(path):
    with db.connect(path,read_only=True) as con:
        row=con.execute('SELECT requests,lease_until FROM news_provider_budget WHERE provider_key=? AND day=?',(provider_key(),day_now())).fetchone()
    return {'configured':configured(),'requests_today':row['requests'] if row else 0,'daily_budget':budget_limit(),'refresh_in_progress':bool(row and row['lease_until']>time.time()),'provider_daily_limit':100,'delay_hours':FREE_DELAY_HOURS,'note':'App requests only. Requests made outside this database are not counted.'}


def claim(path,owner,now):
    with db.connect(path) as con:
        db.lock_writes(con,'invest-iq-gnews-budget')
        key,day=provider_key(),day_now()
        con.execute('INSERT INTO news_provider_budget(provider_key,day) VALUES (?,?) ON CONFLICT DO NOTHING',(key,day))
        row=con.execute('SELECT * FROM news_provider_budget WHERE provider_key=? AND day=?',(key,day)).fetchone()
        if row['lease_until']>now:return 'busy'
        if row['requests']>=budget_limit():return 'budget_reached'
        con.execute('UPDATE news_provider_budget SET lease_until=?,lease_owner=? WHERE provider_key=? AND day=?',(now+150,owner,key,day))
    return 'claimed'


def reserve(path,owner,now):
    with db.connect(path) as con:
        db.lock_writes(con,'invest-iq-gnews-budget')
        row=con.execute('SELECT * FROM news_provider_budget WHERE provider_key=? AND day=?',(provider_key(),day_now())).fetchone()
        if not row or row['lease_owner']!=owner or row['lease_until']<now or row['requests']>=budget_limit():return None
        scheduled=max(now,row['next_at'])
        con.execute('UPDATE news_provider_budget SET requests=requests+1,next_at=? WHERE provider_key=? AND day=?',(scheduled+1.1,provider_key(),day_now()))
    return scheduled


def pace_after_response(path,owner,now):
    # Pace from response completion, not the reservation/start time. TLS/network
    # jitter can otherwise compress arrival times at the provider below one second.
    with db.connect(path) as con:
        db.lock_writes(con,'invest-iq-gnews-budget')
        con.execute('UPDATE news_provider_budget SET next_at=? WHERE provider_key=? AND day=? AND lease_owner=?',(now+1.6,provider_key(),day_now(),owner))


def release(path,owner):
    with db.connect(path) as con:
        con.execute('UPDATE news_provider_budget SET lease_until=0,lease_owner=? WHERE provider_key=? AND day=? AND lease_owner=?',('',provider_key(),day_now(),owner))


def public_url(value):
    if not isinstance(value,str) or len(value)>1800:return None
    try:
        p=urlsplit(value)
        if p.scheme not in {'http','https'} or not p.hostname or p.username or p.password:return None
        if p.hostname=='localhost' or p.hostname.endswith(('.local','.internal')):return None
        try:
            if not ipaddress.ip_address(p.hostname).is_global:return None
        except ValueError:pass
        query=urlencode([(k,v) for k,v in parse_qsl(p.query) if not k.lower().startswith('utm_') and k.lower() not in {'fbclid','gclid'}])
        return urlunsplit((p.scheme,p.netloc,p.path,query,''))
    except ValueError:return None


def normalise(raw,topic,label,now=None):
    now=now or datetime.now(timezone.utc)
    if not isinstance(raw,dict):return None
    link=public_url(raw.get('url'))
    title=' '.join(str(raw.get('title') or '').split())[:240]
    if not link or not title:return None
    if re.search(r'^(?:buy now|stocks? to buy|best (?:mutual funds?|stocks?)|top \d+ (?:stocks?|mutual funds?))\b|\b(?:multibagger|guaranteed returns?|must buy)\b',title,re.I) and not re.search(r'warn|fraud|scam|ban|mislead',title,re.I):return None
    try:
        published=datetime.fromisoformat(raw['publishedAt'].replace('Z','+00:00'))
        if published.tzinfo is None:return None
        if not now-timedelta(days=14)<=published<=now+timedelta(minutes=15):return None
    except (KeyError,ValueError,TypeError,AttributeError):return None
    source=raw.get('source') if isinstance(raw.get('source'),dict) else {}
    description=' '.join(str(raw.get('description') or '').split())[:400]
    return {'id':'gnews_'+hashlib.sha256(link.encode()).hexdigest()[:16],'title':title,'description':description,'url':link,'publisher':str(source.get('name') or 'Publisher not supplied')[:100],'published_at':published.astimezone(timezone.utc).isoformat(),'checked_on':now.date().isoformat(),'provider':'gnews','topic':topic,'topic_label':label,'topics':[topic],'region':'india' if topic.startswith('india') or topic=='mutual_funds' else 'world','language':str(raw.get('lang') or 'en')[:5],'evidence_scope':'Publisher headline and excerpt supplied by GNews. Full article and fund exposure not checked.','delay_hours':FREE_DELAY_HOURS}


def deduplicate(articles):
    result=[];urls={};titles={}
    for item in articles:
        key=re.sub(r'\W+',' ',item['title'].casefold()).strip()
        old=urls.get(item['url']) or titles.get(key)
        if old:
            old['topics']=sorted(set(old.get('topics',[old.get('topic','policy')])+item.get('topics',[item.get('topic','policy')])))
            continue
        urls[item['url']]=item;titles[key]=item;result.append(item)
    return sorted(result,key=lambda a:a['published_at'],reverse=True)


async def collect(path,client=None):
    if not configured():return {'articles':[],'feeds':[],'status':'disabled'}
    owner=secrets.token_hex(12)
    status=await run_in_threadpool(claim,path,owner,time.time())
    if status!='claimed':return {'articles':[],'feeds':[{'publisher':'GNews','available':False,'status':status}],'status':status}
    articles=[];feeds=[];owned=client is None
    client=client or httpx.AsyncClient(base_url='https://gnews.io/api/v4',timeout=8,follow_redirects=False,headers={'X-Api-Key':os.environ['GNEWS_API_KEY'],'User-Agent':'InvestIQ-StudentPrototype/1.0'})
    try:
        calls=max(1,min(6,int(os.getenv('GNEWS_REQUESTS_PER_REFRESH','6'))))
        for topic,label,query in QUERIES[:calls]:
            scheduled=await run_in_threadpool(reserve,path,owner,time.time())
            if scheduled is None:
                feeds.append({'publisher':'GNews','available':False,'status':'budget_reached'});break
            await asyncio.sleep(max(0,scheduled-time.time()))
            try:
                params={'q':query,'lang':'en','max':10,'sortby':'publishedAt','from':(datetime.now(timezone.utc)-timedelta(days=3)).isoformat(),'nullable':'description,content,image','truncate':'content'}
                response=await client.get('/search',params=params,headers={'X-Api-Key':os.environ['GNEWS_API_KEY']})
                if response.status_code in {401,403,429}:
                    feeds.append({'publisher':'GNews · '+label,'available':False,'status':'authentication_or_quota' if response.status_code!=429 else 'provider_rate_limit'});break
                response.raise_for_status()
                if len(response.content)>2000000:raise ValueError('Oversized news response')
                data=response.json()
                if not isinstance(data,dict) or not isinstance(data.get('articles'),list):raise ValueError('Invalid news response')
                selected=[a for raw in data['articles'][:10] if (a:=normalise(raw,topic,label))]
                articles.extend(selected)
                feeds.append({'publisher':'GNews · '+label,'available':True,'article_count':len(selected),'status':'fetched'})
            except Exception as exc:
                log.warning('gnews_fetch_failed category=%s',type(exc).__name__)
                feeds.append({'publisher':'GNews · '+label,'available':False,'status':'unavailable'})
                if sum(not f['available'] for f in feeds)>=2:break
            finally:
                await run_in_threadpool(pace_after_response,path,owner,time.time())
    finally:
        if owned:await client.aclose()
        await run_in_threadpool(release,path,owner)
    return {'articles':deduplicate(articles),'feeds':feeds,'status':'collected' if articles else 'unavailable','usage':await run_in_threadpool(state,path)}
