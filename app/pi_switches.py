import json
from pathlib import Path

def specs():return json.loads(Path(__file__).with_name('pi_extensions.json').read_text('utf8'))
def switches(store,removed=False):
    overrides={r['entry']:r['enabled'] for r in store.all('SELECT entry,enabled FROM desk_pi_switches')} if store else {}
    labels={'desk_pi_tools.ts':('원고 편집','이 대화의 원고 읽기·저장·부분 수정'),'desk_learning.ts':('학습 문서 도구','출처 검색·원본 확인·PDF 및 엑셀 생성·미리보기')}
    return [dict(id=s['entry'],name=s.get('name') or labels.get(s['entry'],(s['entry'],''))[0],description=s.get('description') or labels.get(s['entry'],('',', '.join(s['tools'])))[1],enabled=(overrides.get(s['entry'],s.get('enabled_by_default',s['entry'] in labels))==1)) for s in specs() if (overrides.get(s['entry'])==-1)==removed]
def routes(app,store):
    from . import harness
    harness.routes(app,store)
    store.execute('CREATE TABLE IF NOT EXISTS desk_pi_switches(entry TEXT PRIMARY KEY,enabled INTEGER NOT NULL)',())
    row=store.one('SELECT body FROM desk_settings WHERE id=1')
    legacy=json.loads(row['body']) if row else {}
    for key in ('sources','records'):
        store.execute('INSERT OR IGNORE INTO desk_pi_switches VALUES(?,?)',(f'desk_{key}.ts',int(legacy.get(key,True))))
    @app.get('/api/study-workspace/pi-extensions')
    def extensions():return switches(store)
    @app.get('/api/study-workspace/pi-extensions/removed')
    def removed():return switches(store,removed=True)
    @app.post('/api/study-workspace/pi-extensions')
    def toggle(body:dict):
        key=body.get('id'); action=body.get('action','toggle')
        if key not in [s['entry'] for s in specs()]:raise ValueError('등록된 확장을 확인하세요.')
        if action=='remove' and body.get('confirmed') is True:
            store.execute('INSERT OR REPLACE INTO desk_pi_switches VALUES(?,-1)',(key,))
        elif action=='restore':
            store.execute('UPDATE desk_pi_switches SET enabled=0 WHERE entry=? AND enabled=-1',(key,))
        elif action=='toggle' and type(body.get('enabled')) is bool:
            with store.connect(True) as db:
                changed=db.execute('INSERT INTO desk_pi_switches VALUES(?,?) ON CONFLICT(entry) DO UPDATE SET enabled=excluded.enabled WHERE desk_pi_switches.enabled!=-1',(key,int(body['enabled']))).rowcount
                if not changed:raise ValueError('삭제된 확장은 먼저 다시 추가하세요.')
        else:raise ValueError('요청을 확인하세요.')
        return switches(store)
