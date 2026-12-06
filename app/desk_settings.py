"""Preferences and non-destructive chat archiving for the personal study desk."""
import json
DEFAULT={'model':'','effort':'','tone':'','guide':''}

def prefs(store):
    row=store.one('SELECT body FROM desk_settings WHERE id=1')
    saved=json.loads(row['body']) if row else {}
    return {k:saved.get(k,v) for k,v in DEFAULT.items()}

def routes(app,chat):
    s=chat.store
    with s.connect(True) as c:
        c.execute('CREATE TABLE IF NOT EXISTS desk_settings(id INTEGER PRIMARY KEY,body TEXT NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS desk_archive(project TEXT,thread TEXT,PRIMARY KEY(project,thread))')
        c.execute('CREATE TABLE IF NOT EXISTS desk_thread_order(project TEXT PRIMARY KEY,ids TEXT NOT NULL)')
        c.execute("CREATE TABLE IF NOT EXISTS desk_thread_meta(project TEXT,thread TEXT,title TEXT DEFAULT '',pinned INTEGER DEFAULT 0,PRIMARY KEY(project,thread))")
    from .work_folders import install
    install(app,s)
    @app.get('/api/study-workspace/thread-meta/{project}')
    def meta(project:str):return s.all('SELECT thread,title,pinned FROM desk_thread_meta WHERE project=?',(project,))
    @app.post('/api/study-workspace/thread-meta/{project}')
    def change_thread(project:str,body:dict):
        key=(project,body.get('thread'));act=body.get('action')
        with s.connect(True) as c:
            if not isinstance(key[1],str) or not c.execute('SELECT 1 FROM desk_turns WHERE project=? AND thread=? LIMIT 1',key).fetchone():raise ValueError('대화를 찾을 수 없습니다.')
            if act=='delete' and body.get('confirmed') is True:
                c.execute('DELETE FROM desk_refs WHERE turn_id IN (SELECT rowid FROM desk_turns WHERE project=? AND thread=?)',key)
                for table in ('desk_archive','desk_thread_meta','desk_thread_course','desk_legacy_drafts','desk_turns'):c.execute(f'DELETE FROM {table} WHERE project=? AND thread=?',key)
                row=c.execute('SELECT ids FROM desk_thread_order WHERE project=?',(project,)).fetchone()
                if row:c.execute('UPDATE desk_thread_order SET ids=? WHERE project=?',(json.dumps([v for v in json.loads(row[0]) if v!=key[1]]),project))
            elif act=='pin' and type(body.get('pinned')) is bool:
                c.execute('INSERT INTO desk_thread_meta(project,thread,pinned) VALUES(?,?,?) ON CONFLICT(project,thread) DO UPDATE SET pinned=excluded.pinned',(*key,int(body['pinned'])))
            elif act=='rename' and isinstance(body.get('title'),str) and 1<=len(body['title'].strip())<=80:
                c.execute('INSERT INTO desk_thread_meta(project,thread,title) VALUES(?,?,?) ON CONFLICT(project,thread) DO UPDATE SET title=excluded.title',(*key,body['title'].strip()))
            else:raise ValueError('요청 또는 대화 이름(1~80자)을 확인하세요.')
        return {'ok':True}
    @app.get('/api/study-workspace/thread-order/{project}')
    def order(project:str):
        row=s.one('SELECT ids FROM desk_thread_order WHERE project=?',(project,));return json.loads(row['ids']) if row else []
    @app.post('/api/study-workspace/thread-order/{project}')
    def save_order(project:str,body:dict):
        ids=body.get('ids');valid={r['thread'] for r in s.all('SELECT DISTINCT thread FROM desk_turns WHERE project=?',(project,))}
        if not isinstance(ids,list) or not ids or any(not isinstance(x,str) or x not in valid for x in ids) or len(set(ids))!=len(ids):raise ValueError('대화 목록을 확인하세요.')
        s.execute('INSERT OR REPLACE INTO desk_thread_order VALUES(?,?)',(project,json.dumps(ids)));return {'ok':True}
    @app.get('/api/study-workspace/preferences')
    def get():return prefs(s)
    @app.post('/api/study-workspace/preferences')
    def update(body:dict):
        if not body or not body.keys()<=DEFAULT.keys():raise ValueError('잘못된 설정입니다.')
        v={**prefs(s),**body}
        if any(type(v[k]) is not type(DEFAULT[k]) for k in DEFAULT) or len(v['guide'])>3000 or v['tone'] not in ('','친근하게','간결하게','차분하게'):raise ValueError('설정값을 확인하세요.')
        if ('model' in body or 'effort' in body) and (v['model'] or v['effort']):
            from .desk_providers import resolve_model
            m=resolve_model(chat,v['model'])
            if not m or (v['effort'] and v['effort'] not in [e['reasoningEffort'] for e in m.get('supportedReasoningEfforts',[])]):raise ValueError('모델과 사고 수준을 확인하세요.')
        s.execute('INSERT OR REPLACE INTO desk_settings VALUES(1,?)',(json.dumps(v,ensure_ascii=False),));return v
    @app.get('/api/study-workspace/archive')
    def archived():return s.all('SELECT a.project,a.thread,COALESCE(CASE WHEN length(m.title)>0 THEN m.title END,t.question) AS title FROM desk_archive a LEFT JOIN desk_thread_meta m USING(project,thread) JOIN desk_turns t ON t.rowid=(SELECT min(x.rowid) FROM desk_turns x WHERE x.project=a.project AND x.thread=a.thread) ORDER BY a.rowid DESC')
    @app.post('/api/study-workspace/archive')
    def archive(body:dict):
        pair=(body.get('project'),body.get('thread'));flag=body.get('archived')
        if type(flag) is not bool or not all(isinstance(k,str) for k in pair) or not s.one('SELECT 1 FROM desk_turns WHERE project=? AND thread=? LIMIT 1',pair):raise ValueError('저장된 대화를 선택하세요.')
        s.execute('INSERT OR IGNORE INTO desk_archive VALUES(?,?)' if flag else 'DELETE FROM desk_archive WHERE project=? AND thread=?',pair);return {'ok':True}
    @app.post('/api/study-workspace/archive/read')
    def preview(body:dict):return s.all('SELECT question,answer FROM desk_turns t JOIN desk_archive a USING(project,thread) WHERE t.project=? AND t.thread=? ORDER BY t.rowid',(body.get('project'),body.get('thread')))
