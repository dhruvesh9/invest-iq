"""Display preferences belong to the current account and browser workspace."""
DEFAULTS={'display_name':'','language':'en','theme':'light','text_size':'standard'}
def get(path,account=None,cookies=None):
    from . import db
    result=dict(DEFAULTS)
    if cookies:
        for key in ['language','theme','text_size']:
            value=cookies.get('ui_'+key)
            if value in {'language':['en','hi'],'theme':['light','dark'],'text_size':['standard','large','larger']}[key]:result[key]=value
    if account:
        if 'pref_display_name' in account:
            if account['pref_display_name'] is not None:
                result.update({k:account['pref_'+k] for k in DEFAULTS})
            return result
        with db.connect(path,read_only=True) as con:
            row=con.execute('SELECT * FROM user_preferences WHERE user_id=? AND workspace_hash=?',(account['user_id'],account['workspace_hash'])).fetchone()
        if row:result.update({k:row[k] for k in DEFAULTS})
    return result

def save(path,account,body):
    from . import db
    from .moderation import redact
    current=get(path,account)
    for key,allowed in {'language':['en','hi'],'theme':['light','dark'],'text_size':['standard','large','larger']}.items():
        if key in body:
            if body[key] not in allowed:raise ValueError('Unsupported display preference')
            current[key]=body[key]
    if 'display_name' in body:
        name=str(body['display_name']).strip()
        if not name or len(name)>60 or redact(name)!=name:raise ValueError('Enter a display name from 1 to 60 characters without sensitive details')
        current['display_name']=name
    with db.connect(path) as con:
        con.execute('INSERT INTO user_preferences VALUES (?,?,?,?,?,?) ON CONFLICT(user_id,workspace_hash) DO UPDATE SET display_name=excluded.display_name,language=excluded.language,theme=excluded.theme,text_size=excluded.text_size',(account['user_id'],account['workspace_hash'],current['display_name'],current['language'],current['theme'],current['text_size']))
    return current
