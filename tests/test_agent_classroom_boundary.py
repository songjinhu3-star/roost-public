import hashlib
import json
import threading

from fastapi.testclient import TestClient

from app import desk_pi, main
from app.store import Store


def test_old_conversation_reuses_drafts_and_checkpoint_without_reading_courses(tmp_path,monkeypatch):
    store=Store(tmp_path)
    main.create_app(store,run_worker=False)
    owner=('default','old-thread')
    with store.connect(True) as db:
        db.execute('DROP TABLE desk_legacy_drafts')  # Simulate the pre-upgrade schema.
        db.execute("INSERT INTO desk_turns VALUES(?,?,'old question','old answer')",owner)
        db.execute("INSERT INTO desk_thread_course VALUES(?,?,'old-course')",owner)
        db.execute("INSERT INTO desk_agent_checkpoint VALUES(?,?,?,?)",(*owner,'["old-course", true]','resume step 3'))
        db.execute("INSERT INTO desk_docs VALUES('default','handbook','project source')")
        db.execute("INSERT INTO desk_guides VALUES('default','project instruction')")
        db.execute("INSERT INTO desk_projects VALUES('unrelated','default','other')")
        db.execute("INSERT INTO desk_docs VALUES('unrelated','private','other project')")
    directory=hashlib.sha256(json.dumps([*owner,'old-course']).encode()).hexdigest()
    draft=tmp_path/'pi-workspaces'/directory/'drafts'/'old.md'
    draft.parent.mkdir(parents=True)
    draft.write_text('old draft')
    app=main.create_app(store,run_worker=False)
    app.state.models.catalog=lambda:[{'id':'offline','isDefault':True}]
    store.execute("INSERT OR REPLACE INTO desk_pi_switches VALUES('desk_sources.ts',0)")
    def invoke(work,model,provider,effort,system,prompt,images,cancelled,extensions,tools,handler):
        assert work==draft.parent and (work/'old.md').read_text()=='old draft'
        assert handler.general and not handler.materials and not handler.course_ids
        assert 'classroom' not in tools and 'project_notes' in tools
        assert 'resume step 3' in prompt and 'project instruction' in prompt
        docs=json.loads(handler('project_notes',{},work)[0]['text'])['documents']
        assert [item['name'] for item in docs]==['handbook']
        assert 'project source' in handler('project_notes',{'number':docs[0]['number']},work)[0]['text']
        handler('work_checkpoint',{'note':'step 4'},work)
        return 'continued',{},''
    monkeypatch.setattr(desk_pi,'invoke',invoke)
    with TestClient(app,headers={'X-Notes-Client':'local'}) as client:
        result=client.post('/api/study-workspace/ask',json={'thread':owner[1],'question':'continue'})
        assert result.is_success,result.text
        library=client.get('/api/study-workspace/projects/default/library',params={'source':'project','q':'source'}).json()
        assert [row['name'] for row in library]==['handbook']
    assert store.all('SELECT answer FROM desk_turns WHERE project=? AND thread=? ORDER BY rowid',owner)==[
        {'answer':'old answer'},{'answer':'continued'}]
    assert store.one("SELECT note FROM desk_agent_checkpoint WHERE scope='thread'")=={'note':'step 4'}


def test_classroom_recovery_does_not_block_agent(tmp_path,monkeypatch):
    store=Store(tmp_path)
    app=main.create_app(store)
    monkeypatch.setenv('CLASSROOM_PORT','1')
    app.state.models.catalog=lambda:[{'id':'offline','isDefault':True}]
    monkeypatch.setattr(desk_pi,'run',lambda *args,**kwargs:'ready')
    with TestClient(app,headers={'X-Notes-Client':'local'}) as client:
        assert client.get('/api/courses').status_code==503
        assert client.post('/api/study-workspace/ask',json={'question':'hello'}).json()['answer']=='ready'
