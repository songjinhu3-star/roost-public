import base64
import hashlib
import io
import json
import sqlite3
import unittest
import zipfile
from types import SimpleNamespace

from app.workspace_code_tool import dispatch


class AdapterTests(unittest.TestCase):
    def setUp(self):
        db = self.db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.executescript("CREATE TABLE desk_originals(id INTEGER PRIMARY KEY,turn,name,raw);CREATE TABLE desk_turns(project,thread);INSERT INTO desk_turns VALUES('p','t'),('p','other'),('other','t');")
        self.src = b'print(x+1)\n'
        db.executemany('INSERT INTO desk_originals VALUES(?,?,?,?)', [(i,i,'a.py',self.src) for i in (1,2,3)])
        self.tools = SimpleNamespace(store=SimpleNamespace(one=lambda sql, args: db.execute(sql,args).fetchone()), pid='p', tid='t', art='prior', record='old', seen={1}, current_files=[dict(name='a.py', data=base64.b64encode(self.src).decode())])

    def call(self, **q):
        return dispatch(self.tools, {'query':json.dumps(q)})

    def apply(self, **options):
        args=dict(action='apply', expected_sha256=hashlib.sha256(self.src).hexdigest(), revised='print(x*3)\n', before_cases=[dict(inputs={'x':2},output='3\n')], after_cases=[dict(inputs={'x':2},output='6\n')])
        args.update(options)
        return self.call(**args)

    def unchanged(self):
        self.assertEqual((self.tools.art,self.tools.record,self.tools.seen), ('prior','old',{1}))

    def test_current_inspect_apply(self):
        r=self.call(action='inspect')
        self.assertEqual((r['filename'], r['sha256'],r['source']), ('a.py',hashlib.sha256(self.src).hexdigest(), self.src.decode()))
        self.unchanged()
        self.assertTrue(self.apply(expected_sha256=r['sha256'])['ok'])
        uid,name,blob=self.tools.art
        self.assertRegex(uid,r'^[0-9a-f]{32}$')
        self.assertEqual(name,'code-review.zip')
        self.assertIsNone(self.tools.record)
        self.assertEqual(self.tools.seen,set())
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            self.assertEqual(z.read('revised.py'),b'print(x*3)\n')
        self.assertEqual(base64.b64decode(self.tools.current_files[0]['data']), self.src)

    def test_saved_scope_and_integrity(self):
        self.tools.current_files=[]
        for k in (2,3,4):
            self.assertEqual(self.call(action='inspect',number=k), dict(ok=False,status='attachment_unavailable'))
            self.assertFalse(self.apply(number=k)['ok'])
        self.unchanged()
        r=self.call(action='inspect',number=1)
        self.assertTrue(self.apply(number=1,expected_sha256=r['sha256'])['ok'])
        self.assertEqual(self.db.execute('select raw from desk_originals where id=1').fetchone()[0], self.src)

    def test_rejections_preserve_prior_artifact(self):
        for options in [dict(expected_sha256='bad'),dict(after_cases=[]),dict(revised='while 1: pass'),dict(number=True),dict(number=None)]:
            self.assertFalse(self.apply(**options)['ok'])
            self.unchanged()
        for current in [[],self.tools.current_files*2,[dict(name='a.py',data='!')]]:
            self.tools.current_files=current
            self.assertFalse(self.call(action='inspect')['ok'])
            self.unchanged()
