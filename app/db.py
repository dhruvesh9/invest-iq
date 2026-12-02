"""SQLite persistence. Investor data is deliberately synthetic and read-only."""
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import time
import uuid
from contextlib import nullcontext

ROOT = Path(__file__).resolve().parents[1]
AS_OF = '2026-10-31'
DISPLAY_NAMES=['Jayesh Patel','Abhinav Singh','Lovely Kaur','Pathika Rao','Sachin Yadav','Shrija Reddy','Aarav Joshi','Meera Nair','Rohan Kapoor','Ananya Bose']
SCENARIOS = [
    'Two SIPs in one fund; clarify amount and date',
    'Two midcap funds with similar descriptions',
    'Paused SIP; explain status without predicting restart',
    'Next debit near the snapshot date',
    'Missing last-payment status',
    'Cancelled SIP with an existing holding',
    'First SIP; one index-fund holding',
    'Multiple funds; smaller monthly amounts',
    'A debt fund; no loaded portfolio news',
    'No holdings or SIPs; do not invent account data',
]


# Public DB helpers keep existing callers and SQLite scripts compatible.
from .database import connect, is_postgres, target as database_target, columns, lock_writes, migrate_postgres, read_many


def init_db(path, migration_url=None):
    from urllib.parse import urlsplit
    if is_postgres(path):
        migration_host = urlsplit(migration_url or str(path)).hostname or ''
        if '-pooler' in migration_host:
            raise ValueError('Set DATABASE_URL_UNPOOLED to the direct connection for startup migrations')
    if not is_postgres(path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    with connect(migration_url or path, reuse=False) as con:
        if is_postgres(path):
            migrate_postgres(con)
        else:
            con.executescript('''
        CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, name TEXT NOT NULL, scenario TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS funds(code TEXT PRIMARY KEY, name TEXT NOT NULL, plan TEXT NOT NULL,
          option_name TEXT NOT NULL, nav TEXT NOT NULL, nav_date TEXT NOT NULL, source_url TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS holdings(user_id TEXT REFERENCES users(id), fund_code TEXT REFERENCES funds(code),
          units TEXT NOT NULL, invested_paise INTEGER NOT NULL, PRIMARY KEY(user_id, fund_code));
        CREATE TABLE IF NOT EXISTS sips(id TEXT PRIMARY KEY, user_id TEXT REFERENCES users(id),
          fund_code TEXT REFERENCES funds(code), amount_paise INTEGER NOT NULL, debit_day INTEGER NOT NULL,
          next_debit TEXT, status TEXT NOT NULL, last_payment_status TEXT);
        CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, user_id TEXT REFERENCES users(id),
          expires_at INTEGER NOT NULL, request_count INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, session_hash TEXT REFERENCES sessions(token_hash) ON DELETE CASCADE,
          user_text TEXT NOT NULL, response_json TEXT NOT NULL, created_at INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS daily_usage(day TEXT PRIMARY KEY, requests INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS conversations(id TEXT PRIMARY KEY, workspace_hash TEXT NOT NULL,
          user_id TEXT NOT NULL REFERENCES users(id), title TEXT NOT NULL, created_at INTEGER NOT NULL,
          updated_at INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS conversation_messages(id INTEGER PRIMARY KEY,
          conversation_id TEXT NOT NULL REFERENCES conversations(id), user_text TEXT NOT NULL,
          response_json TEXT NOT NULL, created_at INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS conversation_owner ON conversations(workspace_hash,user_id,updated_at);
        CREATE INDEX IF NOT EXISTS conversation_order ON conversation_messages(conversation_id,id);
        CREATE TABLE IF NOT EXISTS demo_investor_context(user_id TEXT PRIMARY KEY REFERENCES users(id), age INTEGER NOT NULL, first_sip_date TEXT NOT NULL, provenance TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sip_instalments(id TEXT PRIMARY KEY,sip_id TEXT NOT NULL REFERENCES sips(id),scheduled_date TEXT NOT NULL,status TEXT NOT NULL,amount_paise INTEGER NOT NULL,provenance TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS investor_personas(id TEXT PRIMARY KEY,payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS investor_backgrounds(user_id TEXT PRIMARY KEY REFERENCES users(id),payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS public_demo_workspaces(workspace_hash TEXT PRIMARY KEY,user_id TEXT NOT NULL UNIQUE REFERENCES users(id),created_at INTEGER NOT NULL,last_started_at INTEGER NOT NULL,last_seen_at INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS public_demo_created ON public_demo_workspaces(created_at);
        CREATE TABLE IF NOT EXISTS news_provider_budget(provider_key TEXT NOT NULL,day TEXT NOT NULL,requests INTEGER NOT NULL DEFAULT 0,next_at REAL NOT NULL DEFAULT 0,lease_until REAL NOT NULL DEFAULT 0,lease_owner TEXT NOT NULL DEFAULT '',PRIMARY KEY(provider_key,day));
        CREATE TABLE IF NOT EXISTS news_daily_snapshots(day TEXT PRIMARY KEY,payload TEXT NOT NULL,refreshed_at INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS news_articles(id TEXT NOT NULL,day TEXT NOT NULL,url TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(id,day));
        CREATE TABLE IF NOT EXISTS fund_news(fund_code TEXT NOT NULL REFERENCES funds(code),article_id TEXT NOT NULL,day TEXT NOT NULL,association TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(fund_code,article_id,day));
        CREATE TABLE IF NOT EXISTS user_ai_controls(user_id TEXT PRIMARY KEY REFERENCES users(id),daily_limit INTEGER NOT NULL DEFAULT 80,locked_until INTEGER NOT NULL DEFAULT 0,reason TEXT NOT NULL DEFAULT '',updated_at INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS user_ai_usage(user_id TEXT NOT NULL REFERENCES users(id),day TEXT NOT NULL,requests INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(user_id,day));
        CREATE TABLE IF NOT EXISTS conversation_reviews(conversation_id TEXT PRIMARY KEY REFERENCES conversations(id) ON DELETE CASCADE,flags TEXT NOT NULL DEFAULT '[]',review_status TEXT NOT NULL DEFAULT 'unreviewed',updated_at INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS user_preferences(user_id TEXT NOT NULL REFERENCES users(id),workspace_hash TEXT NOT NULL,display_name TEXT NOT NULL DEFAULT '',language TEXT NOT NULL DEFAULT 'en',theme TEXT NOT NULL DEFAULT 'light',text_size TEXT NOT NULL DEFAULT 'standard',PRIMARY KEY(user_id,workspace_hash));
        CREATE TABLE IF NOT EXISTS migrations(name TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS continuity_items(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,
          workspace_hash TEXT NOT NULL,kind TEXT NOT NULL,payload TEXT NOT NULL,created_at INTEGER NOT NULL);

        CREATE TABLE IF NOT EXISTS activity_events(id INTEGER PRIMARY KEY,user_id TEXT REFERENCES users(id),
          session_hash TEXT NOT NULL,event_type TEXT NOT NULL,page TEXT NOT NULL,
          target_sip_id TEXT,active_seconds INTEGER NOT NULL DEFAULT 0,created_at INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS activity_session ON activity_events(session_hash,created_at);
        CREATE TABLE IF NOT EXISTS admin_access_events(id INTEGER PRIMARY KEY,admin_id TEXT NOT NULL,
          target_user_id TEXT NOT NULL,action TEXT NOT NULL,created_at INTEGER NOT NULL);
        ''')
        if not is_postgres(path):
            if 'workspace_hash' not in columns(con, 'sessions'):
                con.execute('ALTER TABLE sessions ADD COLUMN workspace_hash TEXT')
            if 'analytics_enabled' not in columns(con, 'sessions'):
                con.execute('ALTER TABLE sessions ADD COLUMN analytics_enabled INTEGER NOT NULL DEFAULT 0')
            if 'browser_json' not in columns(con, 'activity_events'):
                con.execute('ALTER TABLE activity_events ADD COLUMN browser_json TEXT')
            user_columns=columns(con, 'users')
            for name in ['email','password_hash']:
                if name not in user_columns:con.execute(f'ALTER TABLE users ADD COLUMN {name} TEXT')
            if 'role' not in user_columns:
                con.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'investor' CHECK(role IN ('investor','admin'))")
            con.execute('UPDATE sessions SET workspace_hash=token_hash WHERE workspace_hash IS NULL')
            if not con.execute("SELECT 1 FROM migrations WHERE name='conversations-v2'").fetchone():
                # Copy legacy history without rewriting or deleting original messages.
                for old in con.execute('SELECT s.token_hash,s.workspace_hash,s.user_id FROM sessions s WHERE EXISTS(SELECT 1 FROM messages m WHERE m.session_hash=s.token_hash)').fetchall():
                    cid='legacy-'+old['token_hash'][:24]
                    con.execute('INSERT INTO conversations VALUES (?,?,?,?,?,?)',
                                (cid,old['workspace_hash'],old['user_id'],'Earlier conversation',int(time.time()),int(time.time())))
                    con.execute('INSERT INTO conversation_messages(conversation_id,user_text,response_json,created_at) SELECT ?,user_text,response_json,created_at FROM messages WHERE session_hash=? ORDER BY id', (cid,old['token_hash']))
                con.execute("INSERT INTO migrations VALUES ('conversations-v2')")
            con.execute('PRAGMA user_version=2')
        if not con.execute("SELECT 1 FROM migrations WHERE name='demo-investors-v1'").fetchone():
            fixture = json.loads((ROOT/'data/funds.json').read_text())
            refresh_credentials=not con.execute("SELECT 1 FROM migrations WHERE name='simple-demo-credentials-v2'").fetchone()
            for f in fixture['funds']:
                con.execute('INSERT INTO funds VALUES (?,?,?,?,?,?,?) ON CONFLICT DO NOTHING',
                            (f['scheme_code'], f['name'], f['plan'], f['option'], f['nav'], f['nav_date'], fixture['source_url']))
            for i, scenario in enumerate(SCENARIOS, 1):
                uid = f'demo-{i:02}'
                email=f'demo{i}@example.com'
                if con.execute('SELECT 1 FROM users WHERE id=?', (uid,)).fetchone():
                    con.execute('UPDATE users SET name=? WHERE id=?',(DISPLAY_NAMES[i-1],uid))
                    if refresh_credentials or con.execute('SELECT email FROM users WHERE id=?',(uid,)).fetchone()[0]!=email:
                        con.execute('UPDATE users SET email=?,password_hash=? WHERE id=?',(email,password_hash(uid,'demo@123'),uid))
                    continue
                con.execute('INSERT INTO users(id,name,scenario,email,password_hash) VALUES (?,?,?,?,?)',
                            (uid,DISPLAY_NAMES[i-1],scenario,email,password_hash(uid,'demo@123')))
                codes = ['120716', '118989', '147622'] if i not in (7, 9, 10) else {7:['120716'], 9:['118987'], 10:[]}[i]
                for j, code in enumerate(codes):
                    units = Decimal(40 + 13*i + j*7)
                    nav = Decimal(con.execute('SELECT nav FROM funds WHERE code=?', (code,)).fetchone()[0])
                    # Cost basis is fictional; not historical fund performance.
                    invested = int((units*nav*Decimal('100')*Decimal('1.03')).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
                    con.execute('INSERT INTO holdings VALUES (?,?,?,?)', (uid, code, str(units), invested))
                    status = 'paused' if i == 3 else 'cancelled' if i == 6 else 'active'
                    next_debit = '2026-11-02' if i == 4 else f'2026-11-{5+j*5:02}'
                    if status != 'active': next_debit = None
                    payment = None if i == 5 else 'successful'
                    con.execute('INSERT INTO sips VALUES (?,?,?,?,?,?,?,?)',
                                (f'{uid}-sip-{j+1}', uid, code, (500 if i == 8 else 1000+j*500)*100,
                                 2 if i == 4 else 5+j*5, next_debit, status, payment))
                if i == 1:
                    con.execute('INSERT INTO sips VALUES (?,?,?,?,?,?,?,?)',
                                (f'{uid}-sip-4', uid, '118989', 50000, 20, '2026-11-20', 'active', 'successful'))
            con.execute("INSERT INTO migrations VALUES ('simple-demo-credentials-v2') ON CONFLICT DO NOTHING")
            con.execute("INSERT INTO migrations VALUES ('demo-investors-v1') ON CONFLICT DO NOTHING")
        con.execute("INSERT INTO users(id,name,scenario,email,role) VALUES ('admin','Administrator','Operational dashboard','admin@example.com','admin') ON CONFLICT DO NOTHING")
        if os.getenv('ADMIN_DEMO_PASSWORD'):
            con.execute("UPDATE users SET password_hash=? WHERE id='admin'",(password_hash('admin',os.environ['ADMIN_DEMO_PASSWORD']),))

        from . import personas
        personas.seed(con)
        if not con.execute("SELECT 1 FROM migrations WHERE name='investor-identities-v1'").fetchone():
            for i,name in enumerate(DISPLAY_NAMES,1):
                con.execute('UPDATE users SET name=?,email=? WHERE id=? AND email=?',(name,name.lower().replace(' ','.')+'@example.com',f'demo-{i:02}',f'demo{i}@example.com'))
            con.execute("UPDATE users SET name='Administrator' WHERE id='admin' AND name='Demo administrator'")
            con.execute("UPDATE users SET name='Investor' WHERE scenario='public_demo' AND name='Demo investor'")
            con.execute("UPDATE user_preferences SET display_name='Investor' WHERE display_name='Demo investor' AND user_id IN (SELECT id FROM users WHERE scenario='public_demo')")
            con.execute("UPDATE user_preferences SET display_name='Administrator' WHERE display_name='Demo administrator' AND user_id='admin'")
            con.execute("INSERT INTO migrations VALUES ('investor-identities-v1')")
        seed_journeys(con)
        con.execute("INSERT INTO user_ai_controls(user_id) SELECT id FROM users WHERE role='investor' ON CONFLICT DO NOTHING")

def seed_journeys(con):
    """Illustrative fixtures only. Never derive personality or advice from age."""
    from datetime import date
    if con.execute("SELECT 1 FROM migrations WHERE name='demo-journeys-v1'").fetchone(): return
    ages=[24,27,26,23,22,29,21,25,30,28]
    months=[12,15,9,6,8,18,1,11,20,3]
    history_rows=[]
    for i,(age,duration) in enumerate(zip(ages,months),1):
        uid=f'demo-{i:02}';first_month=2026*12+9-(duration-1);year,month=divmod(first_month,12)
        first=date(year,month+1,5).isoformat()
        con.execute('INSERT INTO demo_investor_context VALUES (?,?,?,?) ON CONFLICT DO NOTHING',(uid,age,first,'fictional demo persona; not interview evidence'))
        for sip in con.execute('SELECT * FROM sips WHERE user_id=?',(uid,)).fetchall():
            if i==5:continue # Explicit missing transaction history scenario.
            for offset in range(duration):
                y,m=divmod(first_month+offset,12);day=min(sip['debit_day'],28);scheduled=date(y,m+1,day).isoformat()
                status='successful'
                if i in (3,6) and offset>=duration-2:status='not_scheduled'
                elif i==2 and offset==duration-1:status='failed'
                elif i==8 and offset==duration-3:status='missed'
                history_rows.append((sip['id']+'-'+scheduled,sip['id'],scheduled,status,sip['amount_paise'],'simulated history; not live transactions or reconciled holdings'))
    con.executemany('INSERT INTO sip_instalments VALUES (?,?,?,?,?,?) ON CONFLICT DO NOTHING', history_rows)
    con.execute("INSERT INTO migrations VALUES ('demo-journeys-v1')")

def users(path):
    with connect(path,read_only=True) as con:
        return [dict(x) for x in con.execute("SELECT id,name,scenario,email FROM users WHERE role='investor' ORDER BY id")]


def password_hash(uid,password):
    # Public fixture credentials, not a registration system for real investors.
    return hashlib.pbkdf2_hmac('sha256',password.encode(),uid.encode(),100000).hex()


def credential_email(email):
    # Keep prior credential aliases usable without exposing them in the interface.
    import re
    address=email.strip().lower();match=re.fullmatch(r'demo([1-9]|10)@example\.com',address)
    return DISPLAY_NAMES[int(match[1])-1].lower().replace(' ','.')+'@example.com' if match else address


def authenticate(path,email,password):
    with connect(path,read_only=True) as con:
        row=con.execute('SELECT id,password_hash FROM users WHERE email=?',(credential_email(email),)).fetchone()
    if row and row['password_hash'] and hmac.compare_digest(row['password_hash'],password_hash(row['id'],password)):
        return row['id']
    return None


def sign_in(path,email,password,workspace_hash,previous_token=None):
    """Release the read connection before CPU hashing; keep session writes short."""
    with connect(path,read_only=True) as con:
        row=con.execute('SELECT id,role,password_hash FROM users WHERE email=?',(credential_email(email),)).fetchone()
    if not row or not row['password_hash'] or not hmac.compare_digest(row['password_hash'],password_hash(row['id'],password)):
        return None
    with connect(path) as con:
        # A password changed while the hash was being checked must revoke login.
        if not is_postgres(path):lock_writes(con,'invest-iq-sign-in')
        current=con.execute('SELECT password_hash,role FROM users WHERE id=?'+(' FOR SHARE' if is_postgres(path) else ''),(row['id'],)).fetchone()
        if not current or current['password_hash']!=row['password_hash']:
            return None
        token=secrets.token_urlsafe(32)
        now=int(time.time())
        con.execute('DELETE FROM sessions WHERE expires_at<? OR token_hash=?',(now,digest(previous_token) if previous_token else ''))
        con.execute('INSERT INTO sessions(token_hash,user_id,expires_at,workspace_hash) VALUES (?,?,?,?)',
                    (digest(token),row['id'],now+86400,workspace_hash))
        return {'token':token,'role':current['role']}


def adopt_workspace(path,account,workspace):
    with connect(path) as con:
        con.execute('UPDATE conversations SET workspace_hash=? WHERE workspace_hash=? AND user_id=?',
                    (workspace,account['workspace_hash'],account['user_id']))
        con.execute('UPDATE sessions SET workspace_hash=? WHERE token_hash=?',(workspace,account['token_hash']))


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def new_session(path, uid, workspace_hash=None):
    token = secrets.token_urlsafe(32)
    with connect(path) as con:
        if not con.execute('SELECT 1 FROM users WHERE id=?', (uid,)).fetchone():
            raise ValueError('Unknown demo account')
        con.execute('DELETE FROM sessions WHERE expires_at<?', (int(time.time()),))
        con.execute('INSERT INTO sessions(token_hash,user_id,expires_at,workspace_hash) VALUES (?,?,?,?)',
                    (digest(token), uid, int(time.time())+86400,workspace_hash or digest(token)))
    return token


def session(path, token, *, with_preferences=False, touch=True):
    if not token: return None
    now=int(time.time())
    with connect(path,read_only=True) as con:
        fields = ',p.display_name AS pref_display_name,p.language AS pref_language,p.theme AS pref_theme,p.text_size AS pref_text_size' if with_preferences else ''
        join = ' LEFT JOIN user_preferences p ON p.user_id=s.user_id AND p.workspace_hash=s.workspace_hash' if with_preferences else ''
        row = con.execute("SELECT s.*,u.role,u.name,u.email,CASE WHEN u.scenario='public_demo' THEN 1 ELSE 0 END AS is_public_demo,d.last_seen_at AS demo_last_seen_at"+fields+" FROM sessions s JOIN users u ON s.user_id=u.id LEFT JOIN public_demo_workspaces d ON d.user_id=s.user_id AND d.workspace_hash=s.workspace_hash"+join+" WHERE token_hash=? AND expires_at>? AND (u.scenario!='public_demo' OR d.last_seen_at>?)",(digest(token),now,now-1800)).fetchone()
    if not row:return None
    result=dict(row)
    # One short write per active minute, never an idle-extending background heartbeat.
    if touch and result['is_public_demo'] and now-result['demo_last_seen_at']>=60:
        with connect(path) as con:
            con.execute('UPDATE public_demo_workspaces SET last_seen_at=? WHERE user_id=? AND workspace_hash=? AND last_seen_at>? AND last_seen_at<?',(now,result['user_id'],result['workspace_hash'],now-1800,now-59))
    return result


def portfolio(path, uid, *, connection=None):
    with nullcontext(connection) if connection is not None else connect(path,read_only=True) as con:
        owners,holding_rows,contexts,history_rows,sip_rows=read_many(con,[
            ('SELECT u.id,u.name,u.scenario,u.email,b.payload AS background_json FROM users u LEFT JOIN investor_backgrounds b ON b.user_id=u.id WHERE u.id=?',(uid,)),
            ('SELECT h.*, f.* FROM holdings h JOIN funds f ON h.fund_code=f.code WHERE user_id=?',(uid,)),
            ('SELECT * FROM demo_investor_context WHERE user_id=?',(uid,)),
            ('SELECT t.* FROM sip_instalments t JOIN sips s ON s.id=t.sip_id WHERE s.user_id=? ORDER BY t.scheduled_date DESC',(uid,)),
            ('SELECT s.*,f.name,f.plan,f.option_name FROM sips s JOIN funds f ON s.fund_code=f.code WHERE s.user_id=? ORDER BY s.id',(uid,)),
        ])
    if not owners:raise ValueError('Unknown demo account')
    owner=dict(owners[0]);background=json.loads(owner.pop('background_json') or '{}')
    if owner['scenario']=='public_demo':owner['scenario']=background.get('occupation','Investor account')
    holdings=[]
    for row in holding_rows:
        item=dict(row)
        item['value_paise']=int((Decimal(item['units'])*Decimal(item['nav'])*100).quantize(Decimal('1'),rounding=ROUND_HALF_UP))
        holdings.append(item)
    demo_context=contexts[0] if contexts else None
    instalments=[dict(row) for row in history_rows]
    sips=[dict(row,display_reference='IQ-'+hashlib.sha256(row['id'].encode()).hexdigest()[:10].upper()) for row in sip_rows]
    return {'user':dict(owner), 'as_of':AS_OF, 'synthetic_ownership':True,
            'holdings':holdings, 'sips':sips,'background':background,'demo_context':dict(demo_context) if demo_context else None,'instalments':instalments,
            'value_paise':sum(h['value_paise'] for h in holdings),
            'invested_paise':sum(h['invested_paise'] for h in holdings)}


def reserve_request(path, token_hash, limit=40, daily_limit=200):
    """Atomic session request allowance; a request limit, not a monetary budget."""
    with connect(path) as con:
        lock_writes(con, 'invest-iq-quotas')
        day = time.strftime('%Y-%m-%d', time.gmtime())
        con.execute('INSERT INTO daily_usage VALUES (?,0) ON CONFLICT DO NOTHING', (day,))
        used = con.execute('SELECT requests FROM daily_usage WHERE day=?', (day,)).fetchone()[0]
        if used >= daily_limit: return False
        owner=con.execute('SELECT user_id FROM sessions WHERE token_hash=?',(token_hash,)).fetchone()
        if not owner:return False
        uid=owner['user_id']
        policy=con.execute('SELECT * FROM user_ai_controls WHERE user_id=?',(uid,)).fetchone()
        if policy and (policy['locked_until']==-1 or policy['locked_until']>int(time.time())):return False
        con.execute('INSERT INTO user_ai_usage VALUES (?,?,0) ON CONFLICT DO NOTHING',(uid,day))
        user_used=con.execute('SELECT requests FROM user_ai_usage WHERE user_id=? AND day=?',(uid,day)).fetchone()[0]
        if policy and user_used>=policy['daily_limit']:return False
        result = con.execute('UPDATE sessions SET request_count=request_count+1 WHERE token_hash=? AND request_count<? AND expires_at>?',
                             (token_hash, limit, int(time.time())))
        if result.rowcount:
            con.execute('UPDATE daily_usage SET requests=requests+1 WHERE day=?',(day,))
            con.execute('UPDATE user_ai_usage SET requests=requests+1 WHERE user_id=? AND day=?',(uid,day))
        return result.rowcount == 1


def conversations(path, account, *, connection=None):
    with nullcontext(connection) if connection is not None else connect(path,read_only=True) as con:
        rows=con.execute('''SELECT c.id,c.title,c.created_at,c.updated_at,
          EXISTS(SELECT 1 FROM conversation_messages m WHERE m.conversation_id=c.id) has_messages
          FROM conversations c WHERE c.workspace_hash=? AND c.user_id=?
          ORDER BY c.updated_at DESC,c.id DESC''',(account['workspace_hash'],account['user_id'])).fetchall()
    # Hide older empty duplicates from previous app versions without deleting data.
    result=[];empty_seen=False
    for row in rows:
        if not row['has_messages']:
            if empty_seen:continue
            empty_seen=True
        result.append({key:row[key] for key in ['id','title','created_at','updated_at']})
    return result


def new_conversation(path, account):
    with connect(path) as con:
        # Serialize the check and insert so double clicks and separate tabs reuse
        # the same empty conversation for this account and browser workspace.
        lock_writes(con, 'invest-iq-conversations')
        empty=con.execute('''SELECT c.id FROM conversations c
          WHERE c.workspace_hash=? AND c.user_id=?
          AND NOT EXISTS(SELECT 1 FROM conversation_messages m WHERE m.conversation_id=c.id)
          ORDER BY c.updated_at DESC,c.id DESC LIMIT 1''',(account['workspace_hash'],account['user_id'])).fetchone()
        if empty:return empty['id']
        cid=uuid.uuid4().hex;now=int(time.time())
        con.execute('INSERT INTO conversations VALUES (?,?,?,?,?,?)',
                    (cid,account['workspace_hash'],account['user_id'],'New conversation',now,now))
    return cid


def conversation(path,account,cid):
    with connect(path,read_only=True) as con:
        owned=con.execute('SELECT * FROM conversations WHERE id=? AND workspace_hash=? AND user_id=?',
                          (cid,account['workspace_hash'],account['user_id'])).fetchone()
        if not owned: raise ValueError('Conversation not found')
        rows=con.execute('SELECT id,user_text,response_json,created_at FROM conversation_messages WHERE conversation_id=? ORDER BY id', (cid,)).fetchall()
    return {'id':cid,'title':owned['title'],
            'messages':[{'id':r['id'],'user_text':r['user_text'],'reply':json.loads(r['response_json']),'created_at':r['created_at']} for r in rows]}


def save_message(path, account, cid, text, reply):
    with connect(path) as con:
        owned=con.execute('SELECT 1 FROM conversations WHERE id=? AND workspace_hash=? AND user_id=?',
                          (cid,account['workspace_hash'],account['user_id'])).fetchone()
        if not owned: raise ValueError('Conversation not found')
        con.execute('INSERT INTO conversation_messages(conversation_id,user_text,response_json,created_at) VALUES (?,?,?,?)',
                    (cid,text,json.dumps(reply),int(time.time())))
        con.execute('UPDATE conversations SET title=CASE WHEN title=\'New conversation\' THEN ? ELSE title END, updated_at=? WHERE id=?',
                    (text[:65],int(time.time()),cid))


def history(path,account,cid):
    with connect(path,read_only=True) as con:
        if not con.execute('SELECT 1 FROM conversations WHERE id=? AND workspace_hash=? AND user_id=?',
                           (cid,account['workspace_hash'],account['user_id'])).fetchone():
            raise ValueError('Conversation not found')
        turns=con.execute('SELECT user_text,response_json FROM conversation_messages WHERE conversation_id=? ORDER BY id DESC LIMIT 4',(cid,)).fetchall()
    return [{'user':r['user_text'],'reply':json.loads(r['response_json'])['message']} for r in reversed(turns)]


def continuity_items(path,account,*,connection=None):
    """Bound rendered history while always retaining the saved profile."""
    with nullcontext(connection) if connection is not None else connect(path,read_only=True) as con:
        groups=read_many(con,[
            ('SELECT * FROM continuity_items WHERE user_id=? AND workspace_hash=? AND kind=? ORDER BY created_at DESC LIMIT ?',
             (account['user_id'],account['workspace_hash'],kind,limit))
            for kind,limit in [('profile',1),('response',100),('reminder',100)]
        ])
    return sorted([dict(row,payload=json.loads(row['payload'])) for group in groups for row in group],key=lambda row:row['created_at'],reverse=True)


def admin_summary(path,mode=None):
    """Return aggregate metadata only. No raw prompts, answers or session IDs."""
    from collections import Counter
    from statistics import median
    with connect(path,read_only=True) as con:
        fields=['quality','intent','mode','elapsed_ms','technical_failure']
        # Do not transfer full model responses simply to count metadata fields.
        extract=lambda field:(f"m.response_json::jsonb -> '{field}'" if is_postgres(path) else f"json_extract(m.response_json,'$.{field}')")
        metadata='SELECT c.user_id,'+','.join(extract(field)+' AS '+field for field in fields)+' FROM conversation_messages m JOIN conversations c ON c.id=m.conversation_id'
        records,accounts,activity,sessions,browser_rows=read_many(con,[
            (metadata,()),
            ("SELECT id,name,email FROM users WHERE role='investor' ORDER BY id",()),
            ('SELECT user_id,event_type,COUNT(*) count,SUM(active_seconds) active_seconds,MAX(created_at) last_seen FROM activity_events GROUP BY user_id,event_type',()),
            ('SELECT user_id,COUNT(DISTINCT session_hash) AS count FROM activity_events GROUP BY user_id',()),
            ('''SELECT user_id,browser_json FROM (SELECT user_id,browser_json,ROW_NUMBER() OVER(PARTITION BY user_id ORDER BY id DESC) AS position FROM activity_events WHERE browser_json IS NOT NULL) ranked WHERE position=1''',()),
        ])
        records=[dict(row) for row in records]
        accounts=[dict(row) for row in accounts]
        session_counts={r['user_id']:r['count'] for r in sessions}
        latest_browsers={r['user_id']:json.loads(r['browser_json']) for r in browser_rows}
    rows=[dict(r) for r in records if not mode or r.get('mode')==mode]
    outcomes=Counter(r.get('quality') or 'unknown' for r in rows)
    topics=Counter(r.get('intent') or 'unclassified' for r in rows)
    modes=Counter(r.get('mode') or 'unknown' for r in rows)
    latency=[r.get('elapsed_ms') for r in rows if isinstance(r.get('elapsed_ms'),(int,float))]
    for u in accounts:
        owned=[r for r in rows if r['user_id']==u['id']]
        u['completed_turns']=len(owned)
        u['outcomes']=dict(Counter(r.get('quality') or 'unknown' for r in owned))
        u['topics']=dict(Counter(r.get('intent') or 'unclassified' for r in owned))
        events=[dict(e) for e in activity if e['user_id']==u['id']]
        u['activity']={e['event_type']:e['count'] for e in events}
        u['active_seconds']=sum(e['active_seconds'] for e in events)
        u['last_seen']=max((e['last_seen'] for e in events),default=None)
        u['sessions']=session_counts.get(u['id'],0)
        u['browser_profile']=({'provenance':'reported_with_usage_sharing',**latest_browsers[u['id']]}
                              if u['id'] in latest_browsers else sample_browser_profile(u['id']))
    total=len(rows)
    return {'completed_turns':total,'outcomes':dict(outcomes),'topics':dict(topics),'modes':dict(modes),
            'checked_response_rate':(outcomes['checked_template']+outcomes['reviewed_ai'])/total if total else None,
            'fallback_rate':outcomes['fallback']/total if total else None,
            'technical_failures':sum(bool(r.get('technical_failure')) for r in rows),
            'median_elapsed_ms':median(latency) if latency else None,'users':accounts,
            'scope_review_flags':{k:topics[k] for k in ['advice','unsupported'] if topics[k]},
            'note':'Operational outcomes on completed turns, not correctness or investment success. Offline and live modes are separate. Missing older intent fields are unclassified.'}


def sample_browser_profile(uid):
    # Missing opt-in data must remain unknown, including for older fixture accounts.
    return dict(browser='Not shared',operating_system='Not shared',viewport_width=None,viewport_height=None,viewport_layout='Not shared',time_zone='Not shared',language='Not shared',provenance='not_shared')


def track_activity(path,account,event_type,page,target_sip_id=None,active_seconds=0,browser=None):
    """Allowlisted metadata only. Callers must authorize SIP targets first."""
    now=int(time.time())
    with connect(path) as con:
        recent=con.execute('SELECT COUNT(*) FROM activity_events WHERE session_hash=? AND created_at>?',
                           (account['token_hash'],now-60)).fetchone()[0]
        if recent>=120:return False
        if event_type=='heartbeat':
            previous=con.execute("SELECT MAX(created_at) FROM activity_events WHERE session_hash=? AND event_type='heartbeat'",(account['token_hash'],)).fetchone()[0]
            if previous is not None:
                active_seconds=min(active_seconds,max(0,now-previous),30)
        con.execute('INSERT INTO activity_events(user_id,session_hash,event_type,page,target_sip_id,active_seconds,created_at,browser_json) VALUES (?,?,?,?,?,?,?,?)',
                    (account['user_id'],account['token_hash'],event_type,page,target_sip_id,active_seconds,now,json.dumps(browser) if browser else None))
    return True


def audit_admin_read(path,actor,target):
    with connect(path) as con:
        con.execute('INSERT INTO admin_access_events(admin_id,target_user_id,action,created_at) VALUES (?,?,?,?)',
                    (actor,target,'read_sample_account',int(time.time())))


def delete_conversation(con,cid):
    """Delete a selected chat and its copied continuity responses, never a profile."""
    for row in con.execute("SELECT id,payload FROM continuity_items WHERE kind='response'").fetchall():
        if json.loads(row['payload']).get('conversation_id') == cid:
            con.execute('DELETE FROM continuity_items WHERE id=?', (row['id'],))
    con.execute('DELETE FROM conversation_reviews WHERE conversation_id=?',(cid,))
    con.execute('DELETE FROM conversation_messages WHERE conversation_id=?',(cid,))
    con.execute('DELETE FROM conversations WHERE id=?',(cid,))

def cleanup_empty_chats(path,actor='system_cleanup'):
    """Keep one empty chat per account/workspace and preserve all messages."""
    with connect(path) as con:
        lock_writes(con, 'invest-iq-conversations')
        rows=con.execute('''SELECT c.id,c.user_id,c.workspace_hash FROM conversations c
          WHERE NOT EXISTS(SELECT 1 FROM conversation_messages m WHERE m.conversation_id=c.id)
          ORDER BY c.updated_at DESC,c.id DESC''').fetchall()
        seen=set();removed=0
        for row in rows:
            group=(row['user_id'],row['workspace_hash'])
            if group not in seen:seen.add(group);continue
            delete_conversation(con,row['id']);removed+=1
        con.execute('INSERT INTO admin_access_events(admin_id,target_user_id,action,created_at) VALUES (?,?,?,?)',(actor,'shared_chat_storage',f'cleanup_empty_duplicates:{removed}',int(time.time())))
    return removed
