from fastapi.testclient import TestClient

from app.main import create_app
from app.store import Store


def test_settings_persist_and_report_disabled_dependencies(tmp_path):
    url = '/api/study-workspace/harness'
    headers = {'X-Notes-Client': 'local'}
    with TestClient(create_app(Store(tmp_path), run_worker=False), headers=headers) as client:
        assert len(client.get(url).json()) == 7
        assert client.post(url, json={'id':'review', 'enabled':'false'}).status_code == 400
        assert client.post(url, json={'id':'review', 'enabled':False}).is_success
        assert client.post('/api/study-workspace/pi-extensions', json={
            'id':'desk_skills.mjs', 'enabled':False}).is_success
    with TestClient(create_app(Store(tmp_path), run_worker=False), headers=headers) as client:
        items = {item['id']:item for item in client.get(url).json()}
        assert items['review']['enabled'] is False
        assert len(items['team-review']['missing']) == 2
        assert items['skill-hook']['missing'] == ['작업 스킬']
