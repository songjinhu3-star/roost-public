import base64
import json
import threading
import time
import uuid

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app import desk_pi
from app.agent_session import AgentSession
from app.main import create_app
from app.store import Store
from app.study_workbook import WorkbookToolError
from app.pi_learning import Tools


def test_live_panel_events_and_recovered_checkpoint(tmp_path,monkeypatch):
    store=Store(tmp_path)
    web_id=str(uuid.uuid4())
    app=create_app(store,run_worker=False)
    app.state.models.catalog=lambda:[{'id':'gpt-test','isDefault':True}]
    requested=threading.Event()
    released=threading.Event()
    def model(root,owner,prompt,model,images,cancelled,effort,tools):
        if 'follow up' in prompt:
            assert 'source pages 2-4' in prompt
            return 'continued'
        tools('open_terminal',{},None)
        tools('open_browser',{'url':'https://example.com'},None)
        context=json.loads(tools('web_panel',{'op':'state'},None)[0]['text'])
        assert context['tab_at_submission']['id']==web_id
        tools('web_panel',{'op':'reload'},None)
        tools('work_checkpoint',{'note':'source pages 2-4'},None)
        requested.set()
        assert released.wait(5)
        return 'done'
    monkeypatch.setattr(desk_pi,'run',model)
    with TestClient(app,headers={'X-Notes-Client':'local'}) as c:
        url='/api/study-workspace/runs/'+str(uuid.uuid4())
        body={'thread':'ws-one','question':'open both panels','web_context':{'id':web_id,'host':'example.com'}}
        assert c.post(url,json=body).json()['state']=='running'
        try:
            assert requested.wait(5)
            state=c.get(url).json()
            assert state['state']=='running'
            assert [p['panel'] for p in state['panels']]==['terminal','browser','web-action']
            assert json.loads(state['panels'][-1]['url'])=={'id':web_id,'op':'reload'}
            assert c.get(url).json()['panels']==state['panels']
        finally:
            released.set()
        for _ in range(100):
            if c.get(url).json()['state']=='done':break
            time.sleep(.02)
        assert c.get(url).json()['browser_url']=='https://example.com'
        answer=c.post('/api/study-workspace/ask',json={**body,'question':'follow up'})
        assert answer.json()['answer']=='continued'


def test_custom_pdf_reopens_with_its_original_inputs(tmp_path,monkeypatch):
    from app import workbench_tool, pdf_versions
    store=Store(tmp_path)
    create_app(store,run_worker=False)
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((50,70),'Custom layout')
        raw=pdf.tobytes()
    received=[]
    def render(source,inputs):
        received.append((source,inputs))
        return {'ok':True,'status':'ok','stdout':'','outputs':{'layout.pdf':raw} if source!='verify' else {}}
    monkeypatch.setattr(workbench_tool,'run_python',render)
    def tools():
        t=Tools(store,'default','thread',[],[],[],lambda _:None)
        t.agent_workbench=True
        t.current_files=[]
        return t
    first=tools()
    (tmp_path/'source.txt').write_text('original',encoding='utf8')
    def call(t,**cmd):
        return workbench_tool.dispatch(t,{'query':json.dumps(cmd)},tmp_path)
    (tmp_path/'layout.py').write_text('layout',encoding='utf8')
    ref=call(first,op='run',source_file='layout.py',drafts=['source.txt'])['candidates'][0]['ref']
    call(first,op='verify',ref=ref,source='verify')
    call(first,op='select',ref=ref)
    with store.connect(True) as db:
        turn=db.execute("INSERT INTO desk_turns VALUES('default','thread','q','a')").lastrowid
        key,name,data=first.art
        db.execute('INSERT INTO desk_artifacts VALUES(?,?,?,?)',(key,turn,name,data))
        db.execute('INSERT INTO desk_pdf_edits VALUES(?,?)',(key,first.record))
    (tmp_path/'source.txt').write_text('later revision',encoding='utf8')
    second=tools()
    previous=second('previous_pdf',{},tmp_path)
    assert 'layout' in previous[0]['text']
    call(second,op='run',previous=True,source='revised')
    assert received[-1]==('revised',{'source.txt':b'original'})
    assert pdf_versions.latest(store,'default','other') is None

def test_home_agent_can_connect_one_course_on_demand(tmp_path, monkeypatch):
    monkeypatch.setattr('app.classroom_bridge.Client.call', classroom_reply)
    store = Store(tmp_path)
    app = create_app(store, run_worker=False)
    app.state.models.catalog = lambda: [{'id':'gpt-test','isDefault':True}]
    with TestClient(app, headers={'X-Notes-Client':'local'}) as client:
        cid = 'math'
        def model(root, owner, prompt, model, images, cancelled, effort, tools):
            assert not tools.course_ids
            assert cid in tools('classroom',{'op':'courses'},None)[0]['text']
            tools('classroom',{'op':'connect','course':cid},None)
            assert tools.course_ids == (cid,)
            tools('classroom',{'op':'list','course':cid},None)
            return 'connected'
        monkeypatch.setattr(desk_pi,'run',model)
        reply=client.post('/api/study-workspace/ask',json={'thread':'home-test','question':'Use my calculus materials'})
        assert reply.json()['answer']=='connected'


def test_connected_course_limits_general_chat_sources(tmp_path, monkeypatch):
    monkeypatch.setattr('app.classroom_bridge.Client.call', classroom_reply)
    app = create_app(Store(tmp_path), run_worker=False)
    app.state.models.catalog = lambda: [{'id': 'gpt-test', 'isDefault': True}]
    with TestClient(app, headers={'X-Notes-Client': 'local'}) as client:
        math = 'math'
        physics = 'physics'

        def model(root, owner, prompt, model, images, cancelled, effort, tools):
            assert tools.general and tools.materials
            assert tools.course_ids == (math,)
            options = tools('classroom', {'op': 'courses'}, None)[0]['text']
            assert math in options and physics not in options
            with pytest.raises(ValueError):
                tools('classroom', {'op': 'connect', 'course': physics}, None)
            return 'course scoped'

        monkeypatch.setattr(desk_pi, 'run', model)
        body = {'thread': 'ws-connection-test', 'question': 'Use my materials', 'material_course': math}
        assert client.post('/api/study-workspace/ask', json=body).json()['answer'] == 'course scoped'
        assert client.post('/api/study-workspace/ask', json={**body, 'material_course': 'missing'}).status_code == 400


def classroom_reply(self, op, **params):
    rows = [{'id':'math','name':'Calculus'},{'id':'physics','name':'Physics'}]
    if op == 'courses':
        return [r for r in rows if not params['cid'] or r['id']==params['cid']]
    if op in ('tool','catalog'):
        return {}
    if op in ('pool','available_files'):
        return []
    raise AssertionError(op)
