"""Measure ordinary requests against an isolated Neon branch, without LLM calls."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import statistics
import sys
import time

from dotenv import dotenv_values


def test_loop():
    loop=asyncio.new_event_loop()
    def heartbeat(): loop.call_later(.01,heartbeat)
    loop.call_later(.01,heartbeat)
    return loop


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--env-file',default='.env.postgres-test')
    parser.add_argument('--source-root',help='Optional MVP directory from another local commit for comparison')
    parser.add_argument('--output',help='Write measurements to JSON')
    args=parser.parse_args()
    values=dotenv_values(args.env_file)
    if not values.get('TEST_DATABASE_URL') or not values.get('TEST_DATABASE_URL_UNPOOLED'):
        parser.error('Provide TEST_DATABASE_URL and TEST_DATABASE_URL_UNPOOLED for an isolated test branch')
    if args.source_root:sys.path.insert(0,str(Path(args.source_root).resolve()))
    admin_password=values.get('TEST_ADMIN_PASSWORD') or 'DatabaseTestAdminOnly'
    os.environ.update({'AGENT_MODE':'offline','NEWS_ENABLED':'false','COOKIE_SECURE':'false',
                       'PERFORMANCE_HEADERS':'true','ADMIN_DEMO_PASSWORD':admin_password,'DATABASE_AUTO_INIT':'false'})
    from fastapi.testclient import TestClient
    from app.main import create_app
    from app import db
    # Only isolated test URLs are accepted. Ensure fixtures and test admin
    # credentials are reproducible; exclude this setup from request timings.
    db.init_db(values['TEST_DATABASE_URL'],values['TEST_DATABASE_URL_UNPOOLED'])
    started=time.perf_counter()
    app=create_app(values['TEST_DATABASE_URL'],database_migration_url=values['TEST_DATABASE_URL_UNPOOLED'])
    rows=[]
    with TestClient(app,backend_options={'loop_factory':test_loop}) as client:
        startup_ms=round((time.perf_counter()-started)*1000,1)
        def measure(method,path,body=None):
            started=time.perf_counter()
            response=client.request(method,path,json=body) if body else client.request(method,path)
            row={'method':method,'path':path,'status':response.status_code,
                 'elapsed_ms':round((time.perf_counter()-started)*1000,1),
                 'server_timing':response.headers.get('server-timing','')}
            rows.append(row);print(json.dumps(row),flush=True)
            response.raise_for_status()
        measure('POST','/api/login',{'email':'demo1@example.com','password':'demo@123'})
        for _ in range(3):
            for path in ('/api/activity-preference','/dashboard','/sips','/invest-iq'):
                measure('GET',path)
        measure('POST','/api/login',{'email':'admin@example.com','password':admin_password})
        for path in ('/admin','/api/admin/profiles','/api/admin/chats'):
            measure('GET',path)
    durations=[r['elapsed_ms'] for r in rows if r['method']=='GET']
    result={'scope':'Local HTTP client with real remote Neon test branch; not deployed Vercel latency.',
            'startup_ms':startup_ms,'median_get_ms':statistics.median(durations),'max_get_ms':max(durations),'requests':rows}
    if args.output:Path(args.output).write_text(json.dumps(result,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k!='requests'}),flush=True)


if __name__=='__main__':
    main()
