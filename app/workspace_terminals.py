"""Loopback-only UI for terminals owned by detached Windows workers."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

from fastapi import HTTPException, Request
from .work_folders import ROOT


def install(app, store):
    import json
    from uuid import UUID
    store.execute("""CREATE TABLE IF NOT EXISTS remote_terminal_tabs(
        project TEXT,id TEXT,task TEXT,body TEXT,closed INTEGER DEFAULT 0,PRIMARY KEY(project,id))""")
    route='/api/remote-terminal-tabs/{project}'
    @app.get(route)
    def remote_tabs(project:str):
        return [json.loads(row['body']) for row in store.all(
            'SELECT body FROM remote_terminal_tabs WHERE project=? AND closed=0 ORDER BY rowid',(project,))]

    @app.post(route+'/title')
    def title_remote_task(project:str,body:dict):
        task,title=body.get('task'),body.get('title')
        if not isinstance(task,str) or not isinstance(title,str) or not 1<=len(title.strip())<=160:
            raise ValueError('작업 이름을 확인하세요.')
        with store.connect(True) as db:
            updated=db.execute("UPDATE remote_terminal_tabs SET body=json_set(body,'$.title',?) WHERE project=? AND task=? AND closed=0",(title.strip(),project,task))
            if not updated.rowcount:raise HTTPException(404)
        return {'ok':True}

    @app.post(route)
    def save_remote_tab(project:str,body:dict):
        key=body.get('id')
        if not isinstance(key,str) or str(UUID(key))!=key or not store.one('SELECT 1 FROM desk_projects WHERE id=?',(project,)):
            raise ValueError('터미널 정보를 확인하세요.')
        with store.connect(True) as db:
            old=db.execute('SELECT closed,body FROM remote_terminal_tabs WHERE project=? AND id=?',(project,key)).fetchone()
            if old and old['closed']:
                return None
            if body.get('closed') is True:
                db.execute("INSERT INTO remote_terminal_tabs VALUES(?,?,'','{}',1) ON CONFLICT(project,id) DO UPDATE SET closed=1,body='{}'",(project,key))
                return None
            if old:
                row=json.loads(old['body'])
                if body.get('ready') is True:row['ready']=True
            else:
                task=body.get('task') or key
                folder=body.get('folder','')
                if not isinstance(task,str) or len(task)>120 or not isinstance(folder,str) or len(folder)>120:
                    raise ValueError('작업 폴더를 확인하세요.')
                rel=''
                if folder:
                    entry=db.execute("SELECT rel FROM desk_host_folder WHERE project=? AND id=?",(project,folder)).fetchone()
                    if not entry or entry[0].startswith('@device/'):raise ValueError('등록된 작업 폴더를 선택하세요.')
                    rel=entry[0]
                number,tab=db.execute("""SELECT MAX(CASE WHEN task=? THEN json_extract(body,'$.number') END),
                    MAX(CASE WHEN task=? THEN json_extract(body,'$.tab') END) FROM remote_terminal_tabs WHERE project=?""",(task,task,project)).fetchone()
                if number is None:
                    number=db.execute("SELECT COALESCE(MAX(json_extract(body,'$.number')),0)+1 FROM remote_terminal_tabs WHERE project=?",(project,)).fetchone()[0]
                row=dict(id=key,project=project,folder=folder,rel=rel,cwd=str(ROOT/rel),task=task,number=number,tab=(tab or 0)+1,
                         created=int(time.time()*1000),state='running',ready=body.get('ready') is True)
                sibling=db.execute("SELECT json_extract(body,'$.title') FROM remote_terminal_tabs WHERE project=? AND task=? AND closed=0 LIMIT 1",(project,task)).fetchone()
                if sibling and sibling[0]:row['title']=sibling[0]
                elif isinstance(body.get('title'),str):row['title']=body['title'][:160]
            db.execute('INSERT INTO remote_terminal_tabs VALUES(?,?,?,?,0) ON CONFLICT(project,id) DO UPDATE SET body=excluded.body',(project,key,row['task'],json.dumps(row)))
            return row

    database = store.root / 'workspace-terminals.sqlite3'
    with closing(sqlite3.connect(database)) as db:
        db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS sessions(id INTEGER PRIMARY KEY AUTOINCREMENT,project TEXT,folder TEXT,cwd TEXT,state TEXT,heartbeat REAL);
        CREATE TABLE IF NOT EXISTS inbox(seq INTEGER PRIMARY KEY,session INTEGER,kind TEXT,data TEXT);
        CREATE TABLE IF NOT EXISTS output(seq INTEGER PRIMARY KEY AUTOINCREMENT,session INTEGER,data TEXT);
        CREATE INDEX IF NOT EXISTS terminal_output ON output(session,seq);
        """)

        with db:
            columns = {r[1] for r in db.execute("PRAGMA table_info(sessions)")}
            if "task" not in columns:
                db.execute("ALTER TABLE sessions ADD COLUMN task INTEGER")
                db.execute("ALTER TABLE sessions ADD COLUMN tab INTEGER DEFAULT 1")

    def local(request):
        if (request.url.hostname not in ('localhost','127.0.0.1') or not request.client
                or request.client.host not in ('127.0.0.1','::1')
                or any(key in request.headers for key in ('forwarded','x-forwarded-host','x-forwarded-for','tailscale-user-login'))
                or request.headers.get('x-notes-client') != 'local'):
            raise HTTPException(403, '이 PC에서 열 수 있어요.')

    def connect():
        db = sqlite3.connect(database, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def session_row(db, key):
        row = db.execute('SELECT * FROM sessions WHERE id=?',(key,)).fetchone()
        if not row:
            raise HTTPException(404)
        return row

    def info(row):
        state = row['state']
        if state != 'ended' and row['heartbeat'] < time.time()-30:
            state = 'offline'
        return dict(id=row['id'],task=row['task'] or row['id'],tab=row['tab'],folder=row['folder'],cwd=row['cwd'],state=state)

    base='/api/workspace-terminals'

    @app.get(base)
    def listing(request:Request,project:str):
        local(request)
        with closing(connect()) as db:
            return [info(r) for r in db.execute('SELECT * FROM sessions WHERE project=? ORDER BY id',(project,))]

    @app.post(base)
    def create(request:Request,body:dict):
        local(request)
        project, folder = body.get('project'), body.get('folder','')
        if not isinstance(project,str) or not isinstance(folder,str) or not store.one('SELECT id FROM desk_projects WHERE id=?',(project,)):
            raise ValueError('작업 폴더를 확인하세요.')
        path = ROOT
        if folder:
            row=store.one('SELECT rel FROM desk_host_folder WHERE id=? AND project=?',(folder,project))
            if not row or row['rel'].startswith('@device/'):
                raise ValueError('이 PC에 등록된 작업 폴더를 선택하세요.')
            path = ROOT / row['rel']
        if not path.is_dir() or os.name != 'nt':
            raise ValueError('Windows 작업 폴더를 열 수 없어요.')
        with closing(connect()) as db:
            with db:
                db.execute("BEGIN IMMEDIATE")
                task = body.get('task')
                tab = 1
                if task is not None:
                    if type(task) is not int:
                        raise HTTPException(400, '작업을 확인하세요.')
                    last = db.execute("SELECT MAX(tab) FROM sessions WHERE project=? AND folder=? AND COALESCE(task,id)=?", (project,folder,task)).fetchone()[0]
                    if last is None:
                        raise HTTPException(404, '작업을 찾을 수 없어요.')
                    tab = last + 1
                key=db.execute("INSERT INTO sessions(project,folder,cwd,state,heartbeat,task,tab) VALUES(?,?,?,'starting',?,?,?)",(project,folder,str(path.resolve()),time.time(),task,tab)).lastrowid
            try:
                subprocess.Popen([sys.executable,'-I',str(Path(__file__).with_name('workspace_terminal_worker.py')),str(database),str(key)],
                    stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                    creationflags=subprocess.DETACHED_PROCESS|subprocess.CREATE_NEW_PROCESS_GROUP)
            except OSError:
                with db: db.execute('DELETE FROM sessions WHERE id=?',(key,))
                raise ValueError('PowerShell을 시작할 수 없어요.')
            return info(session_row(db,key))

    @app.get(base+'/{key}')
    def read(key:int, request:Request, after:int=0):
        local(request)
        with closing(connect()) as db:
            row=session_row(db,key)
            chunks=db.execute('SELECT seq,data FROM output WHERE session=? AND seq>? ORDER BY seq LIMIT 101',(key,after)).fetchall()
            more=len(chunks)>100
            chunks=chunks[:100]
            return dict(**info(row),more=more,cursor=chunks[-1]['seq'] if chunks else after,data=''.join(r['data'] for r in chunks))

    @app.post(base+'/{key}')
    def control(key:int, request:Request,body:dict):
        local(request)
        kind,data=body.get('type'),body.get('data','')
        if kind=='resize':
            cols,rows=body.get('cols'),body.get('rows')
            if type(cols)!=int or type(rows)!=int or not (2<=cols<=1000 and 1<=rows<=500):raise ValueError('터미널 크기를 확인하세요.')
            data=f'{cols},{rows}'
        elif kind not in ('input','close') or not isinstance(data,str) or len(data)>65536:
            raise ValueError('터미널 입력을 확인하세요.')
        with closing(connect()) as db, db:
            row=session_row(db,key)
            if kind=='close' and info(row)['state'] in ('ended','offline'):
                db.execute('DELETE FROM inbox WHERE session=?',(key,))
                db.execute('DELETE FROM output WHERE session=?',(key,))
                db.execute('DELETE FROM sessions WHERE id=?',(key,))
            elif info(row)['state'] in ('starting','running'):
                db.execute('INSERT INTO inbox(session,kind,data) VALUES(?,?,?)',(key,kind,data))
            elif kind!='close':
                raise HTTPException(409,'터미널 연결을 확인하세요.')
        return {'ok':True}
