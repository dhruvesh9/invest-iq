"""Run backend parity tests locally; opt into an isolated PostgreSQL test branch."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch
import uuid

from fastapi.testclient import TestClient

from app import db, news, preferences
from app.database import postgres_parameters
from app.main import create_app


class ConfigurationTests(unittest.TestCase):
    def test_explicit_sqlite_ignores_postgres_environment(self):
        with patch.dict(os.environ, {'DATABASE_BACKEND':'postgres', 'DATABASE_URL':'postgresql://unused/db'}):
            self.assertEqual(db.database_target(Path('/tmp/explicit.sqlite3')), Path('/tmp/explicit.sqlite3'))

    def test_backend_selection_and_fail_closed(self):
        with patch.dict(os.environ, {'DATABASE_BACKEND':'sqlite', 'DATABASE_PATH':'local.sqlite3', 'DATABASE_URL':'postgresql://unused/db'}):
            self.assertEqual(db.database_target(), Path('local.sqlite3'))
        with patch.dict(os.environ, {'DATABASE_BACKEND':'postgres', 'DATABASE_URL':'postgresql://unused/db'}):
            self.assertEqual(db.database_target(), 'postgresql://unused/db')
        for backend, url in [('other', ''), ('postgres', ''), ('postgres', 'sqlite:///file')]:
            with patch.dict(os.environ, {'DATABASE_BACKEND':backend, 'DATABASE_URL':url}):
                with self.assertRaises(ValueError): db.database_target()

    def test_placeholder_translation_preserves_literals_and_bound_values(self):
        self.assertEqual(postgres_parameters("SELECT '?' AS question, ? AS value, '50%' AS label -- ?\n"),
                         "SELECT '?' AS question, %s AS value, '50%%' AS label -- ?\n")

    def test_pooled_migrations_require_direct_url(self):
        with self.assertRaisesRegex(ValueError, 'DATABASE_URL_UNPOOLED'):
            db.init_db('postgresql://user:unused@ep-test-pooler.example/db')


class BackendChecks:
    @classmethod
    def setUpClass(cls):
        cls.admin_password = 'DatabaseTestAdminOnly'
        environment=patch.dict(os.environ, {'ADMIN_DEMO_PASSWORD':cls.admin_password})
        environment.start()
        cls.addClassCleanup(environment.stop)
        db.init_db(cls.target, cls.direct)

    def account(self):
        token = db.new_session(self.target, 'demo-01', uuid.uuid4().hex)
        return db.session(self.target, token)

    def test_seed_and_restart_preserve_data(self):
        with db.connect(self.target) as con:
            counts = {table:con.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
                      for table in ('users','holdings','sips','sip_instalments')}
        self.assertEqual(counts['users'],11)
        self.assertEqual(counts['sip_instalments'],246)
        self.assertGreater(counts['sips'],0)
        account = self.account()
        cid = db.new_conversation(self.target, account)
        db.save_message(self.target, account, cid, 'My budget changed', {'message':'Saved reply', 'quality':'checked_template'})
        preferences.save(self.target, account, {'theme':'dark'})
        with db.connect(self.target) as con:
            con.execute('UPDATE users SET password_hash=? WHERE id=?', (db.password_hash('demo-10','ChangedTestPassword'), 'demo-10'))
        db.init_db(self.target, self.direct)
        self.assertEqual(db.authenticate(self.target,'demo10@example.com','ChangedTestPassword'),'demo-10')
        with db.connect(self.target) as con:
            self.assertEqual(counts, {table:con.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0] for table in counts})
            if db.is_postgres(self.target):
                self.assertEqual(con.execute('SELECT COUNT(*) FROM schema_migrations').fetchone()[0],len(list((db.ROOT/'app/migrations/postgres').glob('*.sql'))))
            con.execute('UPDATE users SET password_hash=? WHERE id=?', (db.password_hash('demo-10','demo@123'), 'demo-10'))
        self.assertEqual(db.conversation(self.target, account, cid)['messages'][0]['reply']['message'], 'Saved reply')
        self.assertEqual(preferences.get(self.target, account)['theme'], 'dark')

    def test_atomic_empty_chat_and_quotas(self):
        account = self.account()
        with ThreadPoolExecutor(max_workers=4) as pool:
            ids = list(pool.map(lambda _: db.new_conversation(self.target, account), range(6)))
        self.assertEqual(len(set(ids)),1)
        with ThreadPoolExecutor(max_workers=4) as pool:
            allowed = list(pool.map(lambda _: db.reserve_request(self.target, account['token_hash'], limit=2, daily_limit=10000), range(6)))
        self.assertEqual(sum(allowed),2)

    def test_rollback_and_foreign_keys(self):
        token = uuid.uuid4().hex
        with self.assertRaises(RuntimeError):
            with db.connect(self.target) as con:
                con.execute('INSERT INTO migrations VALUES (?)', (token,))
                raise RuntimeError('Rollback requested')
        with db.connect(self.target) as con:
            self.assertIsNone(con.execute('SELECT 1 FROM migrations WHERE name=?',(token,)).fetchone())
        if db.is_postgres(self.target):
            from psycopg.errors import ForeignKeyViolation
            foreign_key_error=ForeignKeyViolation
        else:
            from sqlite3 import IntegrityError
            foreign_key_error=IntegrityError
        with self.assertRaises(foreign_key_error):
            with db.connect(self.target) as con:
                con.execute('INSERT INTO holdings VALUES (?,?,?,?)', ('no-such-user','120716','1',100))

    def test_news_upserts_and_reuse(self):
        import asyncio
        from datetime import datetime, timezone
        bundle = {'articles':[], 'feeds':[{'available':True}], 'fetched_at':datetime.now(timezone.utc).isoformat()}
        with patch('app.news.fetch_latest', new_callable=AsyncMock, return_value=bundle) as fetch:
            from test_mvp import test_loop
            with asyncio.Runner(loop_factory=test_loop) as runner:
                first = runner.run(news.persistent_latest(self.target, force=True))
                second = runner.run(news.persistent_latest(self.target))
            self.assertEqual(first,second)
            self.assertEqual(fetch.await_count,1)

    def test_http_workflows_and_role_guards(self):
        from test_mvp import test_loop
        env = {'AGENT_MODE':'offline','NEWS_ENABLED':'false','ADMIN_DEMO_PASSWORD':self.admin_password,'COOKIE_SECURE':'false'}
        with patch.dict(os.environ,env), TestClient(create_app(self.target, database_migration_url=self.direct), backend_options={'loop_factory':test_loop}) as client:
            self.assertEqual(client.post('/api/login',json={'email':'demo1@example.com','password':'demo@123'}).status_code,200)
            self.assertGreater(client.get('/api/portfolio').json()['value_paise'],0)
            self.assertEqual(client.get('/invest-iq').status_code,200)
            self.assertEqual(client.get('/api/admin/profiles').status_code,403)
            for message in ('My expenses increased','My portfolio has negative returns','My SIP payment failed','Are returns guaranteed?'):
                reply=client.post('/api/invest-iq/chat',json={'message':message})
                self.assertEqual(reply.status_code,200)
                self.assertTrue(reply.json()['evaluation']['passed'])
            saved=client.post('/api/invest-iq/items',json={'kind':'profile','answers':{'concern':'My budget has changed','format':'Step by step'}})
            self.assertEqual(saved.status_code,200)
            profiles=client.get('/api/invest-iq/items').json()
            profile=next(x for x in profiles if x['kind']=='profile')
            self.assertEqual(client.post('/api/login',json={'email':'admin@example.com','password':self.admin_password}).status_code,200)
            for page in ('/admin','/admin/profiles','/admin/chats','/admin/news','/admin/continuity-evaluation'):
                self.assertEqual(client.get(page).status_code,200)
            chats=client.get('/api/admin/chats').json()
            cid=chats['chats'][0]['id']
            for status in ('flagged','reviewed_ok'):
                self.assertEqual(client.post('/api/admin/chats/'+cid+'/review',json={'status':status,'flags':[]}).status_code,200)
            for seconds in (3600,0):
                self.assertEqual(client.post('/api/admin/users/demo-02/ai-controls',json={'daily_limit':80,'lock_seconds':seconds}).status_code,200)
            self.assertEqual(client.post('/api/admin/profiles/'+profile['id']+'/reset',json={'confirm':True}).status_code,200)
            self.assertEqual(client.post('/api/admin/chats/'+cid+'/delete',json={'confirm':True}).status_code,200)


class SQLiteChecks(BackendChecks, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.target=Path(cls.temp.name)/'backend.sqlite3'
        cls.direct=None
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()


@unittest.skipUnless(os.getenv('TEST_DATABASE_URL'), 'Set TEST_DATABASE_URL to an isolated PostgreSQL test branch')
class PostgreSQLChecks(BackendChecks, unittest.TestCase):
    target=os.getenv('TEST_DATABASE_URL')
    direct=os.getenv('TEST_DATABASE_URL_UNPOOLED')

    def test_migrations_fail_atomically_and_reject_changed_history(self):
        from app import database
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            migrations=root/'app/migrations/postgres'
            migrations.mkdir(parents=True)
            original=(database.ROOT/'app/migrations/postgres/001_initial.sql').read_text()
            first=migrations/'001_initial.sql'
            for migration in (database.ROOT/'app/migrations/postgres').glob('*.sql'):
                (migrations/migration.name).write_text(migration.read_text())
            first.write_text(original+'\n-- Changed after application\n')
            with patch.object(database,'ROOT',root):
                with self.assertRaisesRegex(RuntimeError,'migration was changed'):
                    db.init_db(self.target,self.direct)
            first.write_text(original)
            (migrations/'999_failure.sql').write_text('CREATE TABLE migration_rollback_probe(id BIGINT); SELECT missing_column FROM users;')
            from psycopg.errors import UndefinedColumn
            with patch.object(database,'ROOT',root):
                with self.assertRaises(UndefinedColumn):
                    db.init_db(self.target,self.direct)
            with db.connect(self.target) as con:
                self.assertIsNone(con.execute("SELECT to_regclass('migration_rollback_probe')").fetchone()[0])
                self.assertIsNone(con.execute("SELECT 1 FROM schema_migrations WHERE version='999_failure.sql'").fetchone())
