from fastapi.testclient import TestClient
from app import desk_pi
from app.main import create_app
from app.store import Store


def test_apps_memory_bot_and_isolation(tmp_path,monkeypatch):
    app=create_app(Store(tmp_path),run_worker=False)
    app.state.models.catalog=lambda:[{'id':'gpt-test','isDefault':True}]
    with TestClient(app,headers={'X-Notes-Client':'local'}) as c:
        def add(kind,name,value):
            result=c.post('/api/personal/apps',json=dict(kind=kind,name=name,value=value))
            assert result.status_code==200,result.text
            return '/api/personal/apps/'+result.json()['id']
        a=add('html','counter','<button>+1</button>')
        b=add('html','other','<h1>Other</h1>')
        doc=c.get(a+'/html')
        assert 'sandbox allow-scripts;' in doc.headers['content-security-policy']
        assert 'spaceData' in doc.text
        assert c.post(a+'/data',json={'value':{'count':3}}).is_success
        assert c.get(a+'/data').json()=={'value':{'count':3}}
        assert c.get(b+'/data').json()=={'value':None}
        assert c.post('/api/personal/apps',json={'kind':'web','name':'bad','value':'javascript:alert(1)'}).status_code==400
        assert c.delete(a).is_success and c.get(a+'/html').status_code==404
        assert c.get(a+'/data').json()=={'value':None}
        assert c.get('/api/personal/local-sessions').status_code==404
        bot=add('bot','Editor','Use short headings')
        owner={'project':'default','thread':'ws-test'}
        assert c.post(bot+'/bind',json=owner).is_success
        assert c.post('/api/study-workspace/memory',json={'body':'I prefer metric units'}).is_success
        def model(root,owner,prompt,*args,**kwargs):
            assert 'I prefer metric units' in prompt
            assert ('Use short headings' in prompt)==(owner[1]=='ws-test')
            return 'ok'
        monkeypatch.setattr(desk_pi,'run',model)
        for tid in ['ws-test','ws-other']:
            assert c.post('/api/study-workspace/ask',json={'thread':tid,'question':'hello'}).json()['answer']=='ok'


def test_bot_group_delegate_and_profile(tmp_path,monkeypatch):
    from app.pi_learning import Tools
    from types import SimpleNamespace

    store=Store(tmp_path)
    app=create_app(store,run_worker=False)
    with TestClient(app,headers={'X-Notes-Client':'local'}) as c:
        def create(name,members):
            return c.post('/api/personal/apps',json={'kind':'bot','name':name,'value':'review','members':members})
        editor=create('editor',[]).json()['id']
        leader=create('team',[editor]).json()['id']
        assert create('broken',['missing']).status_code==400
        assert len(c.get('/api/personal/apps').json())==2
        thread='bot-'+leader
        assert c.post(f'/api/personal/apps/{leader}/bind',json={'project':'default','thread':thread}).is_success
        assert c.post(f'/api/personal/apps/{leader}/profile',json={'name':'revised','guide':'recheck','members':[editor]}).is_success
        assert store.one('select guide from personal_bots where thread=?',(thread,))['guide']=='recheck'
        rows=c.get('/api/personal/apps').json()
        assert next(row for row in rows if row['id']==leader)['members']==[editor]
        tools=Tools(store,'default',thread,[],[],[],lambda _: None)
        tools.session=SimpleNamespace(run_id='test-run',cancelled=lambda:False)
        tools.members={editor:{'id':editor,'name':'editor','value':'edit'}}
        tools.delegate_model=('model','openai-codex','medium')
        calls=[]
        def invoke(*args):
            calls.append(args)
            return 'reviewed',{},b''
        monkeypatch.setattr(desk_pi,'invoke',invoke)
        request={'member':editor,'task':'review this'}
        first=tools.dispatch('delegate_bot',request,tmp_path)
        assert 'reviewed' in first[0]['text']
        assert tools.dispatch('delegate_bot',request,tmp_path)==first
        assert len(calls)==1

        assert tools.dispatch('bot_memory',{'op':'set','key':'style','value':'short'},tmp_path)
        assert 'short' in tools.dispatch('bot_memory',{'op':'list'},tmp_path)[0]['text']
        from app import bot_runtime
        assert bot_runtime.notes(store,('another-project',thread))=={}
        assert bot_runtime.notes(store,('default','bot-'+editor))=={}
        assert bot_runtime.recovered(store,('default',thread),'test-run')[0]['state']=='done'
        def partial(work,model,provider,effort,system,task,*rest):
            if task=='retry':raise ValueError('temporary failure')
            return 'checked',{},b''
        monkeypatch.setattr(desk_pi,'invoke',partial)
        group={'jobs':[{'member':editor,'task':'keep'},{'member':editor,'task':'retry'}]}
        outputs=tools.dispatch('delegate_team',group,tmp_path)
        assert 'checked' in outputs[0]['text'] and 'failed' in outputs[1]['text']
        calls.clear()
        monkeypatch.setattr(desk_pi,'invoke',invoke)
        retry=tools.dispatch('delegate_team',group,tmp_path)
        assert len(calls)==1 and calls[0][5]=='retry'
        assert 'checked' in retry[0]['text'] and 'reviewed' in retry[1]['text']
        calls.clear()
        group['reviewer']=editor
        reviewed=tools.dispatch('delegate_team',group,tmp_path)
        assert len(calls)==1 and 'checked' in calls[0][5] and 'reviewed' in calls[0][5]
        assert '"phase": "review"' in reviewed[-1]['text']
        assert tools.dispatch('delegate_team',group,tmp_path)==reviewed
        assert len(calls)==1

        tools.allow_subagents=True
        leaf_jobs={'jobs':[{'role':'proofreader','task':'spot errors'}]}
        def nested(work,model,provider,effort,system,task,images,cancelled,*extension_args):
            if extension_args:
                extensions,names,handle=extension_args
                assert names==['spawn_subagents'] and extensions[0].is_file()
                return handle('spawn_subagents',leaf_jobs,work)[0]['text'],{},b''
            return 'leaf finished',{},b''
        monkeypatch.setattr(desk_pi,'invoke',nested)
        assert 'leaf finished' in tools.dispatch('delegate_bot',{'member':editor,'task':'split the task'},tmp_path)[0]['text']
        tools.members={}
        assert 'leaf finished' in tools.dispatch('spawn_subagents',leaf_jobs,tmp_path)[0]['text']


def test_bot_room_profile_art_and_sections(tmp_path):
    app=create_app(Store(tmp_path),run_worker=False)
    with TestClient(app,headers={'X-Notes-Client':'local'}) as c:
        assert c.post('/api/personal/bot-sections',json={'name':'팀'}).is_success
        assert c.get('/api/personal/bot-sections').json()==['팀']
        settings={'shape':'star','color':'magenta','model':'demo','section':'팀','browser':False}
        item=c.post('/api/personal/apps',json={'kind':'bot','name':'editor','value':'edit','options':settings}).json()
        key=item['id']
        assert c.post('/api/personal/apps/'+key+'/bind',json={'project':'default'}).is_success
        room=c.get('/api/personal/bots/'+key+'/default').json()
        assert room['options']['shape']=='star' and room['options']['browser'] is False
        assert room['links']==[] and room['turns']==[] and room['folder'].endswith('drafts')
        assert c.post('/api/personal/bots/'+key+'/appearance',json={'compute':'yes'}).status_code==400

        from app import bot_schedule
        import datetime as dt
        sched=c.post(f'/api/personal/bots/{key}/default/schedules',json={'at':'09:00','prompt':'check'}).json()['id']
        db=app.state.store
        now=dt.datetime(2030,1,2,9,1,tzinfo=bot_schedule.KST)
        db.execute('UPDATE bot_schedules SET due=? WHERE id=?',(int(now.timestamp())-60,sched))
        fired=[]
        bot_schedule.tick(db,lambda run,body:fired.append((run,body)),now)
        bot_schedule.tick(db,lambda run,body:fired.append((run,body)),now)
        assert len(fired)==1 and fired[0][1]['thread']=='bot-'+key
        assert c.delete(f'/api/personal/bots/{key}/default/schedules/{sched}').is_success
