"""Regression checks for request overhead and the serverless deployment path."""
from contextlib import contextmanager
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from app import db, news
from app.main import create_app
from test_mvp import test_loop


class PerformanceTests(unittest.TestCase):
    def test_bounded_items_keep_saved_profile_and_do_not_delete_history(self):
        with tempfile.TemporaryDirectory() as directory:
            target=Path(directory)/'history.sqlite3'
            db.init_db(target)
            account={'user_id':'demo-01','workspace_hash':'test-workspace'}
            with db.connect(target) as con:
                con.execute('INSERT INTO continuity_items VALUES (?,?,?,?,?,?)',('saved-profile','demo-01','test-workspace','profile','{}',0))
                con.executemany('INSERT INTO continuity_items VALUES (?,?,?,?,?,?)',[
                    (kind+str(i),'demo-01','test-workspace',kind,'{}',i+1)
                    for kind in ['response','reminder'] for i in range(120)])
            loaded=db.continuity_items(target,account)
            self.assertEqual(len(loaded),201)
            self.assertEqual(sum(item['kind']=='profile' for item in loaded),1)
            with db.connect(target) as con:
                self.assertEqual(con.execute('SELECT COUNT(*) FROM continuity_items').fetchone()[0],241)

    def test_preview_build_skips_migrations_and_requires_separate_opt_in_urls(self):
        from scripts import initialize_database
        with patch.dict(os.environ,{'VERCEL':'1','VERCEL_ENV':'preview','ALLOW_PREVIEW_MIGRATIONS':'false'}), patch.object(db,'init_db') as initialize:
            initialize_database.main()
            initialize.assert_not_called()
        with patch.dict(os.environ,{'VERCEL':'1','VERCEL_ENV':'preview','ALLOW_PREVIEW_MIGRATIONS':'true',
            'DATABASE_URL':'postgresql://user@main-pooler.example/db',
            'DATABASE_URL_UNPOOLED':'postgresql://user@main.example/db',
            'PREVIEW_DATABASE_URL':'postgresql://user@main.example/db',
            'PREVIEW_DATABASE_URL_UNPOOLED':'postgresql://user@main.example/db'}), patch.object(db,'init_db') as initialize:
            with self.assertRaises(ValueError):initialize_database.main()
            initialize.assert_not_called()

    def test_database_overload_returns_retryable_503_without_details(self):
        from psycopg_pool import PoolTimeout
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ,{
            'AGENT_MODE':'offline','NEWS_ENABLED':'false','COOKIE_SECURE':'false'}):
            with TestClient(create_app(Path(directory)/'overload.sqlite3'),backend_options={'loop_factory':test_loop}) as client:
                with patch.object(db,'session',side_effect=PoolTimeout('Private connection details')):
                    response=client.get('/api/activity-preference')
                self.assertEqual(response.status_code,503)
                self.assertEqual(response.headers['retry-after'],'3')
                self.assertNotIn('Private connection',response.text)

    def test_anonymous_diagnostic_headers_are_opt_in(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ,{
            'AGENT_MODE':'offline','NEWS_ENABLED':'false','COOKIE_SECURE':'false','PERFORMANCE_HEADERS':'false'}):
            with TestClient(create_app(Path(directory)/'headers.sqlite3'),backend_options={'loop_factory':test_loop}) as client:
                self.assertNotIn('server-timing',client.get('/health').headers)

    def test_serverless_startup_and_public_assets_do_no_database_work(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
            'VERCEL':'1','DATABASE_BACKEND':'sqlite','DATABASE_PATH':str(Path(directory)/'unused.sqlite3'),
            'AGENT_MODE':'offline','NEWS_ENABLED':'true','COOKIE_SECURE':'false',
        }), patch.object(db,'init_db') as initialize, patch.object(news,'background_refresh') as refresh:
            with TestClient(create_app(),backend_options={'loop_factory':test_loop}) as client:
                self.assertEqual(client.get('/health').status_code,200)
                self.assertEqual(client.get('/static/logo.svg').status_code,200)
            initialize.assert_not_called()
            refresh.assert_not_called()

    def test_session_lookup_is_once_per_request_and_logout_still_revokes(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
            'AGENT_MODE':'offline','NEWS_ENABLED':'false','COOKIE_SECURE':'false','PERFORMANCE_HEADERS':'true',
        }):
            with TestClient(create_app(Path(directory)/'request.sqlite3'),backend_options={'loop_factory':test_loop}) as client:
                client.post('/api/login',json={'email':'demo1@example.com','password':'demo@123'})
                with patch.object(db,'session',wraps=db.session) as session:
                    response=client.get('/dashboard')
                    self.assertEqual(response.status_code,200)
                    self.assertEqual(session.call_count,1)
                    self.assertIn('db;dur=',response.headers['server-timing'])
                client.post('/api/logout',json={})
                self.assertEqual(client.get('/api/portfolio').status_code,401)

    def test_admin_chat_queries_do_not_grow_per_chat(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
            'AGENT_MODE':'offline','NEWS_ENABLED':'false','COOKIE_SECURE':'false','PERFORMANCE_HEADERS':'true',
            'ADMIN_DEMO_PASSWORD':'PerformanceAdminOnly',
        }):
            target=Path(directory)/'admin.sqlite3'
            with TestClient(create_app(target),backend_options={'loop_factory':test_loop}) as client:
                with db.connect(target) as connection:
                    for i in range(20):
                        cid=f'performance-{i}'
                        connection.execute('INSERT INTO conversations VALUES (?,?,?,?,?,?)',(cid,'test-workspace','demo-01','Sample chat',1,i))
                        connection.execute('INSERT INTO conversation_messages(conversation_id,user_text,response_json,created_at) VALUES (?,?,?,?)',(cid,'Payment question','{"message":"Test"}',1))
                client.post('/api/login',json={'email':'admin@example.com','password':'PerformanceAdminOnly'})
                original=db.connect;queries=[]
                @contextmanager
                def traced(*args,**kwargs):
                    with original(*args,**kwargs) as connection:
                        connection.set_trace_callback(queries.append)
                        yield connection
                with patch.object(db,'connect',traced):
                    response=client.get('/api/admin/chats')
                self.assertEqual(response.status_code,200)
                self.assertEqual(len(response.json()['chats']),20)
                self.assertTrue(all(row['message_count']==1 for row in response.json()['chats']))
                self.assertEqual(len([q for q in queries if q.lstrip().upper().startswith('SELECT')]),4)

    def test_scheduled_news_requires_secret_and_does_not_fetch_on_public_requests(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
            'AGENT_MODE':'offline','NEWS_ENABLED':'false','COOKIE_SECURE':'false','PERFORMANCE_HEADERS':'true','CRON_SECRET':'TestScheduleSecret',
        }), patch.object(news,'persistent_latest',new_callable=AsyncMock,return_value={'articles':[],'snapshot_day':'2026-11-06'}) as fetch:
            with TestClient(create_app(Path(directory)/'cron.sqlite3'),backend_options={'loop_factory':test_loop}) as client:
                self.assertEqual(client.get('/api/internal/news-refresh').status_code,401)
                self.assertEqual(client.get('/health').status_code,200)
                fetch.assert_not_awaited()
                client.app.state.news_enabled=True
                self.assertEqual(client.get('/api/internal/news-refresh',headers={'Authorization':'Bearer TestScheduleSecret'}).status_code,200)
                fetch.assert_awaited_once()
