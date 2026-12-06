from pathlib import Path
from uuid import uuid4
import re
ROOT=Path(r'C:\BotWork')
def safe(rel):
    if not isinstance(rel,str) or len(rel)>800 or any(x in rel for x in ('\\',':','\0')) or any(x in ('.','..') for x in rel.split('/')):raise ValueError('작업 폴더 범위를 확인하세요.')
    q=(ROOT/rel).resolve(strict=True)
    if not q.is_relative_to(ROOT.resolve()) or not q.is_dir():raise ValueError('등록 가능한 폴더가 아니에요.')
    return q

def install(app,s):
    with s.connect(True) as c:c.execute('CREATE TABLE IF NOT EXISTS desk_host_folder(id TEXT PRIMARY KEY,project TEXT NOT NULL,rel TEXT NOT NULL COLLATE NOCASE,UNIQUE(project,rel))')
    @app.get('/api/study-workspace/host-folders/browse')
    def browse(rel:str=''):
        try:q=safe(rel); entries=sorted((p.name for p in q.iterdir() if p.is_dir() and not p.is_symlink() and not getattr(p,'is_junction',lambda:False)() and not p.name.startswith('.')),key=str.casefold)
        except (ValueError,OSError):raise ValueError('해당 작업 폴더를 열 수 없어요.')
        return {'dirs':entries,'rel':rel}
    @app.get('/api/study-workspace/folder-view/{project}')
    def view(project:str):return {'folders':s.all('SELECT id,rel FROM desk_host_folder WHERE project=? ORDER BY rowid',(project,)), 'archive':s.all("SELECT a.thread,coalesce(nullif(m.title,''),t.question) title,b.course,(SELECT max(rowid) FROM desk_turns WHERE project=a.project AND thread=a.thread) stamp FROM desk_archive a JOIN desk_turns t ON t.rowid=(SELECT min(rowid) FROM desk_turns WHERE project=a.project AND thread=a.thread) LEFT JOIN desk_thread_course b USING(project,thread) LEFT JOIN desk_thread_meta m USING(project,thread) WHERE a.project=? ORDER BY stamp DESC",(project,))}
    @app.post('/api/study-workspace/folder-view/{project}')
    def register(project:str,body:dict):
        if not s.one('SELECT 1 FROM desk_projects WHERE id=?',(project,)):raise ValueError('프로젝트가 없어요.')
        try:q=safe(body.get('rel',''))
        except (ValueError,OSError):raise ValueError('등록 가능한 작업 폴더를 선택하세요.')
        if 'new' in body:
            n=body['new']
            if not isinstance(n,str) or not re.fullmatch(r'[\w가-힣][\w가-힣 .()-]{0,79}',n) or n.endswith(('.', ' ')) or Path(n).is_reserved():raise ValueError('폴더 이름을 확인하세요.')
            try:(q/n).mkdir();q=(q/n).resolve(strict=True)
            except OSError:raise ValueError('같은 이름이 있거나 만들 수 없는 폴더예요.')
        if q==ROOT.resolve():raise ValueError('하위 작업 폴더를 선택하세요.')
        rel=q.relative_to(ROOT.resolve()).as_posix();s.execute('INSERT OR IGNORE INTO desk_host_folder VALUES(?,?,?)',(uuid4().hex[:16],project,rel));return {'ok':True}

    from fastapi import Request, HTTPException
    import subprocess, sys, threading, json
    picker_lock=threading.Lock()
    @app.post('/api/study-workspace/pick-native/{project}')
    def pick_native(project:str,request:Request):
        if request.url.hostname not in ('127.0.0.1','localhost') or request.client is None or request.client.host not in ('127.0.0.1','::1') or any(k in request.headers for k in ('forwarded','x-forwarded-for','x-forwarded-host','tailscale-user-login')):raise HTTPException(403,'전용 PC 로컬 화면에서만 열 수 있어요.')
        if not s.one('SELECT 1 FROM desk_projects WHERE id=?',(project,)):raise ValueError('프로젝트가 없어요.')
        if not picker_lock.acquire(False):raise ValueError('열려 있는 폴더 선택 창을 먼저 닫아 주세요.')
        try:
            cmd="import json,tkinter as t;from tkinter import filedialog as f;r=t.Tk();r.withdraw();r.attributes('-topmost',True);print(json.dumps(f.askdirectory(parent=r,title='폴더 선택',mustexist=True)));r.destroy()"
            result=subprocess.run([sys.executable,'-I','-c',cmd],capture_output=True,timeout=300,creationflags=subprocess.CREATE_NO_WINDOW)
            if result.returncode:raise ValueError('Windows 폴더 선택 창을 열 수 없어요.')
            path=json.loads(result.stdout); 
            if not path:return {'cancelled':True}
            q=Path(path).resolve(strict=True)
            if not q.is_dir():raise ValueError('폴더를 선택하세요.')
            rel=q.relative_to(ROOT.resolve()).as_posix() if q.is_relative_to(ROOT.resolve()) and q!=ROOT.resolve() else q.as_posix()
            s.execute('INSERT OR IGNORE INTO desk_host_folder VALUES(?,?,?)',(uuid4().hex[:16],project,rel));return {'ok':True}
        except subprocess.TimeoutExpired:raise ValueError('폴더 선택 시간이 지났어요.')
        finally:picker_lock.release()
    @app.post('/api/study-workspace/pick-browser/{project}')
    def pick_browser(project:str,body:dict):
        if not s.one('SELECT 1 FROM desk_projects WHERE id=?',(project,)):raise ValueError('프로젝트가 없어요.')
        handle=body.get('key','');name=body.get('name','');
        if not isinstance(handle,str) or not re.fullmatch('[0-9a-f]{16}',handle) or not isinstance(name,str) or not 1<=len(name)<=255 or any(ch in name for ch in ('/','\\','\0')):raise ValueError('선택된 폴더를 확인하세요.')
        s.execute('INSERT OR IGNORE INTO desk_host_folder VALUES(?,?,?)',(handle,project,'@device/'+handle+'/'+name));return {'ok':True}
