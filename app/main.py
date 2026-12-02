from starlette.concurrency import run_in_threadpool
from contextlib import asynccontextmanager, suppress
import asyncio
from functools import lru_cache
import hashlib
import json
import logging
import os
import secrets
import time
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.gzip import GZipMiddleware

from . import db, continuity, interview, news, moderation, preferences, i18n, gnews, demo_access
from . import database, contribution_chart, creator
from dotenv import load_dotenv

load_dotenv(db.ROOT / ".env", override=False)
from .agent import ACTIONS, Planner, Settings, answer

logger = logging.getLogger('mvp')


@lru_cache(maxsize=128)
def asset_digest(path, modified_ns, size):
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def asset_url(name):
    path=db.ROOT/'app/static'/name
    stat=path.stat()
    return f'/static/{name}?v={asset_digest(path,stat.st_mtime_ns,stat.st_size)}'


class Credentials(BaseModel):
    model_config=ConfigDict(extra='forbid')
    email:str=Field(min_length=1,max_length=150)
    password:str=Field(min_length=1,max_length=100)


class Chat(BaseModel):
    model_config = ConfigDict(extra='forbid')
    message: str = Field(min_length=1, max_length=1500)
    selected_sip: str | None = Field(default=None, max_length=50)
    conversation_id: str | None = Field(default=None,max_length=64)
    context_fund_code: str | None = Field(default=None,max_length=20)


class BrowserDetails(BaseModel):
    model_config=ConfigDict(extra='forbid')
    browser:Literal['Chrome','Edge','Firefox','Safari','Other']
    operating_system:Literal['Windows','macOS','Linux','Android','iOS','Other']
    viewport_width:int=Field(ge=100,le=20000)
    viewport_height:int=Field(ge=100,le=20000)
    viewport_layout:Literal['mobile','tablet','desktop']
    time_zone:str=Field(max_length=80,pattern=r'^[A-Za-z0-9_+./-]+$')
    language:str=Field(max_length=35,pattern=r'^[A-Za-z0-9-]+$')


class Activity(BaseModel):
    model_config=ConfigDict(extra='forbid')
    event_type:Literal['page_view','chat_open','chat_close','sip_control_open','ai_route_open','heartbeat']
    page:Literal['dashboard','sips','fund','sip']
    target_sip_id:str|None=Field(default=None,max_length=50)
    active_seconds:int=Field(default=0,ge=0,le=30)
    browser:BrowserDetails|None=None


class UsagePreference(BaseModel):
    model_config=ConfigDict(extra='forbid')
    enabled:bool


def create_app(database_path=None, planner=None, *, database_migration_url=None):
    path = db.database_target(database_path)
    migration_url = database_migration_url or (os.getenv('DATABASE_URL_UNPOOLED') if database_path is None and db.is_postgres(path) else None)
    secure = os.getenv('VERCEL')=='1' or os.getenv('COOKIE_SECURE', 'false').lower() == 'true'
    daily_limit = int(os.getenv('DAILY_REQUEST_LIMIT', '200'))
    settings = Settings(mode=os.getenv('AGENT_MODE','offline'), model=os.getenv('OPENAI_MODEL','gpt-5-mini'),
                        reasoning=os.getenv('OPENAI_REASONING','low'), timeout=float(os.getenv('AGENT_TIMEOUT_SECONDS','20')),
                        router_model=os.getenv('OPENAI_ROUTER_MODEL','gpt-5.4-mini'),router_reasoning=os.getenv('OPENAI_ROUTER_REASONING','low'),router_timeout=float(os.getenv('OPENAI_ROUTER_TIMEOUT_SECONDS','5')))
    if settings.mode not in {'offline','openai'}: raise ValueError('AGENT_MODE must be offline or openai')

    @asynccontextmanager
    async def lifespan(app):
        auto_init = os.getenv('DATABASE_AUTO_INIT', 'false' if os.getenv('VERCEL') and database_path is None else 'true').lower() == 'true'
        if auto_init:
            await run_in_threadpool(db.init_db, path, migration_url)
        client = None
        if planner is None and settings.mode=='openai' and os.getenv('OPENAI_API_KEY'):
            from openai import AsyncOpenAI
            client=AsyncOpenAI(timeout=settings.timeout, max_retries=0)
        app.state.planner = planner or Planner(settings, client)
        logger.info('mvp_start mode=%s database_backend=%s', app.state.planner.settings.mode, 'postgres' if db.is_postgres(path) else 'sqlite')
        app.state.planner.database_path=path
        app.state.news_enabled=os.getenv('NEWS_ENABLED','true' if settings.mode=='openai' else 'false').lower()=='true'
        background = os.getenv('NEWS_BACKGROUND_ENABLED', 'false' if os.getenv('VERCEL') else 'true').lower() == 'true'
        task=asyncio.create_task(news.background_refresh(path,app.state.planner)) if app.state.news_enabled and background else None
        try: yield
        finally:
            if task:
                task.cancel()
                with suppress(asyncio.CancelledError): await task
            if client: await client.close()

    app = FastAPI(title='Invest IQ — unofficial student prototype', lifespan=lifespan,
                  docs_url=None,redoc_url=None,openapi_url=None)
    # Starlette excludes text/event-stream so chat progress is not buffered by gzip.
    app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=6)
    templates = Jinja2Templates(directory=str(db.ROOT/'app/templates'))
    templates.env.template_class=i18n.LocalizedTemplate
    templates.env.globals['asset_url']=asset_url
    templates.env.filters['indate']=i18n.format_date
    templates.env.globals['creator_profile']=creator.PROFILE
    templates.env.globals['invest_iq_disclaimer']=continuity.DISCLAIMER
    app.mount('/static', StaticFiles(directory=str(db.ROOT/'app/static')), name='static')

    @app.middleware('http')
    async def headers_and_origin(request, call_next):
        public_asset=request.url.path.startswith('/static/') or request.url.path=='/favicon.ico'
        request.state.csp_nonce=secrets.token_urlsafe(24)
        request.state.viewer=None if public_asset or request.url.path=='/api/login' else await run_in_threadpool(db.session,path,request.cookies.get('demo_session'),with_preferences=True,touch=request.url.path not in {'/api/activity','/api/activity-preference','/health','/demo','/api/demo/start'})
        request.state.preferences=preferences.get(path,request.state.viewer,request.cookies) if not public_asset else dict(preferences.DEFAULTS)
        if request.state.viewer and request.state.preferences['display_name']:request.state.viewer['name']=request.state.preferences['display_name']
        private_page=request.url.path in {'/dashboard','/sips','/admin','/invest-iq'} or request.url.path.startswith(('/sips/','/funds/','/admin/'))
        if request.method=='GET' and private_page and not request.state.viewer:
            return RedirectResponse('/login' if request.url.path.startswith('/admin') else '/demo',status_code=303,headers={'Cache-Control':'no-store'})
        if request.method in {'POST','PUT','PATCH','DELETE'}:
            origin = request.headers.get('origin')
            expected = f'{request.url.scheme}://{request.url.netloc}'
            if origin and origin != expected:
                return JSONResponse({'detail':'Cross-origin request rejected'}, status_code=403)
            if not request.headers.get('content-type','').startswith('application/json'):
                return JSONResponse({'detail':'JSON request required'}, status_code=415)
        response = await call_next(request)
        # Adopt pre-conversation sessions without losing their migrated history
        # when the same browser later signs out or changes demo accounts.
        if not public_asset and not request.cookies.get('demo_workspace') and request.url.path not in {'/api/login','/api/logout','/api/demo/start'}:
            previous=request.state.viewer
            if previous:
                visitor=secrets.token_urlsafe(32)
                workspace=db.digest(visitor)
                await run_in_threadpool(db.adopt_workspace,path,previous,workspace)
                response.set_cookie('demo_workspace',visitor,httponly=True,secure=secure,samesite='lax',max_age=2592000)
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['Referrer-Policy']='same-origin'
        response.headers['Cache-Control']=(
            'public, max-age=31536000, immutable' if public_asset and request.query_params.get('v')
            else 'public, max-age=0, must-revalidate' if public_asset else 'no-store'
        ) if response.status_code in {200,304} else 'no-store'
        response.headers['Content-Security-Policy']=(
            "default-src 'self'; style-src 'self' 'nonce-"+request.state.csp_nonce+
            "'; script-src 'self'; frame-ancestors 'none'; base-uri 'self'"
        )
        return response

    @app.middleware('http')
    async def request_timings(request, call_next):
        metrics,token=database.start_metrics()
        started=time.perf_counter()
        try:
            response=await call_next(request)
            elapsed=(time.perf_counter()-started)*1000
            if os.getenv('PERFORMANCE_HEADERS','false').lower()=='true' or (getattr(request.state,'viewer',None) or {}).get('role')=='admin':
                response.headers['Server-Timing']=f'app;dur={elapsed:.1f}, db;dur={metrics.milliseconds:.1f}, queries;desc="{metrics.queries}", checkouts;desc="{metrics.connections}"'
            if not request.url.path.startswith('/static/'):
                logger.info('request_timing path=%s status=%s app_ms=%.1f db_ms=%.1f queries=%s checkouts=%s',request.url.path,response.status_code,elapsed,metrics.milliseconds,metrics.queries,metrics.connections)
            return response
        except database.transient_errors():
            logger.warning('database_unavailable path=%s',request.url.path)
            return JSONResponse({'detail':'Database is busy or temporarily unavailable. Please retry.'},status_code=503,headers={'Retry-After':'3','Cache-Control':'no-store'})
        finally:
            database.stop_metrics(token)

    def current(request):
        found = request.state.viewer
        if not found: raise HTTPException(401, 'Log in to continue')
        return found

    def investor(request):
        account=current(request)
        if account['role']!='investor':raise HTTPException(403,'Use the admin dashboard for administrative access')
        return account

    def admin(request):
        account=current(request)
        if account['role']!='admin':raise HTTPException(403,'Admin access required')
        return account

    @app.post('/api/preferences')
    def save_preferences(body:dict,request:Request):
        account=request.state.viewer
        try:
            if account:saved=preferences.save(path,account,body)
            else:
                if set(body)-{'language','theme','text_size'}:raise ValueError('Log in to edit account details')
                saved=preferences.get(path,cookies=request.cookies)
                for key,allowed in {'language':['en','hi'],'theme':['light','dark'],'text_size':['standard','large','larger']}.items():
                    if key in body:
                        if body[key] not in allowed:raise ValueError('Unsupported display preference')
                        saved[key]=body[key]
        except ValueError as exc:raise HTTPException(422,str(exc)) from None
        response=JSONResponse(saved)
        for key in ['language','theme','text_size']:response.set_cookie('ui_'+key,saved[key],secure=secure,samesite='lax',max_age=31536000)
        return response

    @app.post('/api/account/password')
    def change_password(body:dict,request:Request):
        account=current(request)
        if account['role']=='admin':raise HTTPException(422,'The administrator password is managed through the server environment')
        if account.get('is_public_demo'):raise HTTPException(422,'Guest access does not use a password.')
        old=body.get('current_password');new=body.get('new_password');confirmation=body.get('confirm_password')
        if not isinstance(old,str) or not isinstance(new,str) or len(old)>100 or not 10<=len(new)<=100 or new!=confirmation or new==old:raise HTTPException(422,'Use a different password of 10 to 100 characters and confirm it')
        if not db.authenticate(path,account['email'],old):raise HTTPException(403,'Current password is incorrect')
        with db.connect(path) as con:
            con.execute('UPDATE users SET password_hash=? WHERE id=?',(db.password_hash(account['user_id'],new),account['user_id']))
            con.execute('DELETE FROM sessions WHERE user_id=? AND token_hash!=?',(account['user_id'],account['token_hash']))
        return {'changed':True,'message':'Password changed. Other sessions for this shared login were signed out.'}

    @app.get('/health')
    def health(): return {'status':'ok', 'demo':True}

    @app.get('/api/internal/news-refresh')
    async def scheduled_news_refresh(request:Request):
        secret=os.getenv('CRON_SECRET','')
        if not secret or not secrets.compare_digest(request.headers.get('authorization',''),'Bearer '+secret):
            raise HTTPException(401,'Scheduled refresh authorization required')
        if not request.app.state.news_enabled:
            raise HTTPException(503,'News refresh is disabled')
        bundle=await news.persistent_latest(path,planner=request.app.state.planner)
        return {'snapshot_day':bundle.get('snapshot_day'),'article_count':len(bundle['articles'])}

    @app.get('/favicon.ico', include_in_schema=False)
    async def favicon():
        return FileResponse(db.ROOT/'app/static/favicon.svg', media_type='image/svg+xml')

    @app.post('/api/logout')
    def logout(request:Request):
        token=request.cookies.get('demo_session')
        if token:
            with db.connect(path) as con: con.execute('DELETE FROM sessions WHERE token_hash=?', (db.digest(token),))
        response=JSONResponse({'next':'/'})
        response.delete_cookie('demo_session', secure=secure, httponly=True, samesite='lax')
        if request.cookies.get('public_demo_workspace'):
            for name in ['demo_workspace','public_demo_workspace']:response.delete_cookie(name,secure=secure,httponly=True,samesite='lax')
        return response

    @app.post('/api/login')
    def credential_login(body:Credentials,request:Request):
        visitor=request.cookies.get('demo_workspace') or secrets.token_urlsafe(32)
        signed_in=db.sign_in(path,body.email,body.password,db.digest(visitor),request.cookies.get('demo_session'))
        if signed_in is None:raise HTTPException(401,'Check your email and password.')
        response=JSONResponse({'next':'/admin' if signed_in['role']=='admin' else '/dashboard'})
        response.set_cookie('demo_session',signed_in['token'],httponly=True,secure=secure,samesite='lax',max_age=86400)
        response.set_cookie('demo_workspace',visitor,httponly=True,secure=secure,samesite='lax',max_age=2592000)
        return response

    @app.get('/')
    def public_home(request:Request):
        account=request.state.viewer
        return RedirectResponse('/admin' if account and account['role']=='admin' else '/dashboard' if account else '/demo',status_code=303)

    @app.get('/demo')
    def public_demo_page(request:Request):
        return templates.TemplateResponse(request=request,name='demo.html',context={'public_intro':True})

    @app.post('/api/demo/start')
    def public_demo_start(body:dict,request:Request):
        account=request.state.viewer
        # A saved workspace token alone must never restore an expired or logged-out session.
        visitor=(request.cookies.get('public_demo_workspace') if account and account.get('is_public_demo') else None) or secrets.token_urlsafe(32)
        try:created=demo_access.start(path,db.digest(visitor),request.cookies.get('demo_session'))
        except demo_access.DemoError as exc:raise HTTPException(exc.status,str(exc)) from None
        guided=body.get('guided') is True
        response=JSONResponse({'next':'/dashboard'+('?tour=1' if guided else ''),'user_id':created['user_id'],'resumed':created['resumed'],'guided':guided})
        response.set_cookie('demo_session',created['token'],httponly=True,secure=secure,samesite='lax',max_age=86400)
        for name in ['demo_workspace','public_demo_workspace']:response.set_cookie(name,visitor,httponly=True,secure=secure,samesite='lax',max_age=86400)
        return response

    @app.get('/login')
    def landing(request:Request):
        account=request.state.viewer
        if account:return RedirectResponse('/admin' if account['role']=='admin' else '/dashboard',status_code=303)
        return templates.TemplateResponse(request=request,name='auth.html',context={'register':False})

    @app.get('/register')
    def register(request:Request):
        return templates.TemplateResponse(request=request,name='auth.html',context={'register':True,'users':[]})

    @app.get('/api/portfolio')
    def portfolio(request:Request): return db.portfolio(path, investor(request)['user_id'])

    @app.get('/admin')
    def admin_page(request:Request):
        admin(request)
        return templates.TemplateResponse(request=request,name='admin.html',context={'summary':db.admin_summary(path),'admin_view':True})

    @app.get('/api/admin/summary')
    def admin_data(request:Request,mode:str|None=None):
        admin(request)
        if mode not in {None,'offline','openai'}:raise HTTPException(422,'Unknown mode')
        return db.admin_summary(path,mode)

    @app.get('/api/admin/users/{user_id}')
    def admin_user(user_id:str,request:Request):
        actor=admin(request)
        if user_id not in {u['id'] for u in db.users(path)}:raise HTTPException(404,'Investor not found')
        db.audit_admin_read(path,actor['user_id'],user_id)
        result=db.portfolio(path,user_id)
        result['browser_profile']=next(u['browser_profile'] for u in db.admin_summary(path)['users'] if u['id']==user_id)
        return result

    @app.post('/api/activity')
    def activity(body:Activity,request:Request):
        account=investor(request)
        if not account['analytics_enabled']:raise HTTPException(403,'Optional activity sharing is disabled')
        if body.target_sip_id and body.target_sip_id not in {s['id'] for s in db.portfolio(path,account['user_id'])['sips']}:
            raise HTTPException(404,'SIP not found')
        seconds=body.active_seconds if body.event_type=='heartbeat' else 0
        if not db.track_activity(path,account,body.event_type,body.page,body.target_sip_id,seconds,
                                 body.browser.model_dump() if body.browser else None):
            raise HTTPException(429,'Activity event limit reached')
        return {'recorded':True}

    @app.get('/api/activity-preference')
    def activity_preference(request:Request):
        return {'enabled':bool(investor(request)['analytics_enabled'])}

    @app.post('/api/activity-preference')
    def set_activity_preference(body:UsagePreference,request:Request):
        account=investor(request)
        with db.connect(path) as con:
            con.execute('UPDATE sessions SET analytics_enabled=? WHERE token_hash=?',(int(body.enabled),account['token_hash']))
        return {'enabled':body.enabled}

    @app.get('/api/conversations')
    def list_conversations(request:Request):
        return {'conversations':db.conversations(path,investor(request))}

    @app.post('/api/conversations')
    def create_conversation(request:Request):
        return {'id':db.new_conversation(path,investor(request))}

    @app.get('/api/conversations/{conversation_id}')
    def get_conversation(conversation_id:str,request:Request):
        try:return db.conversation(path,investor(request),conversation_id)
        except ValueError:raise HTTPException(404,'Conversation not found') from None

    @app.get('/dashboard')
    def dashboard(request:Request):
        snapshot=db.portfolio(path,investor(request)['user_id'])
        return templates.TemplateResponse(request=request, name='dashboard.html',
                                         context={'portfolio':snapshot,'mode':request.app.state.planner.settings.mode,'tab':'dashboard',
                                                  'chat_user_id':snapshot['user']['id'],'chat_context_label':''})

    @app.get('/sips')
    def sip_list(request:Request,status:str='active'):
        if status not in {'active','cancelled'}:raise HTTPException(404,'Unknown SIP list')
        snapshot=db.portfolio(path,investor(request)['user_id'])
        return templates.TemplateResponse(request=request,name='sips.html',context={'portfolio':snapshot,'status':status,'tab':'sips',
             'chat_user_id':snapshot['user']['id'],'chat_context_label':'Your SIPs','mode':request.app.state.planner.settings.mode})

    @app.get('/funds/{fund_code}')
    def fund_detail(fund_code:str,request:Request):
        snapshot=db.portfolio(path,investor(request)['user_id'])
        holding=next((h for h in snapshot['holdings'] if h['fund_code']==fund_code),None)
        if holding is None:raise HTTPException(404,'Fund not held in this account')
        return templates.TemplateResponse(request=request,name='fund.html',context={'holding':holding,'contribution_points':contribution_chart.series(snapshot,fund_code),'sips':[s for s in snapshot['sips'] if s['fund_code']==fund_code],'tab':'dashboard',
             'chat_user_id':snapshot['user']['id'],'chat_fund_code':fund_code,'chat_context_label':holding['name'],'mode':request.app.state.planner.settings.mode})

    @app.get('/sips/{sip_id}')
    def sip_detail(sip_id:str, request:Request, action:str='detail'):
        snapshot=db.portfolio(path,investor(request)['user_id'])
        sip=next((s for s in snapshot['sips'] if s['id']==sip_id),None)
        if sip is None: raise HTTPException(404,'SIP not found in this account')
        if action not in ACTIONS: raise HTTPException(404,'Control unavailable')
        return templates.TemplateResponse(request=request,name='sip.html',context={'sip':sip,'instalments':[t for t in snapshot['instalments'] if t['sip_id']==sip['id']],'action':action,'as_of':snapshot['as_of'],'tab':'sips',
             'chat_user_id':snapshot['user']['id'],'chat_sip_id':sip['id'],'chat_context_label':f"{sip['name']} · day {sip['debit_day']}",
             'mode':request.app.state.planner.settings.mode})

    def check_ai_access(account):
        with db.connect(path) as con:
            policy=con.execute('SELECT * FROM user_ai_controls WHERE user_id=?',(account['user_id'],)).fetchone()
        if policy and (policy['locked_until']==-1 or policy['locked_until']>int(__import__('time').time())):
            raise HTTPException(423,'AI access is locked for this account. Contact the administrator. You can still view your portfolio.')

    def prepare_chat(body, request):
        account=investor(request)
        check_ai_access(account)
        snapshot=db.portfolio(path,account['user_id'])
        with db.connect(path,read_only=True) as con:
            profiles,reminders=db.read_many(con,[
                ("SELECT payload FROM continuity_items WHERE user_id=? AND workspace_hash=? AND kind='profile' ORDER BY created_at DESC LIMIT 1",(account['user_id'],account['workspace_hash'])),
                ("SELECT payload FROM continuity_items WHERE user_id=? AND workspace_hash=? AND kind='reminder' ORDER BY created_at DESC LIMIT 101",(account['user_id'],account['workspace_hash'])),
            ])
        snapshot['navigation_permissions']={'can_change_password':account['role']=='investor' and not account.get('is_public_demo')}
        snapshot['selected_sip']=body.selected_sip
        snapshot['saved_context']=json.loads(profiles[0]['payload']) if profiles else {}
        snapshot['saved_reminders']=[{k:v for k,v in json.loads(r['payload']).items() if k in {'date','status','consent'}} for r in reminders[:100]]
        snapshot['reminders_truncated']=len(reminders)>100
        snapshot['account_details']={k:account[k] for k in ['name','email'] if k in account}
        snapshot['account_details'].update({k:request.state.preferences[k] for k in ['language','theme','text_size']})
        snapshot['account_details']['usage_sharing']=bool(account.get('analytics_enabled',False))
        if not body.message.strip(): raise HTTPException(422,'Message cannot be blank')
        snapshot['language']=request.state.preferences['language']
        snapshot['input_flags']=moderation.signals(body.message)
        body.message=moderation.redact(body.message)
        if body.selected_sip and body.selected_sip not in {s['id'] for s in snapshot['sips']}:
            raise HTTPException(404,'SIP not found in this account')
        if body.context_fund_code:
            fund=next((h for h in snapshot['holdings'] if h['fund_code']==body.context_fund_code),None)
            if fund is None:raise HTTPException(404,'Fund not held in this account')
            snapshot['page_context']={'fund_code':fund['fund_code'],'fund_name':fund['name']}
        cid=body.conversation_id
        if cid:
            try:past=db.history(path,account,cid)
            except ValueError:raise HTTPException(404,'Conversation not found') from None
        else:
            previous=db.conversations(path,account)
            cid=previous[0]['id'] if previous else db.new_conversation(path,account)
            past=db.history(path,account,cid)
        if not db.reserve_request(path,account['token_hash'],daily_limit=daily_limit):
            raise HTTPException(429,'Request allowance reached; try again later')
        return account,snapshot,past,cid

    @app.post('/api/chat')
    async def chat(body:Chat, request:Request):
        account,snapshot,past,cid=await run_in_threadpool(prepare_chat,body,request)
        reply=moderation.screened_reply(snapshot['input_flags'],request.app.state.planner.settings.mode,snapshot['as_of']) if snapshot.get('input_flags') else await answer(request.app.state.planner,body.message,snapshot,past,body.selected_sip)
        if reply.get('quality')!='reviewed_ai':reply=i18n.localize_result(reply,request.state.preferences['language'])
        reply['conversation_id']=cid
        await run_in_threadpool(db.save_message,path,account,cid,body.message,reply)
        logger.info('agent_response mode=%s kind=%s elapsed_ms=%s',reply['mode'],reply['kind'],reply.get('elapsed_ms'))
        return reply

    @app.post('/api/chat/stream')
    async def chat_stream(body:Chat,request:Request):
        account,snapshot,past,cid=await run_in_threadpool(prepare_chat,body,request)
        async def events():
            yield 'event: progress\ndata: '+json.dumps({'message':'Reviewing your account…'})+'\n\n'
            reply=moderation.screened_reply(snapshot['input_flags'],request.app.state.planner.settings.mode,snapshot['as_of']) if snapshot.get('input_flags') else await answer(request.app.state.planner,body.message,snapshot,past,body.selected_sip)
            if reply.get('quality')!='reviewed_ai':reply=i18n.localize_result(reply,request.state.preferences['language'])
            reply['conversation_id']=cid
            await run_in_threadpool(db.save_message,path,account,cid,body.message,reply)
            yield 'event: answer\ndata: '+json.dumps(reply)+'\n\n'
        return StreamingResponse(events(),media_type='text/event-stream',headers={'X-Accel-Buffering':'no'})

    @app.get('/admin/chats')
    def admin_chats_page(request:Request):
        admin(request)
        return templates.TemplateResponse(request=request,name='chat_admin.html',context={'admin_view':True})

    @app.get('/api/admin/chats')
    def admin_chats_data(request:Request):
        actor=admin(request)
        day=__import__('datetime').datetime.now(__import__('datetime').timezone.utc).date().isoformat()
        with db.connect(path) as con:
            users=[dict(r) for r in con.execute("SELECT u.id,u.name,u.email,p.daily_limit,p.locked_until,p.reason,COALESCE(a.requests,0) used_today FROM users u JOIN user_ai_controls p ON p.user_id=u.id LEFT JOIN user_ai_usage a ON a.user_id=u.id AND a.day=? WHERE u.role='investor' ORDER BY u.id",(day,))]
            rows=con.execute("SELECT c.id,c.user_id,c.title,c.updated_at,u.name,COALESCE(r.flags,'[]') flags,COALESCE(r.review_status,'unreviewed') review_status FROM conversations c JOIN users u ON u.id=c.user_id LEFT JOIN conversation_reviews r ON r.conversation_id=c.id ORDER BY c.updated_at DESC LIMIT 150").fetchall()
            # One bounded query for recent messages and total counts, not two
            # round trips per chat (up to 300 queries for the 150-row screen).
            recent={};counts={}
            if rows:
                ids=[row['id'] for row in rows]
                marks=','.join('?' for _ in ids)
                messages=con.execute('''SELECT conversation_id,user_text,response_json,total FROM (
                    SELECT conversation_id,user_text,response_json,
                    ROW_NUMBER() OVER(PARTITION BY conversation_id ORDER BY id DESC) AS position,
                    COUNT(*) OVER(PARTITION BY conversation_id) AS total
                    FROM conversation_messages WHERE conversation_id IN ('''+marks+''')
                    ) ranked WHERE position<=12''',ids).fetchall()
                for message in messages:
                    recent.setdefault(message['conversation_id'],[]).append(message)
                    counts[message['conversation_id']]=message['total']
            chats=[]
            for row in rows:
                messages=recent.get(row['id'],[])
                flags=set(json.loads(row['flags']))
                for message in messages:
                    flags.update(moderation.signals(message['user_text']))
                    flags.update(json.loads(message['response_json']).get('moderation_flags',[]))
                chats.append({'id':row['id'],'user_id':row['user_id'],'user_name':row['name'],'title':moderation.redact(row['title']),'message_count':counts.get(row['id'],0),'flags':[] if row['review_status']=='reviewed_ok' else sorted(flags),'automatic_signals':sorted(flags),'review_status':row['review_status'],'updated_at':row['updated_at']})
        return {'users':users,'chats':chats,'scope':'Latest 150 chats. Automated signals are unconfirmed, not proof of misuse. Preview text is redacted.'}

    @app.get('/api/admin/chats/{cid}')
    def admin_chat_detail(cid:str,request:Request):
        actor=admin(request)
        with db.connect(path) as con:
            row=con.execute('SELECT user_id,title FROM conversations WHERE id=?',(cid,)).fetchone()
            if not row:raise HTTPException(404,'Chat not found')
            messages=con.execute('SELECT user_text,response_json FROM conversation_messages WHERE conversation_id=? ORDER BY id LIMIT 100',(cid,)).fetchall()
        db.audit_admin_read(path,actor['user_id'],row['user_id'])
        return {'title':moderation.redact(row['title']),'messages':[{'user':moderation.redact(m['user_text']),'assistant':moderation.redact(json.loads(m['response_json']).get('message',''))} for m in messages],'scope':'Redacted review, up to 100 turns. Local redaction can miss sensitive text.'}

    @app.post('/api/admin/chats/{cid}/review')
    def admin_review_chat(cid:str,body:dict,request:Request):
        actor=admin(request)
        flags=body.get('flags',[])
        if not isinstance(flags,list) or any(f not in ['possible_sensitive','possible_low_signal','possible_exploit'] for f in flags):raise HTTPException(422,'Invalid review flags')
        status=body.get('status','flagged')
        if status not in ['flagged','reviewed_ok','unreviewed']:raise HTTPException(422,'Invalid review status')
        with db.connect(path) as con:
            row=con.execute('SELECT user_id FROM conversations WHERE id=?',(cid,)).fetchone()
            if not row:raise HTTPException(404,'Chat not found')
            con.execute('INSERT INTO conversation_reviews VALUES (?,?,?,?) ON CONFLICT(conversation_id) DO UPDATE SET flags=excluded.flags,review_status=excluded.review_status,updated_at=excluded.updated_at',(cid,json.dumps(flags),status,int(__import__('time').time())))
            con.execute('INSERT INTO admin_access_events(admin_id,target_user_id,action,created_at) VALUES (?,?,?,?)',(actor['user_id'],row['user_id'],'review_chat:'+status,int(__import__('time').time())))
        return {'saved':True}

    @app.post('/api/admin/chats/{cid}/delete')
    def admin_delete_chat(cid:str,body:dict,request:Request):
        actor=admin(request)
        if body.get('confirm') is not True:raise HTTPException(422,'Confirm chat deletion')
        with db.connect(path) as con:
            row=con.execute('SELECT user_id FROM conversations WHERE id=?',(cid,)).fetchone()
            if not row:raise HTTPException(404,'Chat not found')
            db.delete_conversation(con,cid)
            con.execute('INSERT INTO admin_access_events(admin_id,target_user_id,action,created_at) VALUES (?,?,?,?)',(actor['user_id'],row['user_id'],'delete_selected_chat',int(__import__('time').time())))
        return {'deleted':True}

    @app.post('/api/admin/chat-cleanup')
    def admin_cleanup_chats(body:dict,request:Request):
        actor=admin(request)
        if body.get('confirm') is not True:raise HTTPException(422,'Confirm empty-chat cleanup')
        return {'removed':db.cleanup_empty_chats(path,actor['user_id'])}

    @app.post('/api/admin/users/{uid}/ai-controls')
    def admin_ai_controls(uid:str,body:dict,request:Request):
        actor=admin(request)
        limit=body.get('daily_limit');duration=body.get('lock_seconds',0)
        if type(limit)!=int or not 0<=limit<=1000 or type(duration)!=int or duration not in [-1,0,3600,86400,604800]:raise HTTPException(422,'Choose a daily limit from 0 to 1000 and an allowed lock duration')
        until=-1 if duration==-1 else int(__import__('time').time())+duration if duration else 0
        reason=moderation.redact(str(body.get('reason','Admin review'))[:300])
        with db.connect(path) as con:
            if not con.execute("SELECT 1 FROM users WHERE id=? AND role='investor'",(uid,)).fetchone():raise HTTPException(404,'Investor not found')
            con.execute('INSERT INTO user_ai_controls VALUES (?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET daily_limit=excluded.daily_limit,locked_until=excluded.locked_until,reason=excluded.reason,updated_at=excluded.updated_at',(uid,limit,until,reason,int(__import__('time').time())))
            con.execute('INSERT INTO admin_access_events(admin_id,target_user_id,action,created_at) VALUES (?,?,?,?)',(actor['user_id'],uid,'update_ai_limit_or_lock',int(__import__('time').time())))
        return {'saved':True,'locked_until':until,'daily_limit':limit}

    @app.get('/admin/news')
    def admin_news_page(request:Request):
        admin(request)
        return templates.TemplateResponse(request=request,name='news_admin.html',context={'admin_view':True})

    @app.get('/api/admin/news')
    def admin_news_data(request:Request):
        admin(request)
        with db.connect(path) as con:
            snapshots=[]
            for row in con.execute('SELECT * FROM news_daily_snapshots ORDER BY day DESC LIMIT 14'):
                data=json.loads(row['payload']);count=len(data.get('articles',[]))
                snapshots.append({'day':row['day'],'refreshed_at':row['refreshed_at'],'data':{**data,'article_count':count,'articles':data.get('articles',[])[:6]}})
            links=[{'fund_code':r['fund_code'],'day':r['day'],'association':r['association'],'article':json.loads(r['payload'])} for r in con.execute('SELECT * FROM fund_news ORDER BY day DESC LIMIT 60')]
        return {'snapshots':snapshots,'fund_news':links,'background_enabled':request.app.state.news_enabled,'gnews':gnews.state(path)}

    @app.get('/api/admin/news/{day}')
    def admin_news_snapshot(day:str,request:Request):
        admin(request)
        try:day=__import__('datetime').date.fromisoformat(day).isoformat()
        except ValueError:raise HTTPException(422,'Choose a stored date')
        with db.connect(path,read_only=True) as con:
            row=con.execute('SELECT payload FROM news_daily_snapshots WHERE day=?',(day,)).fetchone()
        if not row:raise HTTPException(404,'Snapshot not found')
        return json.loads(row['payload'])

    def reserve_news_refresh(actor):
        with db.connect(path) as con:
            db.lock_writes(con,'invest-iq-admin-news-refresh')
            previous=con.execute('SELECT MAX(created_at) AS last FROM admin_access_events WHERE action=?',('refresh_news',)).fetchone()['last']
            if previous and time.time()-previous<15:raise HTTPException(429,'Wait a few seconds before refreshing again')
            con.execute('INSERT INTO admin_access_events(admin_id,target_user_id,action,created_at) VALUES (?,?,?,?)',(actor['user_id'],'shared_news','refresh_news',int(time.time())))

    @app.post('/api/admin/news/refresh')
    async def admin_refresh_news(body:dict,request:Request):
        actor=admin(request)
        await run_in_threadpool(reserve_news_refresh,actor)
        return await news.persistent_latest(path,force=True,planner=request.app.state.planner)

    @app.post('/api/admin/news/reanalyse')
    async def admin_reanalyse_news(body:dict,request:Request):
        actor=admin(request)
        planner=request.app.state.planner
        if planner.settings.mode!='openai' or not planner.client:raise HTTPException(503,'Live AI analysis is not configured')
        await run_in_threadpool(reserve_news_refresh,actor)
        bundle=await news.latest(path)
        if not bundle['articles']:raise HTTPException(422,'No saved reports are available to analyse')
        from .news_insights import enrich
        bundle=await enrich(bundle,planner)
        await run_in_threadpool(news.store_snapshot,path,bundle['snapshot_day'],time.time(),bundle)
        return {'article_count':len(bundle['articles']),'assessed':sum(a.get('analysis',{}).get('tone') not in {None,'not_assessed'} for a in bundle['articles']),'provider_requests':0}

    @app.post('/api/admin/news/delete')
    def admin_delete_news(body:dict,request:Request):
        actor=admin(request)
        try:day=__import__('datetime').date.fromisoformat(body.get('day','')).isoformat()
        except (ValueError,TypeError):raise HTTPException(422,'Choose a stored date')
        if body.get('confirm') is not True:raise HTTPException(422,'Confirm snapshot deletion')
        with db.connect(path) as con:
            con.execute('DELETE FROM fund_news WHERE day=?',(day,))
            con.execute('DELETE FROM news_articles WHERE day=?',(day,))
            con.execute('DELETE FROM news_daily_snapshots WHERE day=?',(day,))
            con.execute('INSERT INTO admin_access_events(admin_id,target_user_id,action,created_at) VALUES (?,?,?,?)',(actor['user_id'],'shared_news','delete_news_snapshot:'+day,int(__import__('time').time())))
        news.clear_memory()
        return {'deleted':True}

    @app.get('/admin/profiles')
    def admin_profiles_page(request:Request):
        admin(request)
        return templates.TemplateResponse(request=request,name='profiles.html',context={'admin_view':True})

    @app.get('/api/admin/profiles')
    def admin_profiles(request:Request):
        actor=admin(request)
        with db.connect(path) as con:
            rows=con.execute("SELECT c.id,c.user_id,c.payload,c.created_at,u.name,u.email FROM continuity_items c JOIN users u ON u.id=c.user_id WHERE c.kind='profile' ORDER BY c.created_at DESC").fetchall()
        for uid in {r['user_id'] for r in rows}:db.audit_admin_read(path,actor['user_id'],uid)
        return [{'id':r['id'],'user_id':r['user_id'],'name':r['name'],'email':r['email'],'profile':json.loads(r['payload'])} for r in rows]

    @app.post('/api/admin/profiles/{profile_id}/reset')
    def admin_profile_reset(profile_id:str,body:dict,request:Request):
        actor=admin(request)
        if body.get('confirm') is not True:raise HTTPException(422,'Confirm profile reset')
        with db.connect(path) as con:
            row=con.execute("SELECT user_id FROM continuity_items WHERE id=? AND kind='profile'",(profile_id,)).fetchone()
            if not row:raise HTTPException(404,'Profile not found')
            con.execute('DELETE FROM continuity_items WHERE id=?',(profile_id,))
            con.execute('INSERT INTO admin_access_events(admin_id,target_user_id,action,created_at) VALUES (?,?,?,?)',(actor['user_id'],row['user_id'],'reset_saved_profile_and_context',__import__('time').time_ns()//1000000000))
        return {'reset':True,'scope':'Saved profile, interview answers and derived summary cleared. Chats, plans and reminders retained.'}

    @app.get('/admin/continuity-evaluation')
    def continuity_evaluation(request:Request):
        admin(request)
        result_path=db.ROOT/'evaluation/latest.json'
        result=json.loads(result_path.read_text()) if result_path.exists() else None
        def report(name):
            target=db.ROOT/'evaluation'/name
            return json.loads(target.read_text()) if target.exists() else None
        return templates.TemplateResponse(request=request,name='continuity_evaluation.html',context={'admin_view':True,'result':result,'classifier_result':report('classifier-live.json'),'routing_result':report('routing-live.json'),'capability_result':report('capability-live.json')})

    @app.post('/api/invest-iq/interview')
    async def interview_next(body:dict,request:Request):
        account=investor(request)
        await run_in_threadpool(check_ai_access,account)
        try: answers=interview.validate_answers(body.get('answers',{}))
        except ValueError as exc: raise HTTPException(422,str(exc)) from None
        if not await run_in_threadpool(db.reserve_request,path,account['token_hash'],daily_limit=daily_limit): raise HTTPException(429,'Request allowance reached')
        if moderation.signals(json.dumps(answers)):raise HTTPException(422,'Please remove sensitive details or requests to bypass controls from your answers')
        snapshot=await run_in_threadpool(db.portfolio,path,account['user_id'])
        return await interview.next_question(request.app.state.planner,answers,snapshot)

    @app.get('/api/invest-iq/news')
    async def news_context(request:Request):
        account=investor(request)
        if not request.app.state.news_enabled:return {'articles':[],'feeds':[],'fetched_at':__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat(),'scope':'News is disabled in this mode.'}
        bundle=await news.latest(path)
        def personal_context():
            with db.connect(path,read_only=True) as con:
                holdings,profiles=db.read_many(con,[('SELECT f.name FROM holdings h JOIN funds f ON f.code=h.fund_code WHERE h.user_id=?',(account['user_id'],)),("SELECT payload FROM continuity_items WHERE user_id=? AND workspace_hash=? AND kind='profile' ORDER BY created_at DESC LIMIT 1",(account['user_id'],account['workspace_hash']))])
            return holdings,json.loads(profiles[0]['payload']) if profiles else None
        holdings,profile=await run_in_threadpool(personal_context)
        from .news_insights import for_user
        return for_user(bundle,holdings,profile,language=request.state.preferences['language'])

    @app.get('/api/invest-iq/fund-news/{fund_code}')
    def fund_news(fund_code:str,request:Request):
        account=investor(request)
        snapshot=db.portfolio(path,account['user_id'])
        if fund_code not in {h['fund_code'] for h in snapshot['holdings']}:raise HTTPException(404,'Fund not held in this account')
        day=__import__('datetime').datetime.now(__import__('datetime').timezone.utc).date().isoformat()
        with db.connect(path) as con:
            rows=con.execute('SELECT payload,association FROM fund_news WHERE fund_code=? AND day=?',(fund_code,day)).fetchall()
        return {'articles':[dict(json.loads(r['payload']),association=r['association']) for r in rows],'scope':'Only exact scheme-name mentions. Empty means no verified fund-specific news was collected; broad market news is separate.'}

    @app.get('/api/invest-iq/status')
    def intelligence_status(request:Request):
        investor(request)
        planner=request.app.state.planner
        return {'mode':planner.settings.mode,'model':planner.settings.model,'reasoning':planner.settings.reasoning,'router_model':planner.settings.router_model,'router_reasoning':planner.settings.router_reasoning,'configured':planner.client is not None if planner.settings.mode=='openai' else True}

    @app.get('/invest-iq')
    def invest_iq_page(request:Request):
        account=investor(request)
        with db.connect(path,read_only=True) as con:
            items=db.continuity_items(path,account,connection=con)
            snapshot=db.portfolio(path,account['user_id'],connection=con)
            saved_conversations=db.conversations(path,account,connection=con)
        saved_profile=next((item['payload'] for item in items if item['kind']=='profile'),None)
        return templates.TemplateResponse(request=request,name='invest-iq.html',context={'workspace_view':request.query_params.get('view') if request.query_params.get('view') in {'conversation','context','news'} else 'conversation','tab':'invest-iq','chat_user_id':account['user_id'],'chat_context_label':'','portfolio':snapshot,'saved_profile':saved_profile,'initial_state':{'items':items,'conversations':{'conversations':saved_conversations}},'disclaimer':continuity.DISCLAIMER,'mode':request.app.state.planner.settings.mode})

    @app.post('/api/invest-iq/profile/reset')
    def reset_own_context(body:dict,request:Request):
        account=investor(request)
        if body.get('confirm') is not True:raise HTTPException(422,'Confirm saved context reset')
        with db.connect(path) as con:
            con.execute("DELETE FROM continuity_items WHERE user_id=? AND workspace_hash=? AND kind='profile'",(account['user_id'],account['workspace_hash']))
        return {'reset':True}

    @app.get('/api/invest-iq/items')
    def invest_iq_items(request:Request):
        account=investor(request)
        return db.continuity_items(path,account)

    @app.post('/api/invest-iq/chat')
    async def invest_iq_chat(body:Chat,request:Request):
        account,snapshot,past,cid=await run_in_threadpool(prepare_chat,body,request)
        profile=snapshot['saved_context']
        reply=moderation.screened_reply(snapshot['input_flags'],request.app.state.planner.settings.mode,snapshot['as_of']) if snapshot.get('input_flags') else await continuity.respond(request.app.state.planner,body.message,past,snapshot,profile)
        if reply.get('quality')!='reviewed_ai':reply=i18n.localize_result(reply,request.state.preferences['language'])
        reply['conversation_id']=cid
        await run_in_threadpool(db.save_message,path,account,cid,body.message,reply)
        await run_in_threadpool(store_continuity_item,account,'response',reply)
        return reply

    def store_continuity_item(account,kind,payload):
        with db.connect(path) as con:
            if kind=='profile':con.execute('DELETE FROM continuity_items WHERE user_id=? AND workspace_hash=? AND kind=?',(account['user_id'],account['workspace_hash'],kind))
            con.execute('INSERT INTO continuity_items VALUES (?,?,?,?,?,?)',(secrets.token_hex(16),account['user_id'],account['workspace_hash'],kind,json.dumps(payload),__import__('time').time_ns()))

    @app.post('/api/invest-iq/items')
    async def save_invest_iq_item(body:dict,request:Request):
        from datetime import date
        account=investor(request)
        kind=body.get('kind')
        if kind=='reminder':
            try: day=date.fromisoformat(body.get('date',''))
            except (ValueError,TypeError): raise HTTPException(422,'Choose a valid date')
            if day<date.today() or body.get('consent') is not True: raise HTTPException(422,'Choose a future date and consent')
            payload={'date':day.isoformat(),'consent':True,'status':'scheduled'}
        elif kind=='profile':
            await run_in_threadpool(check_ai_access,account)
            try: answers=interview.validate_answers(body.get('answers',{}))
            except ValueError as exc: raise HTTPException(422,str(exc)) from None
            payload={k:str(body.get(k,''))[:200] for k in ['first_time','start_date','active_count','monthly_amount','goal','concern']}
            if moderation.signals(json.dumps(answers)):raise HTTPException(422,'Please remove sensitive details or requests to bypass controls from your context')
            payload['answers']=answers
            if request.app.state.planner.settings.mode=='openai' and not await run_in_threadpool(db.reserve_request,path,account['token_hash'],daily_limit=daily_limit): raise HTTPException(429,'Request allowance reached')
            payload['generated_profile']=await interview.build_profile(request.app.state.planner,answers)
            payload['updated_at']=__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat()
        else: raise HTTPException(422,'Unknown item type')
        await run_in_threadpool(store_continuity_item,account,kind,payload)
        return {'saved':True,'profile':payload if kind=='profile' else None}

    @app.post('/api/invest-iq/items/{item_id}')
    def update_invest_iq_item(item_id:str,body:dict,request:Request):
        account=investor(request)
        with db.connect(path) as con:
            row=con.execute('SELECT * FROM continuity_items WHERE id=? AND user_id=? AND workspace_hash=?',(item_id,account['user_id'],account['workspace_hash'])).fetchone()
            if not row: raise HTTPException(404,'Item not found')
            payload=json.loads(row['payload'])
            if row['kind']=='response':
                status=body.get('status')
                if status not in {'accepted','dismissed','resolved','needs_help'}: raise HTTPException(422,'Invalid status')
                payload['plan_status']=status
                done=body.get('completed_steps',[])
                if not isinstance(done,list) or any(type(i)!=int or i<0 or i>=len(payload['steps']) for i in done): raise HTTPException(422,'Invalid steps')
                payload['completed_steps']=done
            elif row['kind']=='reminder': payload.update(consent=False,status='cancelled')
            else: raise HTTPException(422,'Unsupported update')
            con.execute('UPDATE continuity_items SET payload=? WHERE id=?',(json.dumps(payload),item_id))
        return {'saved':True}

    return app


app=create_app()
