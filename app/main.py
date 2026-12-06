import contextlib
import logging
import json
import os
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .store import ROOT, Store, dumps, uid
from .auth import Auth
from .tailnet import TailnetAccess


def load_env():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key,value = line.split("=",1)
            if key.strip() in ("ROOST_DATA_DIR","SOFFICE_PATH","KOREAN_FONT","NOTES_NODE","ROOST_PI_NODE","ROOST_PI_CLI"):
                os.environ.setdefault(key.strip(),value.strip().strip('"').strip("'"))


class AttachmentRequestLimit:
    """Bound encoded request bodies before multipart parsing or JSON decoding."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        path = scope.get('path','')
        limit = 0
        if scope['type']=='http' and scope.get('method')=='POST':
            if path.startswith('/api/study-workspace/'):
                limit=56*1024*1024
            elif path.startswith('/api/courses/') and '/upload/' in path:
                limit=101*1024*1024
        if not limit:
            return await self.app(scope,receive,send)
        header=dict(scope['headers']).get(b'content-length',b'')
        if header.isdigit() and int(header)>limit:
            return await JSONResponse({'detail':'요청 용량 제한을 초과했습니다.'},status_code=413)(scope,receive,send)
        total=0
        async def bounded():
            nonlocal total
            message=await receive()
            total+=len(message.get('body',b''))
            if total>limit:
                raise HTTPException(413,'요청 용량 제한을 초과했습니다.')
            return message
        await self.app(scope,bounded,send)


class WorkerLock:
    def __init__(self, path):
        self.path = path
        self.file = None

    def acquire(self):
        self.file = open(self.path,"a+b")
        self.file.seek(0)
        self.file.write(b"0")
        self.file.flush()
        self.file.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self.file.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(self.file,fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.file.close()
            raise RuntimeError("이 데이터 폴더를 사용하는 서버가 이미 실행 중입니다. 중복 실행을 차단했습니다.")

    def release(self):
        if self.file:
            self.file.close()


def create_app(store=None, run_worker=True):
    from . import classroom_bridge as bridge
    load_env()
    store = store or Store(Path(os.environ.get('ROOST_DATA_DIR', ROOT / 'roost-data')))
    store.classroom_client = bridge.Client()
    from .ai_chat import ModelRuntime
    from .pi_structured import catalog
    models = ModelRuntime(store, catalog=catalog)
    lock = WorkerLock(store.root/"worker.lock")

    @contextlib.asynccontextmanager
    async def workers(app):
        if not run_worker:
            yield
            return
        lock.acquire()
        marker=Path(os.environ.get('ROOST_SERVER_PID_FILE',store.root/'server.pid'))
        schedule=None
        try:
            marker.write_text(str(os.getpid()),encoding='ascii')
            app.state.resume_agent_runs()
            from . import bot_schedule
            schedule=bot_schedule.start_worker(app,store)
            yield
        finally:
            if schedule:
                schedule[0].set()
                schedule[1].join()
            if marker.exists() and marker.read_text().strip()==str(os.getpid()):
                marker.unlink()
            lock.release()

    @contextlib.asynccontextmanager
    async def lifespan(app):
        async with bridge.transport() as client:
            app.state.classroom_http = client
            async with workers(app):
                yield

    app = FastAPI(title="Roost",lifespan=lifespan)
    app.add_middleware(AttachmentRequestLimit)
    app.state.store = store
    app.state.models=models
    from .study_workspace import routes as workspace_routes
    workspace_routes(app,models)
    auth = Auth(store)
    app.state.auth = auth
    tailnet = TailnetAccess()
    hosts=["localhost","127.0.0.1","testserver"]
    if auth.host: hosts.append(auth.host)
    if tailnet.host: hosts.append(tailnet.host)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=hosts)
    auth.routes(app, ROOT)

    @app.middleware("http")
    async def local_only(request, call_next):
        response = tailnet.gate(request)
        if response is None and request.method not in ("GET","HEAD","OPTIONS"):
            origin = request.headers.get("origin")
            bad_origin = (origin != auth.url) if auth.url else bool(origin and urlparse(origin).netloc != request.headers.get("host"))
            if bad_origin or request.headers.get("x-notes-client") != "local":
                response = JSONResponse({"detail":"이 앱 화면에서만 변경할 수 있습니다."},status_code=403)
        if response is None:
            response = auth.gate(request)
        if response is None:
            response = await call_next(request)
        response.headers['Cache-Control']='no-store' if auth.url or tailnet.host else 'no-cache, must-revalidate'
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        if request.url.path in ('/', '/index.html'):
            response.headers['Content-Security-Policy'] += "; frame-src 'self' https:"
        if request.url.path == '/classroom' and request.query_params.get('split') == '1':
            response.headers['Content-Security-Policy'] = response.headers['Content-Security-Policy'].replace("frame-ancestors 'none'", "frame-ancestors 'self'")
        if request.url.path.startswith('/api/personal/apps/') and request.url.path.endswith('/html'):
            response.headers['Content-Security-Policy']="sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; frame-ancestors 'self'; base-uri 'none'; form-action 'none'"
            response.headers['Referrer-Policy']='no-referrer'
        from .workspace_originals import PREFIX, HEADERS
        if request.url.path.startswith(PREFIX):
            response.headers.update(HEADERS)
        if auth.url: response.headers['Strict-Transport-Security']='max-age=31536000'
        return response

    @app.exception_handler(ValueError)
    async def invalid(request, exc):
        return JSONResponse({"detail":str(exc)},status_code=400)

    @app.get("/api/terminal/gateway")
    def terminal_gateway(request: Request):
        gateway = os.environ.get("NOTES_TERMINAL_GATEWAY_HOST", "").strip().lower()
        if (not tailnet.host or not gateway or request.url.hostname != tailnet.host
                or request.headers.get("tailscale-user-login") != tailnet.login):
            return {"url": None}
        label, _, suffix = gateway.partition(".")
        if (not label or len(label) > 63 or not label.isascii()
                or not label.replace("-", "").isalnum() or label.startswith("-")
                or label.endswith("-") or suffix != tailnet.host.partition(".")[2]):
            return {"url": None}
        return {"url": f"https://{gateway}/guacamole/"}

    @app.get("/api/health")
    def health():
        return {"ok":True,"worker":run_worker,"app":"roost"}

    bridge.install_proxy(app)
    from .workspace_terminals import install as install_workspace_terminals
    install_workspace_terminals(app, store)
    terminal_vendor = ROOT/'desktop-windows'/'terminal'/'vendor'
    if terminal_vendor.is_dir():
        app.mount('/terminal-vendor', StaticFiles(directory=terminal_vendor),name='terminal-vendor')
    app.mount("/",StaticFiles(directory=ROOT/"static",html=True),name="static")
    return app


app = create_app()
