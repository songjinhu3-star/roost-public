from fastapi.testclient import TestClient
from app.main import create_app
from app.store import Store

def test_independent_entry(tmp_path):
    app = create_app(Store(tmp_path), run_worker=False)
    with TestClient(app) as client:
        assert client.get('/api/health').json()['app'] == 'roost'
        assert 'data-roost-app' in client.get('/').text
        assert not app.state.store.one("SELECT name FROM sqlite_master WHERE name='courses'")
