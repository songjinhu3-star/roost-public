import json
from types import SimpleNamespace
from unittest.mock import patch
from app.workbench_tool import dispatch

class Empty:
    def all(self,*args):return []

def test_stale_candidate_not_delivered():
    t=SimpleNamespace(agent_workbench=True,general=False,scope='course-math',store=Empty(),pid='p',tid='t',current_files=[],seen=set())
    ok=dict(ok=True,status='ok',stdout='',outputs={'sample.txt':b'example'})
    bad=dict(ok=False,status='deadline',stdout='',outputs={})
    def call(op,**kw):return dispatch(t,{'query':json.dumps(dict(op=op,**kw))})
    with patch('app.workbench_tool.run_python',side_effect=[ok,dict(ok,outputs={}),bad]):
        ref=call('run',source='test')['candidates'][0]['ref']
        assert call('verify',ref=ref,source='test')['ok'];call('select',ref=ref)
        assert t.art[2]==b'example' and not call('run',source='test')['ok'] and t.art is None
        try:call('select',ref=ref)
        except ValueError:pass
        else:raise AssertionError('stale candidate was selected')
