"""Offline ASGI integration: real handlers/tools/SQLite; deterministic Pi boundary."""
import base64
import hashlib
import io
import json
import re
import zipfile

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import desk_pi, study_workspace
from app.ai_chat import ModelRuntime
from app.pi_learning import Tools
from app.store import Store


def test_chat_attachment_followup_zip(tmp_path, monkeypatch):
    store = Store(tmp_path)
    app = FastAPI()
    chat = ModelRuntime(store, catalog=lambda: [dict(id='offline', isDefault=True)])
    study_workspace.routes(app, chat)
    original = b'print(x+1)\n'
    revised = 'print(x*3)\n'
    digest = hashlib.sha256(original).hexdigest()
    calls = []

    def pi(root, scope, prompt, model, imgs, cancelled, effort, tools):
        assert isinstance(tools, Tools) and root == tmp_path
        def call(name, args):
            return json.loads(tools(name, args, root)[0]['text'])
        if not calls:
            calls.append('inspect')
            inspected = call('review_code', {'query':json.dumps(dict(action='inspect'))})
            assert inspected['source'].encode() == original and inspected['sha256'] == digest
            return '원본 확인'
        assert not tools.current_files
        calls.append('apply')
        # Discover storage number through the actual thread attachment tool.
        entries = call('thread_attachment', {})
        number, = [f['number'] for f in entries if f['name'] == 'example.py']
        inspected = call('review_code', {'query':json.dumps(dict(action='inspect', number=number))})
        assert inspected['sha256'] == digest
        options = dict(action='apply', number=number, expected_sha256=inspected['sha256'], revised=revised,
                       before_cases=[dict(inputs={'x':2},output='3\n')], after_cases=[dict(inputs={'x':2},output='6\n')])
        assert call('review_code', {'query':json.dumps(options)})['ok']
        return '수정 검산 완료'

    monkeypatch.setattr(desk_pi, 'run', pi)
    params = dict(project='default', thread='ws-code-http', model='offline')
    endpoint = '/api/study-workspace/ask'
    with TestClient(app) as client:
        first = client.post(endpoint, json=dict(**params, question='원본 확인', files=[dict(name='example.py',data=base64.b64encode(original).decode())]))
        assert first.status_code == 200 and '원본 확인' in first.json()['answer']
        assert store.one('SELECT raw FROM desk_originals')['raw'] == original
        second = client.post(endpoint, json=dict(**params, question='같은 대화의 원본을 수정해 줘'))
        assert second.status_code == 200
        url = re.search(r'\[code-review\.zip 다운로드\]\((/api/study-workspace/artifacts/[a-f0-9]{32})\)', second.json()['answer']).group(1)
        download = client.get(url)
        assert download.status_code == 200 and 'code-review.zip' in download.headers['content-disposition']
        assert download.headers['content-type'] == 'application/zip'
        with zipfile.ZipFile(io.BytesIO(download.content)) as z:
            assert z.testzip() is None
            assert z.read('revised.py') == revised.encode()
            assert z.read('changes.diff') == b'--- original.py\n+++ revised.py\n@@ -1 +1 @@\n-print(x+1)\n+print(x*3)\n'
            report = json.loads(z.read('verification.json'))
            assert report['original_sha256'] == digest
            assert report['before'][0]['passed'] and report['after'][0]['passed']
    assert calls == ['inspect','apply']
    assert [r['raw'] for r in store.all('SELECT raw FROM desk_originals')] == [original]
    turns = store.all('SELECT rowid FROM desk_turns WHERE project=? AND thread=? ORDER BY rowid', ('default','ws-code-http'))
    assert len(turns) == 2 and store.one('SELECT turn FROM desk_artifacts')['turn'] == turns[1]['rowid']
