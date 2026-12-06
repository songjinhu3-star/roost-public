import time
from uuid import uuid4

from fastapi.testclient import TestClient

from app import desk_pi
from app.main import create_app
from app.store import Store


def test_question_queue_and_revision_survive_restart(tmp_path, monkeypatch):
    store = Store(tmp_path)
    path = '/api/study-workspace/runs/'
    query = '/api/study-workspace/projects/default/workflow'
    first, second = str(uuid4()), str(uuid4())
    owner = dict(thread='work-a', enqueue=True)

    def infer(root, owner, prompt, model, images, cancelled, effort, tools):
        if tools.session.run_id == first and '파란색' not in prompt:
            tools('ask_user', {'question': '어떤 색으로 만들까요?'}, None)
        return '파란색 문서 완료'

    def client():
        app = create_app(store, run_worker=False)
        app.state.models.catalog = lambda: [dict(id='gpt-test', isDefault=True)]
        return TestClient(app, headers={'X-Notes-Client': 'local'})

    def wait(c, key, state):
        for _ in range(200):
            result = c.get(path + key).json()
            if result['state'] == state:
                return result
            time.sleep(.02)
        raise AssertionError(result)

    monkeypatch.setattr(desk_pi, 'run', infer)
    with client() as c:
        c.post(path + first, json=dict(owner, question='문서 작성')).raise_for_status()
        wait(c, first, 'waiting')
        for _ in range(2):
            assert c.post(path + second, json=dict(owner, question='두 번째')).json()['state'] == 'queued'
    with client() as c:
        row = c.get(query, params={'thread':'work-a'}).json()[0]
        assert row['pending_question'] == '어떤 색으로 만들까요?'
        answer = dict(seq=row['seq'], answer='파란색')
        c.post(path + first + '/reply', json=answer).raise_for_status()
        assert c.post(path + first + '/reply', json=answer).status_code == 409
        turn = wait(c, first, 'done')['turn_id']
        wait(c, second, 'done')
        assert len(store.all('SELECT * FROM desk_turns')) == 2
        store.execute('INSERT INTO desk_artifacts VALUES(?,?,?,?)', ('original',turn,'보고서.txt',b'v1'))
        key = str(uuid4())
        c.post(path + key, json=dict(owner,question='수정',source_artifact='original')).raise_for_status()
        wait(c,key,'done')
        assert c.get(query,params={'q':'보고서.txt'}).json()[0]['artifact']=='original'
        assert c.get(query,params={'thread':'work-a'}).json()[0]['source']=='original'
        assert c.post(path+str(uuid4()),json=dict(thread='other',question='수정',source_artifact='original')).status_code==400
