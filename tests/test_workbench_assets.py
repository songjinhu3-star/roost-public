import base64
import re
import sqlite3
from pathlib import Path

import pytest
from app import workbench_assets as assets


class Store:
    def __init__(self):
        self.db=sqlite3.connect(':memory:'); self.db.row_factory=sqlite3.Row
        self.db.executescript('''CREATE TABLE desk_turns(project,thread);
        CREATE TABLE desk_originals(id INTEGER PRIMARY KEY,turn,name,raw);
        CREATE TABLE desk_artifacts(id TEXT PRIMARY KEY,turn,name,data);
        INSERT INTO desk_turns VALUES('p','t'),('p','other'),('other','t');''')
        for i in range(1,4):
            self.db.execute('INSERT INTO desk_originals VALUES(?,?,?,?)',(i,i,'TEST.txt',b'saved'))
            self.db.execute('INSERT INTO desk_artifacts VALUES(?,?,?,?)',(str(i),i,'test.txt',b'artifact'))
        self.db.execute('PRAGMA query_only=ON')
    def all(self,q,args): return self.db.execute(q,args).fetchall()
    def one(self,q,args): return self.db.execute(q,args).fetchone()


def current(name='test.txt',data=b'current'): return {'name':name,'data':base64.b64encode(data).decode()}


def test_opaque_scoped_input_copies():
    s=Store(); files=[current()]; a=assets.WorkbenchAssets(s,'p','t',files); entries=a.inventory(); files.clear()
    assert [v['kind'] for v in entries]==['current','saved','artifact']
    refs=[v['ref'] for v in entries]; assert len(set(refs))==3 and all(len(r)>=32 for r in refs)
    assert a.inputs(refs)=={'test.txt':b'current','TEST (2).txt':b'saved','test (3).txt':b'artifact'}
    for project,thread in [('p','other'),('other','t'),('p','t')]:
        other=assets.WorkbenchAssets(s,project,thread)
        with pytest.raises(ValueError):other.inputs(refs[1:])
        with pytest.raises(ValueError):a.inputs([other.inventory()[0]['ref']])
    for bad in [[refs[0],refs[0]], ['../test.txt'],['1'], [Path('test.txt')], ['https://example.org']]:
        with pytest.raises(ValueError):a.inputs(bad)
    s.db.execute('PRAGMA query_only=OFF');s.db.execute("UPDATE desk_turns SET thread='elsewhere' WHERE rowid=1");s.db.execute('PRAGMA query_only=ON')
    for ref in refs[1:]:
        with pytest.raises(ValueError):a.inputs([ref])


@pytest.mark.parametrize('name',['/tmp/a','../a','C:\\a','a:stream','https://example.org/a','note.URL','shortcut.lnk','CON.txt','a\x00b','a／b','trailing.'])
def test_reject_nonfiles(name):
    s=Store()
    with pytest.raises(ValueError):assets.WorkbenchAssets(s,'p','t',[current(name)])
    a=assets.WorkbenchAssets(s,'p','t')
    with pytest.raises(ValueError):a.stage({name:b'bytes'})


def test_limits_and_atomic_candidates(monkeypatch):
    monkeypatch.setattr(assets,'MAX_FILE',7);monkeypatch.setattr(assets,'MAX_TOTAL',10);s=Store()
    for files in [[current(data=b'x'*8)], [current(),current()], [current()]*13,[dict(name='x',data='!!!!')]]:
        with pytest.raises(ValueError):assets.WorkbenchAssets(s,'p','t',files)
    a=assets.WorkbenchAssets(s,'p','t',[current()]);refs=[x['ref'] for x in a.inventory()]
    with pytest.raises(ValueError):a.inputs(refs)
    first,=a.stage({'report.txt':b'one'}); assert set(first)=={'name','size','ref'}
    with pytest.raises(ValueError):a.stage({'new.txt':b'ab','too.txt':b'1234567'})
    second,=a.stage({'report.txt':b'1234567'}); assert second['name']=='report (2).txt'
    with pytest.raises(ValueError):a.stage({'out':Path('out')})
    for ref in [refs[0],None,'report.txt']:
        with pytest.raises(ValueError):a.select(ref)
    with pytest.raises(ValueError):a.inputs([first['ref']])
    with pytest.raises(ValueError):assets.WorkbenchAssets(s,'p','t').select(first['ref'])
    key,name,raw=a.select(second['ref']);assert re.fullmatch('[0-9a-f]{32}',key) and (name,raw)==('report (2).txt',b'1234567')
    assert s.db.execute('SELECT COUNT(*) FROM desk_artifacts').fetchone()[0]==3
