"""Provider budgeting, shared storage and grounded news analysis; no external calls."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock,patch
import httpx
from app import db,gnews,news
from app.agent import Planner,Settings
from app.news_insights import Assessment,Assessments,AssessmentReview,enrich,for_user


def article(title='India inflation report',description='Prices rose at a slower rate.'):
 return {'id':'a1','title':title,'description':description,'url':'https://example.org/news?utm_source=x','publishedAt':(datetime.now(timezone.utc)-timedelta(hours=14)).isoformat(),'source':{'name':'Fixture publisher'},'lang':'en'}

class NewsStorageTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/'news.sqlite3'
  self.env=patch.dict(os.environ,{'GNEWS_API_KEY':'test-news-key-not-a-secret','GNEWS_ENABLED':'true','GNEWS_DAILY_BUDGET':'3','GNEWS_REQUESTS_PER_REFRESH':'2'})
  self.env.start();db.init_db(self.path)
 def tearDown(self):self.env.stop();self.temp.cleanup()
 def test_shared_lease_and_atomic_budget(self):
  import time
  now=time.time();self.assertEqual(gnews.claim(self.path,'worker1',now),'claimed')
  self.assertEqual(gnews.claim(self.path,'worker2',now),'busy')
  with ThreadPoolExecutor(max_workers=5) as workers:
   slots=list(workers.map(lambda _:gnews.reserve(self.path,'worker1',now),range(8)))
  allowed=sorted(s for s in slots if s is not None);self.assertEqual(len(allowed),3)
  self.assertGreaterEqual(allowed[1]-allowed[0],1.09)
  gnews.release(self.path,'worker1');self.assertEqual(gnews.claim(self.path,'worker2',now),'budget_reached')
  self.assertEqual(gnews.state(self.path)['requests_today'],3)
 def test_pacing_starts_after_the_previous_response_finishes(self):
  import time
  now=time.time();gnews.claim(self.path,'worker',now);gnews.reserve(self.path,'worker',now)
  gnews.pace_after_response(self.path,'worker',now+5)
  next_slot=gnews.reserve(self.path,'worker',now+5.1)
  self.assertGreaterEqual(next_slot,now+6.59)
 def test_links_promotion_dates_and_duplicates(self):
  a=gnews.normalise(article(),'india_economy','India economy');self.assertNotIn('utm_',a['url'])
  self.assertIsNone(gnews.normalise(article('Best mutual funds to buy now'),'mutual_funds','Funds'))
  bad=article();bad['url']='http://127.0.0.1/private';self.assertIsNone(gnews.normalise(bad,'x','x'))
  bad=article();bad['publishedAt']='bad';self.assertIsNone(gnews.normalise(bad,'x','x'))
  duplicate={**a,'id':'different','url':'https://example.org/syndicated','topics':['global_rates']}
  merged=gnews.deduplicate([a,duplicate]);self.assertEqual(len(merged),1);self.assertIn('global_rates',merged[0]['topics'])
 def test_feed_preserves_world_reports_and_bounds_model_retrieval(self):
  template=gnews.normalise(article(),'india_economy','India')
  records=[{**template,'id':'india'+str(i),'region':'india'} for i in range(25)]+[{**template,'id':'world'+str(i),'region':'world'} for i in range(12)]
  visible=for_user({'articles':records});self.assertEqual(len(visible['articles']),37)
  context=for_user({'articles':records},limit=18);self.assertEqual(len(context['articles']),18)
  self.assertGreaterEqual(sum(a['region']=='world' for a in context['articles']),3)
 def test_snapshot_deletion_does_not_reset_provider_quota(self):
  import time
  gnews.claim(self.path,'worker',time.time());gnews.reserve(self.path,'worker',time.time())
  day=gnews.day_now();news.store_snapshot(self.path,day,time.time(),{'articles':[],'feeds':[]})
  with db.connect(self.path) as con:con.execute('DELETE FROM news_daily_snapshots WHERE day=?',(day,))
  self.assertEqual(gnews.state(self.path)['requests_today'],1)
 def test_out_of_order_refresh_cannot_erase_newer_snapshot(self):
  day=gnews.day_now();news.store_snapshot(self.path,day,200,{'articles':[],'feeds':[],'marker':'newer'})
  news.store_snapshot(self.path,day,100,{'articles':[],'feeds':[],'marker':'older'})
  self.assertEqual(news.read_saved(self.path)['marker'],'newer')
 def test_exact_scheme_mentions_do_not_match_asset_manager_alone(self):
  with db.connect(self.path,read_only=True) as con:fund=con.execute('SELECT code,name FROM funds LIMIT 1').fetchone()
  a=gnews.normalise(article(fund['name']+' update'),'mutual_funds','Funds')
  import time
  news.store_snapshot(self.path,gnews.day_now(),time.time(),{'articles':[a],'feeds':[]})
  with db.connect(self.path,read_only=True) as con:self.assertEqual(con.execute('SELECT count(*) FROM fund_news').fetchone()[0],1)
  a['title']='Asset manager corporate earnings update';news.store_snapshot(self.path,gnews.day_now(),time.time(),{'articles':[a],'feeds':[]})
  with db.connect(self.path,read_only=True) as con:self.assertEqual(con.execute('SELECT count(*) FROM fund_news').fetchone()[0],0)

class NewsAsyncTests(unittest.IsolatedAsyncioTestCase):
 async def asyncSetUp(self):
  loop=asyncio.get_running_loop()
  def heartbeat():self._heartbeat=loop.call_later(.01,heartbeat)
  self._heartbeat=loop.call_later(.01,heartbeat)
  self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/'news.sqlite3'
  self.env=patch.dict(os.environ,{'GNEWS_API_KEY':'test-news-key-not-a-secret','GNEWS_ENABLED':'true','GNEWS_DAILY_BUDGET':'3','GNEWS_REQUESTS_PER_REFRESH':'2'});self.env.start();db.init_db(self.path)
 async def asyncTearDown(self):self._heartbeat.cancel();self.env.stop();self.temp.cleanup()
 async def test_provider_header_deduplication_and_budget(self):
  calls=[]
  def handler(request):
   calls.append(request);self.assertEqual(request.headers['X-Api-Key'],'test-news-key-not-a-secret');self.assertNotIn('test-news-key',str(request.url))
   return httpx.Response(200,json={'articles':[article(),article()]})
  async with httpx.AsyncClient(base_url='https://gnews.io/api/v4',transport=httpx.MockTransport(handler)) as client:
   with patch('app.gnews.asyncio.sleep',new_callable=AsyncMock):bundle=await gnews.collect(self.path,client)
  self.assertEqual(len(calls),2);self.assertEqual(len(bundle['articles']),1);self.assertEqual(bundle['usage']['requests_today'],2)
 async def test_partial_collection_retains_prior_dated_topics(self):
  import time
  prior=gnews.normalise(article('Global rates report'),'global_rates','World')
  fresh=gnews.normalise({**article('India policy report'),'url':'https://example.org/india'},'india_economy','India')
  news.store_snapshot(self.path,gnews.day_now(),time.time()-5,{'articles':[prior],'feeds':[],'fetched_at':datetime.now(timezone.utc).isoformat()})
  with patch('app.news.fetch_latest',new_callable=AsyncMock,return_value={'articles':[],'feeds':[],'fetched_at':datetime.now(timezone.utc).isoformat()}),patch('app.gnews.collect',new_callable=AsyncMock,return_value={'articles':[fresh],'feeds':[{'publisher':'GNews','available':True}],'status':'collected'}):
   result=await news.persistent_latest(self.path,force=True)
  self.assertEqual({a['id'] for a in result['articles']},{prior['id'],fresh['id']})
 async def test_provider_quota_failure_stops_without_retries(self):
  calls=[]
  def handler(request):calls.append(request);return httpx.Response(403,json={'errors':['quota']})
  async with httpx.AsyncClient(base_url='https://gnews.io/api/v4',transport=httpx.MockTransport(handler)) as client:
   bundle=await gnews.collect(self.path,client)
  self.assertEqual(len(calls),1);self.assertFalse(bundle['feeds'][0]['available'])
 async def test_user_reads_never_fetch_provider_or_model(self):
  with patch('app.news.fetch_latest',new_callable=AsyncMock) as rss,patch('app.gnews.collect',new_callable=AsyncMock) as provider:
   first=await news.latest(self.path);self.assertEqual(first['articles'],[]);rss.assert_not_awaited();provider.assert_not_awaited()
 async def test_analysis_rejects_invented_quotes_and_unapproved_tone(self):
  a=gnews.normalise(article(),'india_economy','Economy')
  first=Assessments(assessments=[Assessment(article_id=a['id'],evidence_quote='An invented quotation',tone='positive')])
  parse=AsyncMock(return_value=SimpleNamespace(output_parsed=first));planner=Planner(Settings(mode='openai'),SimpleNamespace(responses=SimpleNamespace(parse=parse)))
  bundle=await enrich({'articles':[a]},planner);self.assertEqual(bundle['articles'][0]['analysis']['tone'],'not_assessed');self.assertEqual(parse.await_count,1)
  first=Assessments(assessments=[Assessment(article_id=a['id'],evidence_quote=a['title'],tone='positive')])
  parse.side_effect=[SimpleNamespace(output_parsed=first),SimpleNamespace(output_parsed=AssessmentReview(supported_article_ids=[]))]
  bundle=await enrich({'articles':[a]},planner);self.assertEqual(bundle['articles'][0]['analysis']['tone'],'not_assessed')
 async def test_checked_analysis_is_reused_when_source_is_unchanged(self):
  a=gnews.normalise(article(),'india_economy','Economy');assessment=Assessment(article_id=a['id'],evidence_quote=a['title'],tone='neutral')
  parse=AsyncMock(side_effect=[SimpleNamespace(output_parsed=Assessments(assessments=[assessment])),SimpleNamespace(output_parsed=AssessmentReview(supported_article_ids=[a['id']]))])
  planner=Planner(Settings(mode='openai'),SimpleNamespace(responses=SimpleNamespace(parse=parse)))
  bundle=await enrich({'articles':[dict(a)]},planner);self.assertEqual(bundle['articles'][0]['analysis']['tone'],'neutral')
  again=await enrich({'articles':[dict(a)]},planner,bundle);self.assertEqual(parse.await_count,2);self.assertEqual(again['articles'][0]['analysis']['tone'],'neutral')
 async def test_budget_context_and_fund_exposure_remain_separate(self):
  a=gnews.normalise(article(),'india_economy','Economy')
  result=for_user({'articles':[a]},[{'name':'Some Other Fund'}],{'answers':{'concern':'My budget changed'}})
  self.assertEqual(result['articles'][0]['relevance_label'],'Budget background');self.assertEqual(result['articles'][0]['mentioned_schemes'],[])
  self.assertIn('not overall market sentiment',result['tone_note'])


class NewsFastPathTests(unittest.IsolatedAsyncioTestCase):
 async def test_causality_and_daily_brief_use_no_additional_model_call(self):
  from app.continuity import respond
  from evaluation.routing_run import fixture
  a=gnews.normalise(article(),'india_economy','Economy')
  bundle={'articles':[a],'feeds':[],'snapshot_day':gnews.day_now(),'fetched_at':datetime.now(timezone.utc).isoformat()}
  parse=AsyncMock(side_effect=AssertionError('No per-user model call needed'))
  planner=Planner(Settings(mode='openai'),SimpleNamespace(responses=SimpleNamespace(parse=parse)))
  with patch('app.news.latest',new_callable=AsyncMock,return_value=bundle):
   for message in ['Did the latest market news cause the difference between my portfolio value and invested cost?','Explain the latest available market news in relation to my portfolio and saved context.']:
    r=await respond(planner,message,[],fixture())
    self.assertEqual(r['intent'],'news');self.assertTrue(r['evaluation']['passed']);self.assertFalse(r['technical_failure'])
   parse.assert_not_awaited()
 async def test_specific_events_and_advice_are_not_generic_briefs(self):
  from app.news_insights import asks_daily_brief,asks_news_causality
  for text in ['Explain the latest RBI decision of 6 November','Should I buy a fund after the latest news?','Explain this news report using my portfolio: rates fall']:
   self.assertFalse(asks_daily_brief(text))
  self.assertFalse(asks_news_causality('Explain this news report using my portfolio: inflation report'))
