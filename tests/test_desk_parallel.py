import threading
import time
import uuid

from fastapi.testclient import TestClient

from app import desk_pi
from app.main import create_app
from app.store import Store


def test_chats_run_in_parallel_and_keep_separate_stop_and_history(tmp_path, monkeypatch):
    app = create_app(Store(tmp_path), run_worker=False)
    app.state.models.catalog = lambda: [{'id': 'gpt-test', 'isDefault': True}]
    entered = {name: threading.Event() for name in ('ws-a', 'ws-b')}
    release_b = threading.Event()
    prompts = {}

    def inference(root, owner, prompt, model, images, cancelled, effort, tools):
        from app.ai_chat import ChatInterrupted
        thread = owner[1]
        prompts[thread] = prompt
        entered[thread].set()
        deadline = time.monotonic() + 5
        while not cancelled() and not (thread == 'ws-b' and release_b.is_set()):
            if time.monotonic() >= deadline:
                raise RuntimeError('Test inference timed out')
            time.sleep(0.01)
        if cancelled():
            raise ChatInterrupted()
        return 'Reply for B'

    monkeypatch.setattr(desk_pi, 'run', inference)
    a, b, duplicate, followup = (str(uuid.uuid4()) for _ in range(4))
    a_body = {'thread': 'ws-a', 'question': 'Prompt only for A'}
    b_body = {'thread': 'ws-b', 'question': 'Prompt only for B'}
    path = '/api/study-workspace/runs/'
    with TestClient(app, headers={'X-Notes-Client': 'local'}) as client:
        assert client.post(path + a, json=a_body).json()['state'] == 'running'
        assert entered['ws-a'].wait(3)
        assert client.post(path + duplicate, json=a_body).status_code == 409
        assert client.post('/api/study-workspace/ask', json=a_body).status_code == 409
        assert client.post(path + b, json=b_body).json()['state'] == 'running'
        assert entered['ws-b'].wait(3)
        assert client.post(path + a + '/stop', json={}).status_code == 200
        assert client.get(path + b).json()['state'] == 'running'
        release_b.set()

        def wait_for(key, state):
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                result = client.get(path + key).json()
                if result['state'] == state:
                    return result
                time.sleep(0.02)
            raise AssertionError(result)

        wait_for(a, 'stopped')
        assert wait_for(b, 'done')['answer'] == 'Reply for B'
        for _ in range(20):
            if client.post(path + followup, json={**b_body, 'question': 'B follow-up'}).status_code == 200:
                break
            time.sleep(0.02)
        wait_for(followup, 'done')
        assert 'Prompt only for B' in prompts['ws-b']
        assert 'Prompt only for A' not in prompts['ws-b']
