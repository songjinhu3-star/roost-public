import sqlite3
import threading
from contextlib import closing
from unittest.mock import patch

import pytest
from fastapi import FastAPI

from app import desk_runs


@pytest.mark.parametrize('failure', ['insert', 'thread'])
def test_next_run_can_start_after_startup_failure(tmp_path, failure):
    class Store:
        def connect(self, write=False):
            db = sqlite3.connect(tmp_path / 'runs.db')
            db.row_factory = sqlite3.Row
            return db

        def one(self, sql, values):
            with closing(self.connect()) as db:
                return db.execute(sql, values).fetchone()

        def execute(self, sql, values):
            with closing(self.connect()) as db, db:
                db.execute(sql, values)

    store = Store()
    store.execute('CREATE TABLE desk_turns (answer TEXT)', ())
    app = FastAPI()
    finished = threading.Event()
    desk_runs.install(app, store, lambda *args: finished.set(), {})
    start = next(r.endpoint for r in app.routes if r.name == 'start')
    key = '00000000-0000-4000-8000-000000000001'
    if failure == 'insert':
        store.execute("CREATE TRIGGER fail_insert BEFORE INSERT ON desk_pending BEGIN SELECT RAISE(ABORT,'start failed'); END", ())
        with pytest.raises(sqlite3.IntegrityError):
            start(key, {})
        assert store.one('SELECT state FROM desk_runs WHERE id=?',(key,)) is None
        store.execute('DROP TRIGGER fail_insert', ())
    else:
        with patch.object(threading.Thread, 'start', side_effect=RuntimeError('start failed')):
            with pytest.raises(RuntimeError):
                start(key, {})
    if failure == 'thread':
        assert store.one('SELECT state FROM desk_runs WHERE id=?', (key,))['state'] == 'failed'
    assert start('00000000-0000-4000-8000-000000000002', {}) == {'state': 'running'}
    assert finished.wait(2)


import json
import shutil
import subprocess
from pathlib import Path

from app.desk_trace import drafts, trace


def test_korean_draft_round_trip(tmp_path):
    node = shutil.which('node')
    if not node:
        pytest.skip('Node.js is required for the Pi extension')
    source = Path(__file__).resolve().parents[1] / 'app' / 'desk_pi_tools.ts'
    module = tmp_path / 'tool.mjs'
    module.write_text(source.read_text('utf-8'), encoding='utf-8')
    before = drafts(tmp_path)
    script = '''
import install from './tool.mjs';
let run;
install({registerTool(tool) { run = arg => tool.execute('test', arg); }});
const file = '대학화학 3주차.md';
await run({op:'write', file, text:'원래 문장'});
await run({op:'edit', file, old:'원래', text:'바뀐'});
const listed = await run({op:'list'});
const read = await run({op:'read', file});
console.log(JSON.stringify([listed.content[0].text, read.content[0].text]));
'''
    result = subprocess.run([node, '--input-type=module', '-e', script], cwd=tmp_path,
                            capture_output=True, encoding='utf-8', check=True)
    assert json.loads(result.stdout) == ['대학화학 3주차.md', '바뀐 문장']
    changes = trace('', [], before, drafts(tmp_path))['diffs']
    assert changes[0]['name'] == '대학화학 3주차.md'
    assert '+바뀐 문장' in changes[0]['diff']


def test_course_search_returns_numbered_pdf_source_from_lazy_rows(tmp_path):
    from app.pi_learning import Tools

    page = dict(id='page-34', kind='material', course='컴퓨터 프로그래밍',
                file_id='lecture-7', name='프로그래밍.pdf', location='PDF 34쪽',
                text='리스트는 여러 값을 순서대로 담습니다.')
    refs = []
    tools = Tools(None, 'project', 'thread', lambda: [page], refs, [], lambda _: None)
    for _ in range(2):
        reply = tools('course_search', {'query': '리스트'}, tmp_path)
        sources = json.loads(reply[0]['text'])
        assert sources == refs and len(refs) == 1
        assert (refs[0]['number'], refs[0]['file_id'], refs[0]['location']) == (1, 'lecture-7', 'PDF 34쪽')
