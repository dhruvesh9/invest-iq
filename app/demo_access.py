"""Password-free access to isolated fictional data. No registration or admin grant."""
from datetime import datetime,timezone
import os
import secrets
import time
from . import db,personas

class DemoError(ValueError):
    def __init__(self,status,message):self.status=status;super().__init__(message)


def start(path,workspace_hash,previous_token=None):
    now=int(time.time())
    with db.connect(path) as con:
        db.lock_writes(con,'invest-iq-public-demo-start')
        entry=con.execute('SELECT p.*,u.role,u.scenario FROM public_demo_workspaces p JOIN users u ON u.id=p.user_id WHERE p.workspace_hash=?',(workspace_hash,)).fetchone()
        if entry:
            if entry['role']!='investor' or entry['scenario']!='public_demo':raise DemoError(503,'This workspace is unavailable. Please contact the project owner.')
            uid=entry['user_id']
            if entry['last_seen_at']>now-1800 and previous_token and con.execute('SELECT 1 FROM sessions WHERE token_hash=? AND user_id=? AND workspace_hash=? AND expires_at>?',(db.digest(previous_token),uid,workspace_hash,now)).fetchone():
                return {'token':previous_token,'user_id':uid,'resumed':True}
            raise DemoError(401,'This session has ended. Open a fresh workspace.')
        else:
            midnight=int(datetime.now(timezone.utc).replace(hour=0,minute=0,second=0,microsecond=0).timestamp())
            count=con.execute('SELECT count(*) FROM public_demo_workspaces WHERE created_at>=?',(midnight,)).fetchone()[0]
            if count>=max(1,min(1000,int(os.getenv('PUBLIC_DEMO_DAILY_START_LIMIT','100')))):
                raise DemoError(429,'Public access is busy today. Please try again later or use an existing account.')
            try:persona=personas.choose(con)
            except ValueError as exc:raise DemoError(503,str(exc)) from None
            uid='inv_'+secrets.token_hex(16)
            address=persona['name'].lower().replace(' ','.')+'+'+uid[-8:]+'@example.com'
            con.execute('INSERT INTO users(id,name,scenario,email,password_hash,role) VALUES (?,?,?,?,?,?)',(uid,persona['name'],'public_demo',address,None,'investor'))
            personas.populate(con,uid,persona)
            con.execute('INSERT INTO user_ai_controls VALUES (?,?,?,?,?)',(uid,40,0,'Guest daily request allowance',now))
            con.execute('INSERT INTO public_demo_workspaces VALUES (?,?,?,?,?)',(workspace_hash,uid,now,now,now))
        con.execute('UPDATE public_demo_workspaces SET last_started_at=?,last_seen_at=? WHERE workspace_hash=?',(now,now,workspace_hash))
        con.execute('DELETE FROM sessions WHERE expires_at<=?',(now,))
        # One active session for this anonymous workspace; request usage remains per user/day.
        con.execute('DELETE FROM sessions WHERE user_id=?',(uid,))
        if previous_token:con.execute('DELETE FROM sessions WHERE token_hash=?',(db.digest(previous_token),))
        token=secrets.token_urlsafe(32)
        con.execute('INSERT INTO sessions(token_hash,user_id,expires_at,workspace_hash) VALUES (?,?,?,?)',(db.digest(token),uid,now+86400,workspace_hash))
        return {'token':token,'user_id':uid,'resumed':bool(entry)}
