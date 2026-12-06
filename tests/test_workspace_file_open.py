import os
from pathlib import Path
from unittest.mock import patch
import pymupdf
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.store import Store
from app import basic_tools,workspace_file_open as module

@pytest.fixture
def setup(tmp_path):
    db=Store(tmp_path);app=FastAPI()
    with db.connect(True) as c:
        c.execute('CREATE TABLE desk_turns(project,thread)');c.execute("INSERT INTO desk_turns VALUES('p','t')")
    basic_tools.install(app,db)
    with pymupdf.open() as doc:
        doc.new_page();pdf=doc.tobytes()
    with db.connect(True) as c:
        c.executemany('INSERT INTO desk_artifacts VALUES(?,1,?,?)',[('a'*32,'../CON:xyz.pdf',pdf),('b'*32,'fake.pdf',b'%PDF-bogus%%EOF')])
    with TestClient(app) as client:yield client,db,pdf


@pytest.mark.parametrize('change',['tamper','hardlink'])
def test_invalid_cache_never_launches(setup,change):
    c,db,raw=setup
    url='/api/study-workspace/artifacts/'+'a'*32+'/open';body=dict(app='edge',project='p',thread='t')
    with patch.object(module,'installed',return_value={'edge':('Edge',Path('edge.exe'))}),patch.object(module,'trusted',return_value=True),patch.object(module.subprocess,'Popen') as launch:
        assert c.post(url,json=body).status_code==200
        path=Path(launch.call_args.args[0][-1]);launch.reset_mock()
        if change=='tamper':path.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
        else:os.link(path,db.root/'second.pdf')
        for app in ('edge','reveal'):
            assert c.post(url,json=body|{'app':app}).status_code==409
        launch.assert_not_called()


def test_ego_fixed_installation():
    exe=Path(r'C:\Program Files\Citro Labs\ego lite\Application\ego.exe')
    with patch.object(module,'trusted',side_effect=lambda p:p==exe):
        assert module.installed()=={'ego':('ego lite',exe)}


def test_scope_and_format(setup):
    c,db,_=setup
    with patch.object(module,'installed',return_value={'edge':('Edge',Path('edge.exe'))}),patch.object(module,'trusted',return_value=True),patch.object(module.subprocess,'Popen') as launch:
        for key,app,p,t,code in [('a','edge','q','t',404),('a','edge','p','other',404),('b','edge','p','t',415),('a','cmd.exe','p','t',400)]:
            assert c.post('/api/study-workspace/artifacts/'+key*32+'/open',json=dict(app=app,project=p,thread=t)).status_code==code
        launch.assert_not_called();assert not (db.root/'artifact-open').exists()


def test_copy_and_reveal(setup):
    c,db,raw=setup
    with patch.object(module,'installed',return_value={'edge':('Edge',Path('edge.exe'))}),patch.object(module,'trusted',return_value=True),patch.object(module.subprocess,'Popen') as launch:
        apps=c.get('/api/study-workspace/file-apps').json();assert apps==dict(default='edge',apps=[dict(id='edge',label='Edge')])
        for app in ('default','reveal'):
            res=c.post('/api/study-workspace/artifacts/'+'a'*32+'/open',json=dict(app=app,project='p',thread='t'));assert res.status_code==200,res.text
            args=launch.call_args.args[0];path=Path(args[-1]);assert path.is_relative_to(db.root/'artifact-open') and path.name.startswith('PDF-') and path.read_bytes()==raw;assert launch.call_args.kwargs['shell'] is False
            if app=='reveal':assert args[:-1]==[str(module.EXPLORER),'/select,']
        assert launch.call_args_list[0].args[0][-1]==launch.call_args_list[1].args[0][-1]
        assert len(list((db.root/'artifact-open').glob('*.pdf')))==1
        assert db.one('SELECT data FROM desk_artifacts WHERE id=?',('a'*32,))['data']==raw
