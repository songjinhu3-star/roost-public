import threading
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import desk_pi
from app.main import create_app
from app.store import Store


@pytest.fixture
def desk(tmp_path):
    store=Store(tmp_path)
    app=create_app(store,False)
    app.state.models.catalog=lambda:[{'id':'gpt-test','isDefault':True}]
    with TestClient(app,headers={'X-Notes-Client':'local'}) as client:
        yield store,client


def test_fork_keeps_shared_attachment_until_last_owner(desk):
    store,client=desk
    with store.connect(True) as db:
        turn=db.execute("INSERT INTO desk_turns VALUES('default','ws-original','question','answer')").lastrowid
        db.execute("INSERT INTO desk_originals(turn,name,raw) VALUES(?,'notes.txt',?)",(turn,b'original'))
    url='/api/study-workspace/projects/default'
    fork=client.post(url+'/fork',json={'thread':'ws-original','turn_id':turn}).json()['thread']
    assert len(store.all('SELECT id FROM desk_original_data'))==1
    store.execute('DELETE FROM desk_turns WHERE rowid=?',(turn,))
    history=client.get(url+'/turns',params={'thread':fork,'limit':40}).json()
    assert history[0]['originals']==[{'name':'notes.txt','slot':0}]
    assert store.one('SELECT raw FROM desk_originals')['raw']==b'original'
    store.execute('DELETE FROM desk_turns WHERE thread=?',(fork,))
    assert not store.all('SELECT id FROM desk_original_data')


def test_bot_deletion_cancels_active_run_and_preserves_other_threads(desk,monkeypatch):
    store,client=desk
    key=client.post('/api/personal/apps',json={'kind':'bot','name':'test','value':'test'}).json()['id']
    thread='bot-'+key
    url='/api/personal/apps/'+key
    client.post(url+'/bind',json={'project':'default'}).raise_for_status()
    for project in ('default','another'):
        store.execute('INSERT INTO desk_turns VALUES(?,?,?,?)',(project,thread,'old','reply'))
    store.execute("INSERT INTO desk_turns VALUES('default','other','retain','reply')")
    path='/api/personal/bots/'+key+'/default'
    client.post(path+'/memory',json={'op':'set','key':'note','value':'private'}).raise_for_status()
    client.post(path+'/schedules',json={'at':'12:00','prompt':'task'}).raise_for_status()
    entered=threading.Event()
    def infer(root,owner,prompt,model,images,cancelled,*args,**kwargs):
        import time
        entered.set()
        for _ in range(200):
            if cancelled():break
            time.sleep(.02)
        return 'late'
    monkeypatch.setattr(desk_pi,'run',infer)
    request={'question':'hi','thread':thread}
    client.post('/api/study-workspace/runs/'+str(uuid4()),json=request).raise_for_status()
    assert entered.wait(3)
    assert client.delete(url).status_code==409
    client.delete(url+'?confirm_history=true').raise_for_status()
    assert store.all('SELECT thread FROM desk_turns')==[{'thread':'other'}]
    for table in ('bot_notes','personal_bots','desk_run_labels','bot_schedules'):
        assert not store.all('SELECT * FROM '+table)
    assert client.post('/api/study-workspace/runs/'+str(uuid4()),json=request).status_code==404


def test_terminal_metadata_shared_without_resurrecting_closed_tabs(desk):
    store,client=desk
    key=str(uuid4())
    url='/api/remote-terminal-tabs/default'
    row={'id':key,'task':key,'folder':''}
    client.post(url,json=row).raise_for_status()
    client.post(url+'/title',json={'task':key,'title':'terminal test'}).raise_for_status()
    assert client.get(url).json()[0]['title']=='terminal test'
    client.post(url,json={'id':key,'closed':True}).raise_for_status()
    assert client.post(url,json=row).json() is None
    assert client.get(url).json()==[]


def test_queue_cancel_removes_staged_files(desk,monkeypatch):
    store,client=desk
    release=threading.Event()
    monkeypatch.setattr(desk_pi,'run',lambda *a,**kw: (release.wait(5),'ok')[1])
    path='/api/study-workspace/runs/'
    try:
        for i in range(2):
            client.post(path+str(uuid4()),json={'thread':str(i),'question':'wait'}).raise_for_status()
        key=str(uuid4())
        client.post(path+key,json={'thread':'next','question':'wait','files':[{'name':'test.txt','data':'YWJj'}]}).raise_for_status()
        assert client.get(path+key).json()['stage']=='실행 대기 중'
        assert 'YWJj' not in store.one('SELECT body FROM desk_pending WHERE run=?',(key,))['body']
        assert store.one('SELECT raw FROM desk_run_files WHERE run=?',(key,))['raw']==b'abc'
        client.post(path+key+'/stop').raise_for_status()
        assert not store.one('SELECT raw FROM desk_run_files WHERE run=?',(key,))
    finally:
        release.set()

def test_paged_messages_and_project_summary(desk):
    store,client=desk
    with store.connect(True) as db:
        db.executemany("INSERT INTO desk_turns VALUES('default','bot-chief',?,?)",[(str(i),'answer'+str(i)) for i in range(45)])
    url='/api/personal/bots/chief/default/messages'
    recent=client.get(url).json()
    assert recent['more'] and len(recent['turns'])==40
    older=client.get(url,params={'before':recent['turns'][0]['id']}).json()
    assert [t['question'] for t in older['turns']]==['0','1','2','3','4']
    project='/api/study-workspace/projects/default'
    summary=client.get(project+'/threads').json()
    assert len(summary)==1 and 'answer' not in summary[0]
    assert client.get(project+'/threads',params={'q':'answer2'}).json()==['bot-chief']
    page=client.get(project+'/turns',params={'thread':'bot-chief','limit':3}).json()
    assert [row['question'] for row in page]==['42','43','44']


def test_oversize_request_rejected_before_queue(desk):
    store,client=desk
    key=str(uuid4())
    response=client.post('/api/study-workspace/runs/'+key,json={'question':'sample'},headers={'Content-Length':str(57*1024*1024)})
    assert response.status_code==413 and not store.all('SELECT * FROM desk_pending')
