"""Source-backed concept bookmarks and independently inspectable retrieval."""
import re,json
from .answer_sources import pool,retrieve

def search(store,q,scope=''):
    return store.classroom_client.call('search',q=q,cid=scope)

def public(rows):
    return [dict(number=i,**{k:r[k] for k in ('name','course','file_id','location','text')}) for i,r in enumerate(rows,1)]

def routes(app,store):
    with store.connect(True) as c:c.execute('CREATE TABLE IF NOT EXISTS desk_topics(term TEXT NOT NULL,scope TEXT NOT NULL,files TEXT NOT NULL,PRIMARY KEY(term,scope))')
    @app.post('/api/study-workspace/search')
    def find(body:dict):return {'sources':public(search(store,body.get('query'),body.get('course') or ''))}
    @app.get('/api/study-workspace/wiki')
    def topics():
        rows=store.all("SELECT term,scope FROM desk_topics ORDER BY term")
        if any(row['scope'] for row in rows):
            from .classroom_bridge import courses
            ids={row['id'] for row in courses(store)}
            return [row for row in rows if not row['scope'] or row['scope'] in ids]
        return rows
    @app.post('/api/study-workspace/wiki')
    def topic(body:dict):
        term=str(body.get('query','')).strip();scope=body.get('course') or ''
        if not 1<=len(term)<=100:raise ValueError('개념 이름은 1~100자로 입력하세요.')
        rows=search(store,term,scope);ids={r['file_id'] for r in rows};old=store.one('SELECT files FROM desk_topics WHERE term=? AND scope=?',(term,scope));prior=set(json.loads(old['files'])) if old else set()
        client=getattr(store,'classroom_client',None)
        missing=len(prior-set(client.call('available_files'))) if client and prior else sum(not store.one("SELECT id FROM files WHERE id=? AND status='ready'",(i,)) for i in prior)
        if body.get('save') and rows:store.execute('INSERT OR REPLACE INTO desk_topics VALUES(?,?,?)',(term,scope,json.dumps(sorted(prior|ids))))
        related=[x['term'] for x in store.all('SELECT term,files FROM desk_topics WHERE scope=? AND term!=?',(scope,term)) if ids.intersection(json.loads(x['files']))];return {'sources':public(rows),'missing':missing,'related':related}
