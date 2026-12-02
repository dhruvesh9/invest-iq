"""Shared dated news snapshots. Collection runs only through scheduled/admin refresh."""
import asyncio,hashlib,re,time
from starlette.concurrency import run_in_threadpool
from datetime import datetime,timedelta,timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse
import xml.etree.ElementTree as ET
import httpx
FEEDS=[('Reserve Bank of India','https://www.rbi.org.in/pressreleases_rss.xml',{'rbi.org.in','www.rbi.org.in'}),('US Federal Reserve','https://www.federalreserve.gov/feeds/press_monetary.xml',{'www.federalreserve.gov','federalreserve.gov'})]
_cache=None
_lock=None

def parse_feed(raw,publisher,allowed,now=None):
    now=now or datetime.now(timezone.utc)
    if len(raw)>1500000 or b'<!ENTITY' in raw.upper() or b'<!DOCTYPE' in raw.upper():raise ValueError('Unsupported XML')
    root=ET.fromstring(raw);items=[]
    for item in root.findall('.//item')[:60]:
        title=' '.join((item.findtext('title') or '').split())[:220]
        link=(item.findtext('link') or '').strip();parts=urlparse(link)
        if parts.scheme!='https' or parts.hostname not in allowed:continue
        try:
            published=parsedate_to_datetime(item.findtext('pubDate') or '')
            if published.tzinfo is None:published=published.replace(tzinfo=timezone.utc)
        except (ValueError,TypeError):continue
        if published<now-timedelta(days=7) or published>now+timedelta(minutes=15):continue
        if not re.search(r'policy|monetary|inflation|market|econom|interest|liquidity|growth|currency|exchange|federal|rate',title,re.I):continue
        items.append({'id':'news_'+hashlib.sha256(link.encode()).hexdigest()[:12],'title':title,'url':link,'publisher':publisher,'published_at':published.isoformat(),'checked_on':now.date().isoformat(),'evidence_scope':'Headline only. Read original release for details. No verified fund exposure or causal impact.'})
    return items[:4]

async def fetch_latest(force=False):
    global _cache,_lock
    if not force and _cache and time.monotonic()-_cache[0]<900:return _cache[1]
    if _lock is None:_lock=asyncio.Lock()
    async with _lock:
        if not force and _cache and time.monotonic()-_cache[0]<900:return _cache[1]
        async def fetch(publisher,url,allowed):
            try:
                async with httpx.AsyncClient(timeout=7,follow_redirects=False,headers={'User-Agent':'InvestIQ-EducationalPrototype/1.0'}) as client:
                    async with client.stream('GET',url) as response:
                        response.raise_for_status();data=b''
                        async for chunk in response.aiter_bytes():
                            data+=chunk
                            if len(data)>1500000:raise ValueError('Feed too large')
                return parse_feed(data,publisher,allowed),{'publisher':publisher,'available':True}
            except Exception:return [],{'publisher':publisher,'available':False}
        results=await asyncio.gather(*(fetch(*f) for f in FEEDS))
        articles=sorted([a for items,_ in results for a in items],key=lambda a:a['published_at'],reverse=True)[:6]
        payload={'articles':articles,'feeds':[s for _,s in results],'fetched_at':datetime.now(timezone.utc).isoformat(),'scope':'Official India and US monetary-policy headlines from the last seven days. Not a stock-price, fund-news or FII/DII feed. Headlines do not establish a cause for portfolio movements.'}
        _cache=(time.monotonic(),payload);return payload

def saved_snapshot(path,day,now,force):
    from . import db
    import json
    with db.connect(path,read_only=True) as con:
        run=con.execute('SELECT payload,refreshed_at FROM news_daily_snapshots WHERE day=?',(day,)).fetchone()
    if run and not force:
        saved=json.loads(run['payload'])
        if any(f['available'] for f in saved.get('feeds',[])) or now-run['refreshed_at']<3600:return saved
    return None


def store_snapshot(path,day,now,bundle):
    from . import db
    import json
    with db.connect(path) as con:
        # Serialize replace operations for this shared daily snapshot across
        # workers; the lock is held only while writing, never during RSS fetches.
        db.lock_writes(con,'invest-iq-news-snapshot')
        existing=con.execute('SELECT refreshed_at FROM news_daily_snapshots WHERE day=?',(day,)).fetchone()
        if existing and existing['refreshed_at']>int(now):return
        con.execute('INSERT INTO news_daily_snapshots VALUES (?,?,?) ON CONFLICT(day) DO UPDATE SET payload=excluded.payload,refreshed_at=excluded.refreshed_at',(day,json.dumps(bundle),int(now)))
        con.execute('DELETE FROM fund_news WHERE day=?',(day,))
        con.execute('DELETE FROM news_articles WHERE day=?',(day,))
        cutoff=(datetime.now(timezone.utc)-timedelta(days=max(1,min(30,int(__import__('os').getenv('NEWS_RETENTION_DAYS','14')))))).date().isoformat()
        con.execute('DELETE FROM fund_news WHERE day<?',(cutoff,))
        con.execute('DELETE FROM news_articles WHERE day<?',(cutoff,))
        con.execute('DELETE FROM news_daily_snapshots WHERE day<?',(cutoff,))
        funds=con.execute('SELECT code,name FROM funds').fetchall() if bundle['articles'] else []
        articles=[];links=[]
        for article in bundle['articles']:
            articles.append((article['id'],day,article['url'],json.dumps(article)))
            for fund in funds:
                if fund['name'].lower() in (article['title']+' '+article.get('description','')).lower():
                    links.append((fund['code'],article['id'],day,'Exact scheme name appears in the supplied headline or excerpt; no fund-impact inference',json.dumps(article)))
        if articles:con.executemany('INSERT INTO news_articles VALUES (?,?,?,?) ON CONFLICT(id,day) DO UPDATE SET url=excluded.url,payload=excluded.payload',articles)
        if links:con.executemany('INSERT INTO fund_news VALUES (?,?,?,?,?) ON CONFLICT(fund_code,article_id,day) DO UPDATE SET association=excluded.association,payload=excluded.payload',links)


def empty_snapshot():
    return {'articles':[],'feeds':[],'fetched_at':None,'snapshot_day':None,'status':'not_collected','scope':'No saved news is available. Scheduled or admin refresh collects a shared feed.'}


def read_saved(path):
    import json
    from . import db
    with db.connect(path,read_only=True) as con:
        row=con.execute('SELECT day,payload FROM news_daily_snapshots ORDER BY day DESC LIMIT 1').fetchone()
    if not row:return empty_snapshot()
    bundle=json.loads(row['payload']);bundle['snapshot_day']=row['day']
    bundle['stale']=row['day']!=datetime.now(timezone.utc).date().isoformat() or bundle.get('collection_status')=='previous_saved'
    return bundle


async def persistent_latest(path,force=False,planner=None):
    from . import gnews
    from .news_insights import enrich
    day=datetime.now(timezone.utc).date().isoformat();now=time.time()
    saved=await run_in_threadpool(saved_snapshot,path,day,now,force)
    if saved is not None:return saved
    previous=await run_in_threadpool(read_saved,path)
    bundle=dict(await fetch_latest(force=force))
    for article in bundle['articles']:
        article.update(provider='official_rss',topic='policy',topic_label='Official policy',topics=['policy'],region='india' if 'India' in article['publisher'] else 'world')
    if gnews.configured():
        imported=await gnews.collect(path)
        if imported['status']=='busy':return {**previous,'refresh_in_progress':True}
        # Keep the last good provider data when quota/network failures prevent a refresh.
        provider_articles=imported['articles']+[a for a in previous['articles'] if a.get('provider')=='gnews' and datetime.fromisoformat(a['published_at'])>=datetime.now(timezone.utc)-timedelta(days=3)]
        bundle['articles']=gnews.deduplicate(bundle['articles']+provider_articles)
        bundle['feeds']+=imported['feeds'];bundle['gnews_status']=imported['status']
        bundle['delay_hours']=gnews.FREE_DELAY_HOURS
    elif not bundle['articles']:
        bundle['articles']=previous['articles']
    bundle['articles']=[a for a in bundle['articles'] if datetime.fromisoformat(a['published_at'])>=datetime.now(timezone.utc)-timedelta(days=14)][:66]
    bundle['collection_status']='collected' if any(f.get('available') for f in bundle.get('feeds',[])) else 'previous_saved'
    if bundle['collection_status']=='previous_saved':bundle['fetched_at']=previous.get('fetched_at')
    bundle['snapshot_day']=day;bundle['storage']='Shared daily database snapshot; reused across users.'
    bundle['scope']='Publisher-linked market and economic reports plus official policy releases. GNews Free has a 12-hour delay; full articles and fund exposures are not verified. No return forecast or causal fund-impact claim.'
    bundle=await enrich(bundle,planner,previous)
    await run_in_threadpool(store_snapshot,path,day,now,bundle)
    return bundle


async def latest(path=None):
    # Never fetch providers or make model calls on a user page/chat request.
    return await run_in_threadpool(read_saved,path) if path else empty_snapshot()


async def background_refresh(path,planner=None):
    while True:
        try:await persistent_latest(path,planner=planner)
        except Exception:pass
        await asyncio.sleep(3600)


def clear_memory():
    global _cache
    _cache=None
