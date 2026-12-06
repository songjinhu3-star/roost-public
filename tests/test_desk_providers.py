from types import SimpleNamespace
from unittest.mock import Mock

from fastapi.testclient import TestClient

from app import desk_pi, desk_providers
from app.main import create_app
from app.store import Store


def test_enabled_provider_routes_only_to_the_selected_pi_provider(tmp_path, monkeypatch):
    app = create_app(Store(tmp_path), run_worker=False)
    app.state.models.catalog = lambda: [{'id': 'gpt-test', 'isDefault': True}]

    def probe(*args):
        if args[0] == 'auth':
            provider = args[3]
            status = 'ready' if provider == 'openrouter' else 'not_ready'
            return SimpleNamespace(returncode=int(status != 'ready'),
                                   stdout=f'{{"provider":"{provider}","status":"{status}"}}'.encode())
        return SimpleNamespace(returncode=0, stdout=(
            b'provider model context max-out thinking images\n'
            b'openrouter vendor/model-v1 128K 8K yes no\n'
            b'anthropic claude-other 128K 8K yes yes\n'
        ))

    monkeypatch.setattr(desk_providers, 'pi_probe', probe)
    inference = Mock(return_value='provider smoke test')
    monkeypatch.setattr(desk_pi, 'run', inference)
    selected_model = 'pi:openrouter:vendor/model-v1'
    question = {'project': 'default', 'thread': 'ws-provider-test', 'question': '테스트', 'model': selected_model}
    url = '/api/study-workspace'
    headers = {'X-Notes-Client': 'local'}
    with TestClient(app, headers=headers) as client:
        assert [m['id'] for m in client.get(url + '/models').json()['models']] == ['gpt-test']
        assert client.post(url + '/ask', json=question).status_code == 400
        inference.assert_not_called()
        assert client.post(url + '/providers', json={'id': 'openrouter', 'enabled': True}).status_code == 200
        models = client.get(url + '/models').json()['models']
        assert [m['id'] for m in models] == ['gpt-test', selected_model]
        assert models[1]['images'] is False
        response = client.post(url + '/ask', json=question)
        assert response.status_code == 200, response.text
        assert response.json()['answer'] == 'provider smoke test'
        assert inference.call_args.args[3] == 'vendor/model-v1'
        assert inference.call_args.kwargs['provider'] == 'openrouter'
        assert client.post(url + '/providers', json={'id': 'openrouter', 'enabled': False}).status_code == 200
        assert client.post(url + '/ask', json=question).status_code == 400
        assert inference.call_count == 1
