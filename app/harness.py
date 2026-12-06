"""Application-wide settings captured when an agent starts a turn."""
import json
from pathlib import Path


def catalog():
    return json.loads(Path(__file__).with_name('harness_catalog.json').read_text('utf8'))


def settings(store):
    rows = store.all('SELECT id,enabled FROM harness_settings') if store else []
    overrides = {row['id']: bool(row['enabled']) for row in rows}
    return {item['id']: overrides.get(item['id'], True) for item in catalog()}


def routes(app, store):
    store.execute('CREATE TABLE IF NOT EXISTS harness_settings(id TEXT PRIMARY KEY, enabled INTEGER NOT NULL)', ())

    @app.get('/api/study-workspace/harness')
    def get():
        from .pi_switches import switches, specs
        enabled = settings(store)
        installed = {row['id'] for row in switches(store) if row['enabled']}
        extensions = specs()
        items = catalog()
        labels = {item['id']: item['label'] for item in items}
        result = []
        for item in items:
            required_tools = set(item.get('tools', []))
            if item['id'] != 'subagents':
                required_tools.add('delegate_team' if item['group'] == 'orchestration' else 'read_skill')
            dependencies = [s for s in extensions if required_tools.intersection(s['tools'])]
            missing = [s.get('name') or s['entry'] for s in dependencies if s['entry'] not in installed]
            parents = item.get('requires', [])
            if item['id'] == 'team-review':
                parents = ['delegation', 'review']
            missing.extend(labels[key] for key in parents if not enabled[key])
            result.append(dict(item, enabled=enabled[item['id']], missing=missing))
        return result

    @app.post('/api/study-workspace/harness')
    def update(body: dict):
        key, enabled = body.get('id'), body.get('enabled')
        if key not in [item['id'] for item in catalog()] or type(enabled) is not bool:
            raise ValueError('설정 항목과 값을 확인하세요.')
        store.execute('INSERT OR REPLACE INTO harness_settings VALUES(?,?)', (key, int(enabled)))
        return get()
