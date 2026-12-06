"""Named study spaces and projects. Stores chat turns, not learner profiles."""
from uuid import uuid4
from pathlib import Path
import base64,tempfile
from .chat_attachments import parse,ALLOWED

def routes(app,store):
    with store.connect(True) as c:
        c.execute('CREATE TABLE IF NOT EXISTS desk_spaces(id TEXT PRIMARY KEY,name TEXT NOT NULL)');c.execute("INSERT OR IGNORE INTO desk_spaces VALUES('default','내 스페이스')")
        c.execute('CREATE TABLE IF NOT EXISTS desk_projects(id TEXT PRIMARY KEY,space TEXT NOT NULL,name TEXT NOT NULL)');c.execute("INSERT OR IGNORE INTO desk_projects VALUES('default','default','일반')")
        c.execute('CREATE TABLE IF NOT EXISTS desk_turns(project TEXT NOT NULL,thread TEXT NOT NULL,question TEXT NOT NULL,answer TEXT NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS desk_guides(project TEXT PRIMARY KEY,guide TEXT NOT NULL)');c.execute('CREATE TABLE IF NOT EXISTS desk_docs(project TEXT NOT NULL,name TEXT NOT NULL,body TEXT NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS desk_thread_course(project TEXT,thread TEXT,course TEXT NOT NULL,PRIMARY KEY(project,thread))')
        # Only pre-upgrade threads can have a course-dependent drafts directory.
        if not c.execute("SELECT 1 FROM sqlite_master WHERE name='desk_legacy_drafts'").fetchone():
            c.execute("CREATE TABLE desk_legacy_drafts(project TEXT,thread TEXT,scope TEXT NOT NULL,PRIMARY KEY(project,thread))")
            c.execute("""INSERT INTO desk_legacy_drafts
                SELECT DISTINCT t.project,t.thread,coalesce(b.course,'')
                FROM desk_turns t LEFT JOIN desk_thread_course b USING(project,thread)
                WHERE substr(t.thread,1,3)!='ws-' AND coalesce(b.course,'')!='@workspace'""")
            if c.execute("SELECT 1 FROM sqlite_master WHERE name='desk_agent_checkpoint'").fetchone():
                c.execute("""INSERT OR IGNORE INTO desk_legacy_drafts
                    SELECT project,thread,json_extract(scope,'$[0]') FROM desk_agent_checkpoint
                    WHERE json_valid(scope) AND json_type(scope)='array'
                      AND json_extract(scope,'$[0]')!='@workspace' AND substr(thread,1,3)!='ws-'
                    ORDER BY rowid DESC""")
            # A first turn may be interrupted after writing its draft but before saving its answer.
            if c.execute("SELECT 1 FROM sqlite_master WHERE name='desk_pending'").fetchone():
                c.execute("""INSERT OR IGNORE INTO desk_legacy_drafts
                    SELECT coalesce(json_extract(body,'$.project'),'default'),json_extract(body,'$.thread'),
                           json_extract(body,'$.course') FROM desk_pending
                    WHERE json_extract(body,'$.course')!='@workspace'
                      AND substr(json_extract(body,'$.thread'),1,3)!='ws-'""")
    @app.post('/api/study-workspace/projects/{pid}/thread-course')
    def move_course(pid:str,body:dict):
        tid=body.get('thread');cid=body.get('course')
        if not isinstance(cid,str) or not isinstance(tid,str) or not store.one('SELECT 1 FROM desk_turns WHERE project=? AND thread=?',(pid,tid)):raise ValueError('대화를 확인하세요.')
        from .classroom_bridge import courses
        if cid not in ('','@workspace') and not courses(store,cid):
            raise ValueError('과목을 확인하세요.')
        store.execute('INSERT OR REPLACE INTO desk_thread_course VALUES(?,?,?)',(pid,tid,cid));return {'ok':True}
    @app.post('/api/study-workspace/projects/{pid}/context')
    def context(pid:str,body:dict):
        if not store.one('SELECT id FROM desk_projects WHERE id=?',(pid,)):raise ValueError('프로젝트를 확인하세요.')
        if 'guide' in body:
            guide=body['guide'];assert isinstance(guide,str)
            if len(guide)>3000:raise ValueError('지침은 3000자까지입니다.')
            store.execute('INSERT OR REPLACE INTO desk_guides VALUES(?,?)',(pid,guide))
        if body.get('files'):
            docs,images=attachments(body['files']);
            if any(not d['text'].strip() for d in docs):raise ValueError('프로젝트 공용 자료는 텍스트가 있는 문서를 선택하세요. 사진은 대화에 첨부하세요.')
            with store.connect(True) as c:
                if c.execute('SELECT count(*) FROM desk_docs WHERE project=?',(pid,)).fetchone()[0]+len(docs)>8:raise ValueError('프로젝트마다 공용 문서 8개까지입니다.')
                for d in docs:c.execute('INSERT INTO desk_docs VALUES(?,?,?)',(pid,d['name'],d['text']))
        return {'ok':True}
    @app.get('/api/study-workspace/projects/{pid}/context')
    def get_context(pid:str):return {'guide':(store.one('SELECT guide FROM desk_guides WHERE project=?',(pid,)) or {}).get('guide',''),'docs':store.all('SELECT name FROM desk_docs WHERE project=? ORDER BY rowid',(pid,))}
    @app.get('/api/study-workspace/projects/{pid}/library')
    def library(pid:str,source:str,thread:str='',q:str=''):
        if len(q)>100:raise ValueError('검색어는 100자까지입니다.')
        if source=='project':
            rows=store.all("""SELECT name,body FROM desk_docs WHERE project=? ORDER BY rowid DESC""",(pid,))
            matches=[]
            for row in rows:
                start=row['body'].lower().find(q.lower())
                if start<0 and q.lower() not in row['name'].lower():continue
                offset=max(0,start-100)
                matches.append({'name':row['name'],'text':row['body'][offset:offset+800]})
            return matches
        if source!='thread' or not thread:raise ValueError('검색할 대화를 선택하세요.')
        return store.all("""WITH originals AS (
            SELECT f.name,f.turn,row_number() OVER(PARTITION BY f.turn ORDER BY f.id)-1 slot
            FROM desk_turns t JOIN desk_originals f ON f.turn=t.rowid
            WHERE t.project=? AND t.thread=?)
            SELECT name,turn,slot FROM originals WHERE instr(lower(name),lower(?))
            ORDER BY turn DESC,slot LIMIT 100""",(pid,thread,q))
    @app.get('/api/study-workspace/groups')
    def groups():return {'spaces':store.all('SELECT * FROM desk_spaces ORDER BY rowid'),'projects':store.all('SELECT * FROM desk_projects ORDER BY rowid')}
    @app.post('/api/study-workspace/groups')
    def create(body:dict):
        name=body.get('name');kind=body.get('kind');key=uuid4().hex
        if not isinstance(name,str) or not 1<=len(name.strip())<=60:raise ValueError('이름은 1~60자로 입력하세요.')
        with store.connect(True) as c:
            if kind=='space':
                c.execute('INSERT INTO desk_spaces VALUES(?,?)',(key,name.strip()));c.execute('INSERT INTO desk_projects VALUES(?,?,?)',(uuid4().hex,key,'일반'))
            elif kind=='project' and c.execute('SELECT 1 FROM desk_spaces WHERE id=?',(body.get('space'),)).fetchone():c.execute('INSERT INTO desk_projects VALUES(?,?,?)',(key,body['space'],name.strip()))
            else:raise ValueError('스페이스를 확인하세요.')
        return {'id':key}
    with store.connect(True) as c:c.execute('CREATE TABLE IF NOT EXISTS desk_refs(turn_id INTEGER PRIMARY KEY,refs TEXT NOT NULL)')
    @app.post('/api/study-workspace/projects/{pid}/fork')
    def fork(pid:str,body:dict):
        import re
        tid=body.get('thread');cut=body.get('turn_id')
        if not isinstance(tid,str) or type(cut) is not int:raise ValueError('분기할 답변을 선택하세요.')
        with store.connect(True) as c:
            anchor=c.execute('SELECT question FROM desk_turns WHERE project=? AND thread=? AND rowid=?',(pid,tid,cut)).fetchone()
            if not anchor:raise ValueError('이 대화에 속한 답변이 아니에요.')
            folder=re.match(r'^ws-[0-9a-f]{16}-',tid);new=(folder.group() if folder else '')+uuid4().hex
            c.execute('INSERT INTO desk_thread_course SELECT project,?,course FROM desk_thread_course WHERE project=? AND thread=?',(new,pid,tid))
            for orig,q,a in c.execute('SELECT rowid,question,answer FROM desk_turns WHERE project=? AND thread=? AND rowid<=? ORDER BY rowid',(pid,tid,cut)).fetchall():
                rid=c.execute('INSERT INTO desk_turns VALUES(?,?,?,?)',(pid,new,q,a)).lastrowid
                c.execute("INSERT INTO desk_original_links(turn,file) SELECT ?,id FROM desk_originals WHERE turn=? ORDER BY id",(rid,orig))
                c.execute("INSERT INTO desk_refs VALUES(?,COALESCE((SELECT refs FROM desk_refs WHERE turn_id=?),'[]'))",(rid,orig))
                c.execute('INSERT INTO desk_trace SELECT ?,data FROM desk_trace WHERE turn=?',(rid,orig))
            title='분기 · '+anchor[0].strip().replace('\n',' ')[:55];c.execute('INSERT INTO desk_thread_meta(project,thread,title) VALUES(?,?,?)',(pid,new,title))
        return {'thread':new}
    store.execute('CREATE INDEX IF NOT EXISTS desk_turn_owner ON desk_turns(project,thread)')
    @app.get('/api/study-workspace/projects/{pid}/threads')
    def thread_list(pid:str,q:str=''):
        if q:
            return [r['thread'] for r in store.all("""SELECT DISTINCT thread FROM desk_turns
                WHERE project=? AND (instr(lower(question),lower(?)) OR instr(lower(answer),lower(?)))""",(pid,q,q))]
        threads=store.all("""WITH bounds AS (SELECT thread,min(rowid) first,max(rowid) last FROM desk_turns t
            WHERE project=? AND NOT EXISTS(SELECT 1 FROM desk_archive a WHERE a.project=t.project AND a.thread=t.thread)
            GROUP BY thread)
            SELECT b.thread,b.last turn_id,substr(f.question,1,60) question,substr(l.answer,1,100) preview,
            c.course,json_extract(d.data,'$.timing.end') ended FROM bounds b
            JOIN desk_turns f ON f.rowid=b.first JOIN desk_turns l ON l.rowid=b.last
            LEFT JOIN desk_thread_course c ON c.project=l.project AND c.thread=l.thread
            LEFT JOIN desk_trace d ON d.turn=l.rowid ORDER BY b.last""",(pid,))

        known={row['thread'] for row in threads}
        for row in store.all("""SELECT l.thread,l.question FROM desk_run_labels l JOIN desk_runs r ON r.id=l.run
            WHERE l.project=? AND r.state IN ('running','queued','waiting','failed','unknown','stopped')
            AND NOT EXISTS(SELECT 1 FROM desk_archive a WHERE a.project=l.project AND a.thread=l.thread) ORDER BY r.rowid""",(pid,)):
            if row['thread'] not in known:
                threads.append(dict(row,turn_id=0,preview='',course=None,ended=None))
                known.add(row['thread'])
        return threads

    @app.get('/api/study-workspace/projects/{pid}/turns')
    def turns(pid:str,thread:str|None=None,before:int|None=None,limit:int|None=None):
        import json
        from .workspace_originals import NAMES_SQL, metadata
        sql='SELECT '+NAMES_SQL+' AS original_names,(SELECT data FROM desk_trace WHERE turn=t.rowid) AS trace,t.rowid AS turn_id,t.thread,t.question,t.answer,r.refs,(SELECT course FROM desk_thread_course WHERE project=t.project AND thread=t.thread) AS course FROM desk_turns t LEFT JOIN desk_refs r ON r.turn_id=t.rowid WHERE t.project=? AND NOT EXISTS (SELECT 1 FROM desk_archive a WHERE a.project=t.project AND a.thread=t.thread) '
        args=[pid]
        if thread is not None:
            sql+=' AND t.thread=?';args.append(thread)
        if before is not None:
            sql+=' AND t.rowid<?';args.append(before)
        if limit is None:
            rows=store.all(sql+' ORDER BY t.rowid',args)
        else:
            rows=store.all(sql+' ORDER BY t.rowid DESC LIMIT ?',args+[max(1,min(limit,100))])[::-1]
        return [dict(r,originals=metadata(json.loads(r.pop('original_names'))),trace=json.loads(r['trace'] or '{}'),refs=json.loads(r['refs'] or '[]')) for r in rows]

def attachments(files,*,workbench=False):
    if not isinstance(files,list) or len(files)>12:raise ValueError('한 번에 파일 12개까지 첨부하세요.')
    docs=[];imgs=[];size=0
    with tempfile.TemporaryDirectory() as tmp:
        for f in files:
            name=str(f.get('name',''))[:200];data=f.get('data','');ext=Path(name).suffix.lower()
            if (ext not in ALLOWED and not (workbench and ext=='.xlsx')) or len(data)>((20*1024*1024+2)//3)*4:raise ValueError('지원 형식과 파일 크기를 확인하세요.')
            raw=base64.b64decode(data,validate=True);size+=len(raw)
            if size>40*1024*1024:raise ValueError('첨부 용량은 합계 40MB까지입니다.')
            if workbench and ext=='.xlsx':
                docs.append({'name':name,'text':'엑셀 원본 첨부. 셀 값은 준비된 작업공간에서 확인해야 합니다.'});continue
            path=Path(tmp)/'upload';path.write_bytes(raw);_,text,images,_=parse(path,name);imgs.extend(images);docs.append({'name':name,'text':text[:12000]})
            if len(imgs)>32:raise ValueError('이미지와 PDF 페이지를 합쳐 32장까지입니다.')
    return docs,imgs
