import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.main import create_app
from app.store import Store
from app.tailnet import TailnetAccess


def test_tailnet_owner_and_origin(tmp_path, monkeypatch):
    monkeypatch.setenv('NOTES_TAILSCALE_HOST', 'pc.example.ts.net')
    monkeypatch.setenv('NOTES_TAILSCALE_LOGIN', 'owner@example.com')
    with TestClient(create_app(Store(tmp_path/'data'), False), base_url='https://pc.example.ts.net') as c:
        assert c.get('/api/study-workspace/projects/default/runs').status_code == 403
        assert c.get('/api/study-workspace/projects/default/runs', headers={'Tailscale-User-Login': 'other@example.com'}).status_code == 403
        owner = {'Tailscale-User-Login': 'owner@example.com'}
        assert c.get('/api/study-workspace/projects/default/runs', headers=owner).status_code == 200
        assert c.get('/api/study-workspace/projects/default/runs', headers={**owner, 'Host': 'evil.example'}).status_code == 403
        assert c.get('/api/study-workspace/projects/default/runs', headers={**owner, 'Host': 'localhost'}).status_code == 403
        assert c.post('/api/auth/logout', headers={**owner, 'Origin': 'https://evil.example', 'X-Notes-Client': 'local'}).status_code == 403
        assert c.post('/api/auth/logout', headers={**owner, 'Origin': 'https://pc.example.ts.net', 'X-Notes-Client': 'local'}).status_code == 200


def test_tailnet_loopback_and_invalid_config(monkeypatch):
    monkeypatch.setenv('NOTES_TAILSCALE_HOST', 'pc.example.ts.net')
    monkeypatch.setenv('NOTES_TAILSCALE_LOGIN', 'owner@example.com')
    gate = TailnetAccess()
    scope = {'type': 'http', 'scheme': 'http', 'path': '/', 'headers': [(b'host', b'127.0.0.1:8765')], 'client': ('127.0.0.1', 1234)}
    assert gate.gate(Request(scope)) is None
    scope['headers'].append((b'x-forwarded-proto', b'https'))
    assert gate.gate(Request(scope)).status_code == 403
    monkeypatch.setenv('NOTES_TAILSCALE_HOST', '*.ts.net')
    with pytest.raises(ValueError): TailnetAccess()
    monkeypatch.setenv('NOTES_TAILSCALE_HOST', '')
    with pytest.raises(ValueError): TailnetAccess()


def test_terminal_gateway_owner_only(tmp_path, monkeypatch):
    monkeypatch.setenv('NOTES_TAILSCALE_HOST', 'notes.example.ts.net')
    monkeypatch.setenv('NOTES_TAILSCALE_LOGIN', 'owner@example.com')
    monkeypatch.setenv('NOTES_TERMINAL_GATEWAY_HOST', 'terminal.example.ts.net')
    owner = {'Tailscale-User-Login': 'owner@example.com'}
    with TestClient(create_app(Store(tmp_path/'data'), False), base_url='https://notes.example.ts.net') as c:
        endpoint = '/api/terminal/gateway'
        assert c.get(endpoint).status_code == 403
        assert c.get(endpoint, headers={'Tailscale-User-Login': 'other@example.com'}).status_code == 403
        assert c.get(endpoint, headers=owner).json() == {'url': 'https://terminal.example.ts.net/guacamole/'}
        monkeypatch.setenv('NOTES_TERMINAL_GATEWAY_HOST', 'terminal.other.ts.net')
        assert c.get(endpoint, headers=owner).json() == {'url': None}
        monkeypatch.delenv('NOTES_TERMINAL_GATEWAY_HOST')
        assert c.get(endpoint, headers=owner).json() == {'url': None}
