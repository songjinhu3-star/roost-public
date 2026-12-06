import base64
import json
from collections import deque
from concurrent.futures import Future
from contextlib import contextmanager
import threading
import uuid
from fastapi import HTTPException
from .ai_chat import ChatInterrupted

def validated_files(files):
    if not isinstance(files,list) or len(files)>12:
        raise ValueError('첨부는 최대 12개입니다.')
    result=[]
    size=0
    for f in files:
        if not isinstance(f,dict) or not isinstance(f.get('name'),str) or not isinstance(f.get('data'),str):
            raise ValueError('첨부 형식을 확인하세요.')
        data=f['data']
        if len(data)>((20*1024*1024+2)//3)*4:
            raise ValueError('파일당 최대 20MB입니다.')
        raw=base64.b64decode(data,validate=True)
        size+=len(raw)
        if len(raw)>20*1024*1024 or size>40*1024*1024:
            raise ValueError('첨부 용량을 확인하세요.')
        result.append((f['name'][:200],raw))
    return result


def install(app,store,ask,activity):
    lock = threading.RLock()
    live = {}
    active_chats = set()

    queue = deque()
    workers = 0
    changed = threading.Condition(lock)
    deleting = set()
    stops = {}
    pending_callbacks = {}

    def enqueue(callback):
        nonlocal workers
        def drain():
            nonlocal workers
            while True:
                with lock:
                    if not queue:
                        workers -= 1
                        return
                    next_job = queue.popleft()
                    pending_callbacks.pop(next_job,None)
                next_job()
        queue.append(callback)
        if workers < 2:
            workers += 1
            try:
                threading.Thread(target=drain, daemon=True, name="agent-runner").start()
            except Exception:
                workers -= 1
                queue.remove(callback)
                pending_callbacks.pop(callback,None)
                raise

    def reserve(body):
        project = body.get('project', 'default')
        thread = body.get('thread', 'general')
        if not isinstance(project, str) or not isinstance(thread, str):
            raise HTTPException(400, '프로젝트와 대화를 확인하세요.')
        if thread in deleting or (thread.startswith('bot-') and thread != 'bot-chief' and not store.one(
                "SELECT 1 FROM personal_apps WHERE kind='bot' AND id=?", (thread[4:],))):
            raise HTTPException(404, '삭제된 봇입니다.')
        chat = (project, thread)
        if chat in active_chats:
            raise HTTPException(409, '이 대화에서 이미 답변을 작성 중이에요.')
        active_chats.add(chat)
        return chat

    def release(chat):
        stops.pop(chat, None)
        active_chats.discard(chat)
        changed.notify_all()
        if chat[1] not in deleting:
            dispatch_next(chat)

    @contextmanager
    def deleting_bot(thread):
        with changed:
            deleting.add(thread)
            try:
                for (_, tid), event in stops.items():
                    if tid == thread:
                        event.set()
                for job, chat in list(pending_callbacks.items()):
                    if chat[1] == thread:
                        queue.remove(job)
                        pending_callbacks.pop(job)
                        job()
                changed.wait_for(lambda: all(tid != thread for _, tid in active_chats))
                yield
            finally:
                deleting.discard(thread)
    app.state.deleting_bot = deleting_bot

    @app.post('/api/study-workspace/ask')
    def ask_now(body: dict):
        result = Future()
        event = threading.Event()
        def work():
            try:
                if event.is_set():
                    raise HTTPException(409,"요청이 취소됐어요.")
                result.set_result(ask(body, event))
            except Exception as exc:
                result.set_exception(exc)
            finally:
                with lock:
                    release(chat)
        with lock:
            if store.one("SELECT 1 FROM desk_runs r JOIN desk_run_labels l ON l.run=r.id WHERE l.project=? AND l.thread=? AND r.state='waiting'", (body.get('project','default'), body.get('thread','general'))):
                raise HTTPException(409, '이 대화에서 사용자 응답을 기다리고 있어요.')
            chat = reserve(body)
            stops[chat] = event
            try:
                pending_callbacks[work] = chat
                enqueue(work)
            except Exception:
                release(chat)
                raise
        return result.result()
    with store.connect(True) as c:
        c.execute("CREATE TABLE IF NOT EXISTS desk_pending_artifact(run TEXT PRIMARY KEY,id TEXT,name TEXT,raw BLOB,record TEXT,workbook TEXT)")
        c.execute("CREATE TABLE IF NOT EXISTS desk_job_receipts(run TEXT,signature TEXT,receipt TEXT,result TEXT,PRIMARY KEY(run,signature))")
        c.execute("""CREATE TABLE IF NOT EXISTS desk_panel_requests(
            run TEXT, sequence INTEGER, panel TEXT NOT NULL, url TEXT NOT NULL,
            PRIMARY KEY(run,sequence))""")
        c.execute('CREATE TABLE IF NOT EXISTS desk_trace(turn INTEGER PRIMARY KEY,data TEXT NOT NULL)')
        c.execute('CREATE TRIGGER IF NOT EXISTS desk_trace_deleted AFTER DELETE ON desk_turns BEGIN DELETE FROM desk_trace WHERE turn=OLD.rowid; END')
        c.execute('CREATE TABLE IF NOT EXISTS desk_browser_open(run TEXT PRIMARY KEY,url TEXT NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS desk_runs(id TEXT PRIMARY KEY,state TEXT NOT NULL,turn_id INTEGER,error TEXT NOT NULL)')
        c.execute("CREATE TABLE IF NOT EXISTS desk_run_files(run TEXT,slot INTEGER,name TEXT,raw BLOB,PRIMARY KEY(run,slot))")
        c.execute("CREATE TRIGGER IF NOT EXISTS desk_run_deleted AFTER DELETE ON desk_turns BEGIN UPDATE desk_runs SET turn_id=NULL WHERE turn_id=OLD.rowid; END")
        c.execute("CREATE TABLE IF NOT EXISTS desk_run_progress(seq INTEGER PRIMARY KEY,run TEXT NOT NULL,stage TEXT NOT NULL)")
        c.execute("CREATE TABLE IF NOT EXISTS desk_run_checkpoint(run TEXT PRIMARY KEY,note TEXT NOT NULL)")
        c.execute("CREATE INDEX IF NOT EXISTS desk_run_progress_run ON desk_run_progress(run,seq)")
        c.execute("CREATE TABLE IF NOT EXISTS desk_revision_sources(run TEXT PRIMARY KEY, artifact TEXT NOT NULL)")
        c.execute("CREATE TABLE IF NOT EXISTS desk_questions(run TEXT, seq INTEGER, question TEXT, answer TEXT, PRIMARY KEY(run,seq))")
        c.execute('CREATE TABLE IF NOT EXISTS desk_pending(run TEXT PRIMARY KEY, body TEXT NOT NULL)')
        c.execute("CREATE TRIGGER IF NOT EXISTS run_files_cleanup AFTER DELETE ON desk_pending BEGIN DELETE FROM desk_run_files WHERE run=OLD.run; END")
        c.execute("DROP TRIGGER IF EXISTS desk_pending_finished")
        c.execute("""CREATE TRIGGER desk_pending_finished AFTER UPDATE OF state ON desk_runs
                     WHEN NEW.state NOT IN ('running','queued','waiting') BEGIN DELETE FROM desk_pending WHERE run=NEW.id; END""")
        c.execute("""CREATE TABLE IF NOT EXISTS desk_run_labels(run TEXT PRIMARY KEY, project TEXT NOT NULL,
                  thread TEXT NOT NULL, question TEXT NOT NULL, course TEXT)""")
        c.execute("CREATE TRIGGER IF NOT EXISTS desk_checkpoint_cleanup AFTER DELETE ON desk_run_labels BEGIN DELETE FROM desk_run_checkpoint WHERE run=OLD.run; END")
        c.execute("CREATE TRIGGER IF NOT EXISTS desk_progress_cleanup AFTER DELETE ON desk_run_labels BEGIN DELETE FROM desk_run_progress WHERE run=OLD.run; END")
        c.execute("CREATE TRIGGER IF NOT EXISTS desk_revision_cleanup AFTER DELETE ON desk_run_labels BEGIN DELETE FROM desk_revision_sources WHERE run=OLD.run; END")
        c.execute("CREATE TRIGGER IF NOT EXISTS desk_questions_cleanup AFTER DELETE ON desk_run_labels BEGIN DELETE FROM desk_questions WHERE run=OLD.run; END")
        c.execute("""INSERT OR IGNORE INTO desk_run_labels(run,project,thread,question)
            SELECT run,coalesce(json_extract(body,'$.project'),'default'),coalesce(json_extract(body,'$.thread'),'general'),
                   substr(coalesce(json_extract(body,'$.question'),''),1,180) FROM desk_pending""")
        c.execute("DROP TRIGGER IF EXISTS desk_pending_outputs_finished")
        c.execute("""CREATE TRIGGER IF NOT EXISTS desk_pending_outputs_finished AFTER UPDATE OF state ON desk_runs
                     WHEN NEW.state='done' BEGIN DELETE FROM desk_pending_artifact WHERE run=NEW.id;
                     DELETE FROM desk_job_receipts WHERE run=NEW.id; END""")
    @app.get('/api/study-workspace/projects/{project}/runs')
    def list_runs(project:str):
        labels = 'desk_course_labels' if getattr(store,'classroom_client',None) else '(SELECT id,name FROM courses WHERE deleted=0)'
        rows = store.all(f"""SELECT r.id,r.state,r.error,l.thread,r.turn_id,coalesce(t.question,l.question) AS question,
            c.name AS course,coalesce(a.name,p.name) AS filename,a.id AS artifact
            FROM desk_runs r LEFT JOIN desk_turns t ON t.rowid=r.turn_id
            LEFT JOIN desk_run_labels l ON l.run=r.id
            LEFT JOIN {labels} c ON c.id=l.course
            LEFT JOIN desk_artifacts a ON a.turn=t.rowid
            LEFT JOIN desk_pending_artifact p ON p.run=r.id AND r.state!='running'
            WHERE coalesce(t.project,l.project)=? AND (r.state!='done' OR t.rowid IS NOT NULL)
            ORDER BY (r.state='running') DESC,r.rowid DESC LIMIT 60""",(project,))
        return [dict(row,stage=activity.get(row['id'],'')) for row in rows]

    @app.get('/api/study-workspace/projects/{project}/workflow')
    def workflow(project:str,thread:str='',q:str=''):
        query="""SELECT r.id,r.state,r.turn_id,r.error,l.thread,l.question,a.id artifact,
            coalesce(a.name,p.name) filename,src.artifact source,srcfile.name source_name,
            (SELECT stage FROM desk_run_progress WHERE run=r.id ORDER BY seq DESC LIMIT 1) last_stage,
            (SELECT question FROM desk_questions WHERE run=r.id AND answer IS NULL ORDER BY seq DESC LIMIT 1) pending_question,
            (SELECT max(seq) FROM desk_questions WHERE run=r.id) seq,
            (SELECT note FROM desk_run_checkpoint WHERE run=r.id AND ?!='') checkpoint
            FROM desk_runs r JOIN desk_run_labels l ON l.run=r.id
            LEFT JOIN desk_turns t ON t.rowid=r.turn_id LEFT JOIN desk_artifacts a ON a.turn=t.rowid
            LEFT JOIN desk_pending_artifact p ON p.run=r.id
            LEFT JOIN desk_revision_sources src ON src.run=r.id LEFT JOIN desk_artifacts srcfile ON srcfile.id=src.artifact
            WHERE l.project=? AND (r.state!='done' OR t.rowid IS NOT NULL)"""
        args=[thread,project]
        if thread:
            query+=' AND l.thread=?'
            args.append(thread)
        if q:
            query+=" AND instr(lower(coalesce(t.question,l.question,'') || ' ' || coalesce(t.answer,'') || ' ' || coalesce(a.name,p.name,'') || ' ' || coalesce((SELECT name FROM personal_bots WHERE project=l.project AND thread=l.thread),'')),lower(?))"
            args.append(q[:300])
        rows=store.all(query+" ORDER BY (r.state='waiting') DESC,(r.state='running') DESC,(r.state='queued') DESC,r.rowid DESC LIMIT 80",args)
        assignments={}
        if thread and rows:
            ids=[r['id'] for r in rows]
            placeholders=','.join('?' for _ in ids)
            for item in store.all(f"SELECT run,name,state,task,substr(reply,1,2400) reply FROM bot_assignments WHERE run IN ({placeholders}) ORDER BY rowid",ids):
                assignments.setdefault(item.pop('run'),[]).append(item)
        for row in rows:
            row['stage']=activity.get(row['id'],'')
            row['assignments']=assignments.get(row['id'],[])
        return rows

    @app.get('/api/study-workspace/runs/{key}/draft')
    def download_draft(key:str):
        from urllib.parse import quote
        from fastapi.responses import Response
        row=store.one("""SELECT name,raw FROM desk_pending_artifact JOIN desk_runs ON desk_runs.id=run
                          WHERE run=? AND state IN ('stopped','failed','unknown')""",(key,))
        if not row: raise HTTPException(404,'저장된 중간 파일이 없어요.')
        return Response(row['raw'],media_type='application/octet-stream',
                        headers={'Content-Disposition':"attachment; filename*=UTF-8''"+quote(row['name'],safe=''),
                                 'Cache-Control':'private, no-store'})
    @app.get('/api/study-workspace/runs/{key}')
    def state(key:str):
        r=store.one('SELECT state,turn_id,error FROM desk_runs WHERE id=?',(key,))
        if not r:raise HTTPException(404,'요청 없음')
        out={'state':r['state'],'stage':activity.get(key,''),'error':r['error']}
        out['questions']=store.all("SELECT seq,question,answer FROM desk_questions WHERE run=? ORDER BY seq",(key,))
        out['assignments']=store.all("SELECT name,state,task,reply FROM bot_assignments WHERE run=? ORDER BY rowid",(key,))
        out['panels']=store.all('SELECT sequence,panel,url FROM desk_panel_requests WHERE run=? ORDER BY sequence',(key,))
        if r['state']=='done':
            from .workspace_originals import NAMES_SQL, metadata
            t=store.one('SELECT '+NAMES_SQL+' AS original_names,t.answer,r.refs,(SELECT data FROM desk_trace WHERE turn=t.rowid) AS trace FROM desk_turns t JOIN desk_refs r ON r.turn_id=t.rowid WHERE t.rowid=?',(r['turn_id'],))
            nav=store.one('SELECT url FROM desk_browser_open WHERE run=?',(key,))
            if t:
                browser=next((p for p in reversed(out['panels']) if p['panel']=='browser' and p['url']),None)
                if browser or nav:out['browser_url']=(browser or nav)['url']
            if t:out.update(originals=metadata(json.loads(t['original_names'])),trace=json.loads(t['trace'] or '{}'),turn_id=r['turn_id'],answer=t['answer'],refs=json.loads(t['refs']))
            else:out.update(state='failed',error='저장된 대화가 삭제됐어요.')
        return out
    @app.post('/api/study-workspace/runs/{key}/stop')
    def stop(key:str):
        with lock:
            if key not in live:
                owner=store.one("SELECT project,thread FROM desk_run_labels WHERE run=?",(key,))
                store.execute("UPDATE desk_runs SET state='stopped' WHERE id=? AND state IN ('queued','waiting')",(key,))
                if owner:dispatch_next((owner['project'],owner['thread']))
            if key in live:
                event=live[key]
                event.set()
                for job,chat in list(pending_callbacks.items()):
                    if stops.get(chat) is event:
                        queue.remove(job)
                        pending_callbacks.pop(job)
                        job()
                        break
                store.execute("UPDATE desk_runs SET state='stopped' WHERE id=? AND state='running'", (key,))
            return state(key)
    @app.post('/api/study-workspace/runs/{key}')
    def start(key: str, body: dict):
        try:
            uuid.UUID(key)
        except ValueError:
            raise HTTPException(400, '잘못된 요청 번호') from None
        with lock:
            if store.one('SELECT 1 FROM desk_runs WHERE id=?', (key,)):
                return state(key)
            interrupt=body.get('interrupt_run')
            if interrupt and interrupt in live:
                prior=store.one("SELECT p.body,l.project,l.thread FROM desk_pending p JOIN desk_run_labels l ON l.run=p.run WHERE p.run=?",(interrupt,))
                if not prior or (prior['project'],prior['thread'])!=(body.get('project','default'),body.get('thread','general')):raise ValueError('같은 대화의 실행을 선택하세요.')
                previous=json.loads(prior['body'])
                joined=previous.get('question','')+'\n\n추가 요청: '+body.get('question','')
                originals=[dict(name=f['name'],data=base64.b64encode(f['raw']).decode('ascii')) for f in store.all('SELECT name,raw FROM desk_run_files WHERE run=? ORDER BY slot',(interrupt,))]
                if len(joined)<=3000 and len(originals)+len(body.get('files',[]))<=12:
                    receipt=launch(key,dict(body,question=joined,files=originals+body.get('files',[])),False)
                    stop(interrupt)
                    return receipt
            return launch(key, body, restoring=False)

    def dispatch_next(chat):
        if chat in active_chats or chat[1] in deleting:return
        row=store.one("""SELECT r.id,r.state,p.body FROM desk_runs r JOIN desk_pending p ON p.run=r.id
            JOIN desk_run_labels l ON l.run=r.id WHERE l.project=? AND l.thread=?
            AND r.state IN ('waiting','queued') ORDER BY (r.state='waiting') DESC,r.rowid LIMIT 1""",chat)
        if row and row['state']=='queued':
            store.execute("UPDATE desk_runs SET state='running' WHERE id=?",(row['id'],))
            launch(row['id'],json.loads(row['body']),True, replay=False)

    @app.post('/api/study-workspace/runs/{key}/reply')
    def reply(key:str,body:dict):
        answer=body.get('answer')
        if not isinstance(answer,str) or not 0<len(answer.strip())<=3000:raise ValueError('답변을 확인하세요.')
        with lock:
            if key in live:raise HTTPException(409,'작업 상태를 갱신 중이에요.')
            with store.connect(True) as db:
                pending=db.execute("SELECT body FROM desk_pending JOIN desk_runs ON id=run WHERE id=? AND state='waiting'",(key,)).fetchone()
                if not pending or not db.execute("UPDATE desk_questions SET answer=? WHERE run=? AND seq=? AND answer IS NULL",(answer.strip(),key,body.get('seq'))).rowcount:raise HTTPException(409,'이미 처리한 질문이에요.')
                db.execute("UPDATE desk_runs SET state='running' WHERE id=?",(key,))
            return launch(key,json.loads(pending[0]),True)

    def launch(key, body, restoring, replay=True):
        chat=(body.get('project','default'),body.get('thread','general'))
        if not all(isinstance(v,str) for v in chat):raise ValueError('대화를 확인하세요.')
        waiting=store.one("SELECT 1 FROM desk_runs r JOIN desk_run_labels l ON l.run=r.id WHERE l.project=? AND l.thread=? AND r.state='waiting'",chat)
        delayed=not restoring and (chat in active_chats or bool(waiting))
        if delayed:
            if not body.get('enqueue') or chat[1] in deleting:raise HTTPException(409,'이전 작업을 기다리고 있어요.')
            if store.one("SELECT count(*) n FROM desk_run_labels l JOIN desk_runs r ON r.id=l.run WHERE l.project=? AND l.thread=? AND r.state='queued'",chat)['n']>=4:
                raise HTTPException(429,'대기 질문은 최대 4개입니다.')
        else:reserve(body)
        event = threading.Event()
        if not delayed:stops[chat] = event

        def work():
            try:
                if event.is_set():
                    raise ChatInterrupted()
                request = dict(body)
                files = store.all('SELECT name,raw FROM desk_run_files WHERE run=? ORDER BY slot',(key,)) if body.get('_stored_files') else []
                if files:
                    request['files'] = [dict(name=f['name'], data=base64.b64encode(f['raw']).decode('ascii')) for f in files]
                activity[key]="실행 중"
                ask(request, event, key)
            except Exception as exc:
                cancelled = event.is_set()
                result = 'stopped' if cancelled else 'unknown' if isinstance(exc, ChatInterrupted) else 'failed'
                message = ('중지했어요.' if cancelled else str(exc)[:300]
                           if isinstance(exc, ValueError) else '답변을 완료하지 못했어요.')
                store.execute("UPDATE desk_runs SET state=?,error=? WHERE id=? AND state='running'",
                              (result, message, key))
            finally:
                with lock:
                    live.pop(key, None)
                    activity.pop(key,None)
                    release(chat)

        inserted = False
        try:
            if not restoring:
                files = validated_files(body.get('files', []))
                fields=('project','thread','question','course','model','effort','material_course','use_materials','source_artifact')
                web = body.get('web_context')
                body={k:body[k] for k in fields if k in body}
                body['_context_version']=2
                if isinstance(web,dict) and isinstance(web.get('id'),str) and len(web['id']) == 36:
                    body['web_context'] = dict(id=web['id'], host=str(web.get('host',''))[:255],
                                               back=web.get('back') is True, forward=web.get('forward') is True)
                if files:
                    body['_stored_files'] = True
                with store.connect(True) as db:
                    if body.get('source_artifact'):
                        source=db.execute("SELECT a.name FROM desk_artifacts a JOIN desk_turns t ON t.rowid=a.turn WHERE a.id=? AND t.project=? AND t.thread=?",(body['source_artifact'],*chat)).fetchone()
                        if not source:raise ValueError('이 대화의 원본 파일을 선택하세요.')
                        db.execute("INSERT INTO desk_revision_sources VALUES(?,?)",(key,body['source_artifact']))
                    db.executemany("INSERT INTO desk_run_files VALUES(?,?,?,?)",[(key,i,name,raw) for i,(name,raw) in enumerate(files)])
                    db.execute("INSERT INTO desk_runs VALUES(?,?,NULL,'')", (key,'queued' if delayed else 'running'))
                    db.execute('INSERT INTO desk_run_labels VALUES(?,?,?,?,?)',
                               (key,*chat,str(body.get('question',''))[:180],body.get('material_course') or (body.get('course') if body.get('use_materials') else None)))
                    db.execute('INSERT INTO desk_pending VALUES(?,?)',(key,json.dumps(body,ensure_ascii=False)))
            else:
                body = dict(body, _restored=replay)
            if delayed:return {'state':'queued'}
            inserted = True
            live[key] = event
            pending_callbacks[work] = chat
            activity[key] = "실행 대기 중"
            enqueue(work)
        except Exception:
            live.pop(key, None)
            if not delayed:release(chat)
            activity.pop(key,None)
            if inserted:
                store.execute("UPDATE desk_runs SET state='failed',error=? WHERE id=? AND state='running'",
                              ('답변을 시작하지 못했어요.', key))
            raise
        return {'state': 'running'}

    def resume():
        with lock:
            store.execute("UPDATE desk_runs SET state='unknown' WHERE state='running' AND id NOT IN (SELECT run FROM desk_pending)", ())
            for row in store.all("SELECT id,body FROM desk_runs JOIN desk_pending ON run=id WHERE state='running' ORDER BY desk_runs.rowid"):
                try:
                    launch(row['id'], json.loads(row['body']), restoring=True)
                except (ValueError,HTTPException) as exc:
                    store.execute("UPDATE desk_runs SET state='failed',error=? WHERE id=? AND state='running'",
                                  (str(exc)[:300],row['id']))
            for row in store.all("SELECT DISTINCT project,thread FROM desk_run_labels JOIN desk_runs ON id=run WHERE state='queued'"):
                dispatch_next((row['project'],row['thread']))
    app.state.resume_agent_runs = resume
    app.state.start_bot_run = start
