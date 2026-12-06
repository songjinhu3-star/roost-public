"""Single-owner Windows desktop actions. Only registered through authenticated app routes."""
import ctypes
import os
from pathlib import Path
import re
import stat
import subprocess
import hashlib
from contextlib import contextmanager, ExitStack
import threading
_COPY_LOCK = threading.Lock()
from fastapi import HTTPException

# No PATH, environment, per-user installations or registry command templates.
CANDIDATES = {
    'edge':('Microsoft Edge', (r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',r'C:\Program Files\Microsoft\Edge\Application\msedge.exe')),
    'ego':('ego lite',(r'C:\Program Files\Citro Labs\ego lite\Application\ego.exe',)),
    'chrome':('Google Chrome',(r'C:\Program Files\Google\Chrome\Application\chrome.exe',)),
    'reader':('Adobe Acrobat',(r'C:\Program Files\Adobe\Acrobat DC\Acrobat\Acrobat.exe',r'C:\Program Files (x86)\Adobe\Acrobat Reader DC\Reader\AcroRd32.exe')),
}
EXPLORER=Path(r'C:\Windows\explorer.exe')
MAX_PDF=32*1024*1024


def clean_path(path):
    if not path.is_absolute():return False
    for part in (path,*path.parents):
        s=part.lstat()
        if stat.S_ISLNK(s.st_mode) or getattr(s,'st_file_attributes',0)&0x400:return False
    return True


def trusted(path):
    try:return os.name=='nt' and clean_path(path) and path.is_file()
    except OSError:return False


def installed():
    found={}
    for key,(label,paths) in CANDIDATES.items():
        for exe in map(Path,paths):
            if trusted(exe):found[key]=(label,exe);break
    return found


def default_viewer(found):
    try:
        # Query the executable, never execute the system association itself.
        buf=ctypes.create_unicode_buffer(32768);size=ctypes.c_uint(len(buf))
        rc=ctypes.windll.shlwapi.AssocQueryStringW(0,2,'.pdf',None,buf,ctypes.byref(size))
        if rc==0:
            for key,(_,path) in found.items():
                if Path(buf.value)==path:return key
    except (AttributeError,OSError):pass
    return next(iter(found),None)


@contextmanager
def _pin(path, directory=False):
    # Deny rename/deletion on directory components and writes to the file during hand-off.
    if os.name!='nt':
        yield
        return
    from ctypes import wintypes as w
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    create=kernel.CreateFileW;create.restype=w.HANDLE;create.argtypes=[w.LPCWSTR,w.DWORD,w.DWORD,w.LPVOID,w.DWORD,w.DWORD,w.HANDLE]
    h=create(str(path),0x80 if directory else 0x80000000,3 if directory else 1,None,3,0x00200000 | (0x02000000 if directory else 0),None)
    if h==w.HANDLE(-1).value:raise HTTPException(409,'사본 경로를 안전하게 잠글 수 없습니다.')
    try:
        if not clean_path(path):raise HTTPException(409,'링크된 사본을 열 수 없습니다.')
        yield
    finally:
        kernel.CloseHandle(w.HANDLE(h))


@contextmanager
def pdf_copy(root,key,raw):
    import pymupdf
    if not isinstance(raw,bytes) or not raw.startswith(b'%PDF-') or len(raw)>MAX_PDF or b'%%EOF' not in raw[-1024:]:raise HTTPException(415,'유효한 PDF만 열 수 있습니다.')
    try:
        with pymupdf.open(stream=raw,filetype='pdf') as doc:
            if not doc.is_pdf or doc.needs_pass or doc.is_repaired or not len(doc):raise ValueError()
    except Exception:raise HTTPException(415,'정상적인 비암호화 PDF만 열 수 있습니다.') from None
    if not clean_path(root):raise HTTPException(409,'안전한 사본 경로가 아닙니다.')
    if not re.fullmatch('[a-f0-9]{32}',key):raise HTTPException(400,'잘못된 파일 번호입니다.')
    digest=hashlib.sha256(raw).hexdigest()
    with _COPY_LOCK, ExitStack() as locks:
        locks.enter_context(_pin(root,True))
        folder=root/'artifact-open';folder.mkdir(mode=0o700,exist_ok=True)
        locks.enter_context(_pin(folder,True))
        path=folder/('PDF-'+key+'-'+digest+'.pdf')
        try:
            with path.open('xb') as f:f.write(raw)
        except FileExistsError:pass
        with _pin(path):
            if not clean_path(path):raise HTTPException(409,'링크된 사본입니다.')
            s=path.lstat()
            if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or s.st_size!=len(raw) or path.read_bytes()!=raw:raise HTTPException(409,'사본이 변경되어 열지 않았습니다.')
            yield path


def install(app,store):
    @app.get('/api/study-workspace/file-apps')
    def apps():
        found=installed();return {'apps':[{'id':k,'label':v[0]} for k,v in found.items()],'default':default_viewer(found)}

    @app.post('/api/study-workspace/artifacts/{key}/open')
    def open_pdf(key:str,body:dict):
        if set(body)!={'app','project','thread'} or any(type(v) is not str or not 1<=len(v)<=128 for v in body.values()):raise HTTPException(400,'대화와 앱을 확인하세요.')
        if not re.fullmatch('[a-f0-9]{32}',key):raise HTTPException(404,'해당 PDF가 없습니다.')
        row=store.one('SELECT f.name,f.data FROM desk_artifacts f JOIN desk_turns t ON t.rowid=f.turn WHERE f.id=? AND t.project=? AND t.thread=? AND lower(f.name) LIKE ? AND length(f.data) BETWEEN 1 AND ?', (key,body['project'],body['thread'],'%.pdf',MAX_PDF))
        if not row:raise HTTPException(404,'현재 대화에 해당 PDF가 없습니다.')
        target=body['app'];found=installed()
        if target=='default':target=default_viewer(found)
        exe=EXPLORER if target=='reveal' else found.get(target,(None,None))[1]
        if exe is None or not trusted(exe):raise HTTPException(400,'허용된 설치 앱이 아닙니다.')
        try:
            with pdf_copy(store.root,key,row['data']) as path:
                subprocess.Popen([str(exe),*(['/select,',str(path)] if target=='reveal' else [str(path)])],executable=str(exe),shell=False,cwd=exe.parent,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        except OSError:raise HTTPException(503,'전용 PC에서 파일 열기를 요청하지 못했습니다.') from None
        return {'ok':True,'app':target}
