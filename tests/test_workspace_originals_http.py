import base64
import io
import json
import secrets
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image
import pymupdf
import pytest

from app.auth import password_hash
from app.store import Store


def make_app(tmp_path, monkeypatch, public=False):
    monkeypatch.setenv('NOTES_DATA_DIR', str(tmp_path))
    monkeypatch.setenv('NOTES_PUBLIC_URL', 'https://qa.invalid' if public else '')
    monkeypatch.delenv('NOTES_REQUIRE_AUTH', raising=False)
    if public:
        monkeypatch.setenv('NOTES_PASSWORD_HASH', password_hash(secrets.token_urlsafe(32)))
    from app.main import create_app
    return create_app(Store(tmp_path), run_worker=False)


def seed(store, files=(), trace=()):
    with store.connect(True) as c:
        turn = c.execute('INSERT INTO desk_turns VALUES(?,?,?,?)',('default','ws-one','question','answer')).lastrowid
        c.execute('INSERT INTO desk_refs VALUES(?,?)',(turn,'[]'))
        c.execute('INSERT INTO desk_trace VALUES(?,?)',(turn,json.dumps({'attachment_names':list(trace)})))
        c.executemany('INSERT INTO desk_originals(turn,name,raw) VALUES(?,?,?)',[(turn,n,b) for n,b in files])
        return turn


def test_legacy_scope_headers_and_turn_metadata(tmp_path,monkeypatch):
    app=make_app(tmp_path,monkeypatch); store=app.state.store
    files=[('same.txt',b'first'),('same.txt',b'second')]
    turn=seed(store,files); empty=seed(store,trace=['missing.txt']); key=str(uuid4())
    store.execute('INSERT INTO desk_runs VALUES(?,?,?,?)',(key,'done',turn,''))
    expected=[{'name':'same.txt','slot':i} for i in range(2)]
    with TestClient(app) as client:
        base=f'/api/study-workspace/originals/{turn}/'; scope={'project':'default','thread':'ws-one'}
        listing=client.get('/api/study-workspace/projects/default/turns').json(); assert [r['originals'] for r in listing]==[expected,[]]
        assert client.get('/api/study-workspace/runs/'+key).json()['originals']==expected
        for i,(_,raw) in enumerate(files):
            r=client.get(base+str(i),params=scope); assert r.status_code==200 and r.content==raw
            assert r.headers['content-disposition'].startswith('attachment;') and r.headers['content-type']=='application/octet-stream'
            assert r.headers['cache-control']=='no-store' and r.headers['x-content-type-options']=='nosniff' and 'sandbox' in r.headers['content-security-policy'].split(';')
        for path,params in [(base+'0',{**scope,'project':'other'}),(base+'0',{**scope,'thread':'other'}),(f'/api/study-workspace/originals/{empty}/0',scope),(base+'2',scope),(base+'-1',scope),(base+str(2**64),scope)]:
            assert client.get(path,params=params).status_code==404
        assert client.get(base+'0').status_code==422


def test_preview_type_and_filename(tmp_path,monkeypatch):
    app=make_app(tmp_path,monkeypatch)
    buf=io.BytesIO(); Image.new('RGB',(3,2)).save(buf,'PNG'); png=buf.getvalue()
    with pymupdf.open() as doc:
        doc.new_page(); pdf=doc.tobytes()
    cases=[('그림.png',png,'image/png'),('notes.pdf',pdf,'application/pdf'),('notes.pdf',b'not a pdf',None),('bad.png',png[:30],None),('a.svg',b'<svg/>',None),('dir/bad\r\n";.txt',b'plain',None)]
    turn=seed(app.state.store,[(n,b) for n,b,_ in cases])
    with TestClient(app) as client:
        for slot,(_,raw,mime) in enumerate(cases):
            r=client.get(f'/api/study-workspace/originals/{turn}/{slot}',params={'project':'default','thread':'ws-one'})
            assert r.status_code==200 and r.content==raw and r.headers['content-type']==(mime or 'application/octet-stream')
            disp=r.headers['content-disposition']; assert disp.startswith('inline;' if mime else 'attachment;') and all(x not in disp for x in ('\r','\n','dir/','%0D','%0A'))


def test_public_auth_gate(tmp_path,monkeypatch):
    app=make_app(tmp_path,monkeypatch,public=True); turn=seed(app.state.store,[('notes.txt',b'private')])
    with TestClient(app,base_url='https://qa.invalid') as client:
        r=client.get(f'/api/study-workspace/originals/{turn}/0',params={'project':'default','thread':'ws-one'})
        assert r.status_code==401 and b'private' not in r.content and r.headers['cache-control']=='no-store'


def test_ask_returns_saved_slots(tmp_path,monkeypatch):
    from app import desk_pi
    app=make_app(tmp_path,monkeypatch); app.state.models.catalog=lambda:[{'id':'offline','isDefault':True}]
    monkeypatch.setattr(desk_pi,'run',lambda *a:'완료')
    with TestClient(app) as client:
        q={'thread':'ws-one','question':'읽기','files':[{'name':'a.txt','data':base64.b64encode(b'hello').decode()}]}
        r=client.post('/api/study-workspace/ask',json=q,headers={'X-Notes-Client':'local'}); assert r.status_code==200
        turn=r.json(); assert turn['originals']==[{'slot':0,'name':'a.txt'}]
        assert client.get(f"/api/study-workspace/originals/{turn['turn_id']}/0?project=default&thread=ws-one").content==b'hello'
