import json
from types import SimpleNamespace
import pytest
from app import workbench_tool as api
from app.pi_learning import Tools

class Assets:
 def inputs(self,refs):return {'강의 원본.pdf':b'pdf','input_01.pdf':b'other'}
 def stage(self,outputs):return []

def setup():return SimpleNamespace(agent_workbench=True,bench=Assets(),bench_latest=set(),bench_verified=set(),art=('old',),record=None,seen=set())

def test_selected_draft_and_nonascii_names(tmp_path,monkeypatch):
 t=setup();(tmp_path/'풀이 원고.json').write_bytes(b'{}');seen={}
 def runner(code,files):seen.update(files);return dict(ok=True,status='ok',outputs={},stdout='')
 monkeypatch.setattr(api,'run_python',runner);api.dispatch(t,{'query':json.dumps(dict(op='run',source='pass',drafts=['풀이 원고.json']))},tmp_path)
 assert seen=={'input_02.pdf':b'pdf','input_01.pdf':b'other','input_03.json':b'{}'} and t.art is None
 for n in ['../escape.json','x.py','C:/secret.txt']:
  with pytest.raises(ValueError):api.dispatch(t,{'query':json.dumps(dict(op='run',source='pass',drafts=[n]))},tmp_path)

def test_legacy_probe_cannot_deliver(tmp_path):
 t=Tools(None,'p','t',[],[],[],lambda _:None);t.agent_workbench=True;t.art=('old','old.pdf',b'probe');(tmp_path/'probe.json').write_text('{"type":"pdf_overlay"}')
 t('make_document',{'file':'probe.json'},tmp_path);answer,art,_=t.deliver('미완료');assert not art and '/artifacts/' not in answer
