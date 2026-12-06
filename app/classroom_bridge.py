"""Loopback transport for the independently running classroom."""
import os
import re
import secrets
import tempfile
from functools import lru_cache
from pathlib import Path

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from starlette.background import BackgroundTask


def backend_url():
    port = int(os.environ.get('CLASSROOM_PORT', '8766'))
    return f'http://127.0.0.1:{port}'

HEADER = 'x-roost-classroom-key'
DOMAINS = ('courses','files','jobs','pages','usage','settings','ai-chat','chatgpt')


@lru_cache(maxsize=1)
def key():
    folder = Path(os.environ.get('CLASSROOM_BRIDGE_DIR') or Path.home() / '.local' / 'share' / 'roost-classroom')
    folder.mkdir(parents=True, mode=0o700, exist_ok=True)
    target = folder / 'key'
    if not target.exists():
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
            tmp.write(secrets.token_hex(32).encode('ascii'))
        try:
            os.link(tmp.name, target)
        except FileExistsError:
            pass
        finally:
            os.unlink(tmp.name)
    return target.read_text('ascii')


class Client:
    def call(self, op, **params):
        try:
            with httpx.Client(trust_env=False, timeout=120) as client:
                response = client.post(backend_url()+'/internal/classroom', json=dict(op=op, params=params),
                    headers={HEADER:key(),'X-Notes-Client':'local'})
        except httpx.RequestError as exc:
            raise ValueError('강의여백 서버에 연결할 수 없습니다.') from exc
        if response.is_error:
            try:
                detail = response.json().get('detail')
            except ValueError:
                detail = None
            raise ValueError(detail or '강의여백 요청을 처리할 수 없습니다.')
        return response.json()


def courses(store, cid=''):
    client = store.classroom_client
    rows = client.call('courses', cid=cid)
    with store.connect(True) as db:
        db.executemany('INSERT OR REPLACE INTO desk_course_labels VALUES(?,?)',
                       [(r['id'],r['name']) for r in rows])
    return rows



def transport():
    return httpx.AsyncClient(trust_env=False, timeout=httpx.Timeout(180, connect=4))


def install_proxy(app):
    async def forward(request: Request):
        path = request.url.path
        if path != '/classroom' and not re.fullmatch(r'/classroom-assets/[a-zA-Z0-9_./-]+|/api/[A-Za-z0-9_/-]+', path) or '..' in path.split('/'):
            raise HTTPException(404)
        headers = {HEADER:key(),'X-Notes-Client':'local'}
        for name in ('content-type','content-length','range','accept'):
            if name in request.headers:
                headers[name] = request.headers[name]
        client = app.state.classroom_http
        try:
            req = client.build_request(request.method, backend_url()+path, params=request.query_params,
                                       content=request.stream(), headers=headers)
            res = await client.send(req,stream=True)
        except httpx.RequestError:
            if path == '/classroom':
                return HTMLResponse('<html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>강의여백</title><h1>강의여백 서버가 꺼져 있어요</h1><p>PC에서 강의여백 앱을 연 뒤 다시 시도하세요.</p><a href="/classroom">다시 시도</a> · <a href="/#space">스페이스로 돌아가기</a></html>', status_code=503)
            return JSONResponse({'detail':'강의여백 서버에 연결할 수 없습니다.'},status_code=503)
        async def close():
            await res.aclose()
        allowed = ('content-type','content-disposition','content-range','accept-ranges')
        return StreamingResponse(res.aiter_bytes(),status_code=res.status_code,
            headers={k:v for k,v in res.headers.items() if k in allowed},background=BackgroundTask(close))
    app.add_api_route('/classroom', forward, methods=['GET'])
    app.add_api_route('/classroom-assets/{asset:path}', forward, methods=['GET'])
    for domain in DOMAINS:
        for suffix in ('','/{rest:path}'):
            app.add_api_route('/api/'+domain+suffix,forward,methods=['GET','POST','PUT','PATCH','DELETE'],
                              include_in_schema=False)
