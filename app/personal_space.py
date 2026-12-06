"""Personal app registrations and storage."""
import json
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import HTTPException
from fastapi.responses import HTMLResponse


def validate_app(body):
    kind, name, value = (body.get(k) for k in ('kind','name','value'))
    if kind not in ('html','bot','web') or not isinstance(name,str) or not 1<=len(name.strip())<=60:
        raise ValueError('종류와 이름(60자 이내)을 확인하세요.')
    limit = {'html':2_000_000,'bot':8000,'web':2048}[kind]
    if not isinstance(value,str) or not value.strip() or len(value.encode())>limit:
        raise ValueError('내용이나 파일 크기를 확인하세요.')
    if kind=='web':
        url=urlsplit(value)
        if url.scheme!='https' or not url.hostname or url.username or url.password or any(c.isspace() or ord(c)<32 or c==chr(92) for c in value):
            raise ValueError('외부 HTTPS 주소를 입력하세요.')
    return kind,name.strip(),value


def register_app(store,body,key=None):
    kind,name,value=validate_app(body)
    key=key or uuid4().hex
    store.execute('INSERT OR IGNORE INTO personal_apps VALUES(?,?,?,?)',(key,kind,name.strip(),value))
    return {'id':key}



def set_members(db,key,members):
    if not isinstance(members,list) or len(members)>16 or any(not isinstance(m,str) for m in members):
        raise ValueError('멤버를 16명 이내로 선택하세요.')
    db.execute('DELETE FROM personal_bot_members WHERE leader=?',(key,))
    for member in dict.fromkeys(members):
        if member==key or not db.execute("SELECT 1 FROM personal_apps WHERE id=? AND kind='bot'",(member,)).fetchone():
            raise ValueError('목록에 있는 다른 봇을 선택하세요.')
        db.execute('INSERT INTO personal_bot_members VALUES(?,?)',(key,member))


def validated_options(body):
    if not isinstance(body,dict):raise ValueError("봇 설정을 확인하세요.")
    options={}
    for k,limit in [('shape',32),('color',32),('section',60),('model',180),('effort',12)]:
        value=body.get(k,'')
        if not isinstance(value,str) or len(value)>limit:raise ValueError('봇 설정 값을 확인하세요.')
        options[k]=value
    if options['section'].strip()=='미분류':options['section']=''
    for flag in ('browser','compute'):
        value=body.get(flag,True)
        if type(value) is not bool:raise ValueError('도구 설정을 확인하세요.')
        options[flag]=value
    return json.dumps(options,ensure_ascii=False)


def routes(app, store):
    with store.connect(True) as db:
        db.execute("CREATE TABLE IF NOT EXISTS personal_apps(id TEXT PRIMARY KEY,kind TEXT,name TEXT,value TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS personal_app_data(app TEXT PRIMARY KEY,body TEXT NOT NULL)")
        db.execute("CREATE TRIGGER IF NOT EXISTS personal_app_data_cleanup AFTER DELETE ON personal_apps BEGIN DELETE FROM personal_app_data WHERE app=OLD.id; END")
        db.execute("CREATE TABLE IF NOT EXISTS personal_bots(project TEXT,thread TEXT,name TEXT,guide TEXT,PRIMARY KEY(project,thread))")

        db.execute('CREATE TABLE IF NOT EXISTS bot_draft_cleanup(bot TEXT,folder TEXT,PRIMARY KEY(bot,folder))')
        db.execute('CREATE TABLE IF NOT EXISTS bot_bindings(project TEXT,thread TEXT,bot TEXT,PRIMARY KEY(project,thread))')
        db.execute("""INSERT OR IGNORE INTO bot_bindings
            SELECT b.project,b.thread,min(a.id) FROM personal_bots b JOIN personal_apps a
            ON a.kind='bot' AND a.name=b.name AND a.value=b.guide WHERE b.thread NOT LIKE 'bot-%'
            GROUP BY b.project,b.thread HAVING count(*)=1""")
        db.execute('CREATE TABLE IF NOT EXISTS personal_bot_members(leader TEXT,member TEXT,PRIMARY KEY(leader,member))')
        db.execute('CREATE TRIGGER IF NOT EXISTS personal_members_cleanup AFTER DELETE ON personal_apps BEGIN DELETE FROM personal_bot_members WHERE leader=OLD.id OR member=OLD.id; END')
        from . import bot_runtime
        bot_runtime.install(db)
        db.execute("CREATE TABLE IF NOT EXISTS bot_sections(name TEXT PRIMARY KEY)")
        db.execute("CREATE TABLE IF NOT EXISTS bot_appearance(id TEXT PRIMARY KEY,body TEXT NOT NULL)")
        db.execute("CREATE TRIGGER IF NOT EXISTS bot_appearance_cleanup AFTER DELETE ON personal_apps BEGIN DELETE FROM bot_appearance WHERE id=OLD.id; END")

        db.execute("""CREATE TRIGGER IF NOT EXISTS bind_existing_bot BEFORE INSERT ON personal_bots
            WHEN NEW.thread LIKE 'bot-%' AND NEW.thread!='bot-chief' AND NOT EXISTS(
            SELECT 1 FROM personal_apps WHERE id=substr(NEW.thread,5) AND kind='bot')
            BEGIN SELECT RAISE(ABORT,'deleted bot'); END""")

    from . import bot_schedule
    from . import bot_roster
    bot_roster.install(app,store)
    bot_schedule.install(app,store)

    @app.get('/api/personal/apps')
    def apps():
        items=store.all("SELECT id,kind,name,CASE WHEN kind='web' THEN value END AS url,CASE WHEN kind='bot' THEN value END AS guide FROM personal_apps ORDER BY rowid")

        members={}
        for row in store.all('SELECT leader,member FROM personal_bot_members ORDER BY rowid'):
            members.setdefault(row['leader'],[]).append(row['member'])
        looks={row['id']:json.loads(row['body']) for row in store.all('SELECT id,body FROM bot_appearance')}
        return [dict(item,members=members.get(item['id'],[]),options=looks.get(item['id'],{})) for item in items]

    @app.get('/api/personal/bot-sections')
    def bot_sections():
        return [r['name'] for r in store.all('SELECT name FROM bot_sections ORDER BY rowid')]

    @app.post('/api/personal/bot-sections')
    def add_section(body:dict):
        name=body.get('name')
        if not isinstance(name,str) or not 1<=len(name.strip())<=60:raise ValueError('섹션 이름을 확인하세요.')
        if name.strip()=='미분류':raise ValueError('다른 섹션 이름을 입력하세요.')
        store.execute('INSERT OR IGNORE INTO bot_sections VALUES(?)',(name.strip(),))
        return {'ok':True}

    @app.get('/api/personal/bots/{key}/{project}/messages')
    def messages(key:str,project:str,before:int|None=None,after:int=0):
        sql="""SELECT t.rowid AS id,t.question,t.answer,a.id AS artifact,a.name AS filename FROM desk_turns t LEFT JOIN desk_artifacts a ON a.turn=t.rowid WHERE t.project=? AND t.thread=? AND t.rowid>?"""
        args=[project,'bot-'+key,after]
        if before is not None:
            sql+=' AND t.rowid<?'
            args.append(before)
        rows=store.all(sql+(' ORDER BY t.rowid LIMIT 41' if after else ' ORDER BY t.rowid DESC LIMIT 41'),args)
        return {'turns':rows[:40] if after else rows[:40][::-1], 'more':len(rows)>40}

    @app.get('/api/personal/bots/{key}/{project}')
    def bot_view(key:str,project:str,compact:bool=False,profile:bool=False):
        owner=(project,'bot-'+key)
        look=store.one('SELECT body FROM bot_appearance WHERE id=?',(key,))
        turns=[] if profile else messages(key,project)['turns'] if compact else store.all('SELECT t.rowid AS id,t.question,t.answer,a.id AS artifact,a.name AS filename FROM desk_turns t LEFT JOIN desk_artifacts a ON a.turn=t.rowid WHERE t.project=? AND t.thread=? ORDER BY t.rowid',owner)
        import hashlib
        legacy=store.one('SELECT scope FROM desk_legacy_drafts WHERE project=? AND thread=?',owner)
        work_key=hashlib.sha256(json.dumps([*owner,legacy['scope'] if legacy else '@workspace'],ensure_ascii=False).encode()).hexdigest()
        workdir=store.root/'pi-workspaces'/work_key/'drafts'
        return_folder=str(workdir)
        run=store.one("SELECT r.id,l.question FROM desk_runs r JOIN desk_run_labels l ON l.run=r.id WHERE l.project=? AND l.thread=? AND r.state IN ('running','waiting','queued') ORDER BY (r.state='waiting') DESC,(r.state='running') DESC,r.rowid LIMIT 1",owner)
        links=store.all("SELECT DISTINCT p.url FROM desk_panel_requests p JOIN desk_run_labels l ON l.run=p.run WHERE l.project=? AND l.thread=? AND p.panel='browser' ORDER BY p.rowid DESC",owner)
        usage=store.one("""SELECT COUNT(*) calls,coalesce(sum(json_extract(d.data,'$.usage.input_tokens')),0) inputs,
            coalesce(sum(json_extract(d.data,'$.usage.output_tokens')),0) outputs,coalesce(sum(json_extract(d.data,'$.usage.cache_read')),0) cached
            FROM desk_trace d JOIN desk_turns t ON d.turn=t.rowid WHERE t.project=? AND t.thread=? AND json_type(d.data,'$.usage')='object'""",owner)
        schedules=store.all('SELECT id,at,prompt,due,last_run,(SELECT state FROM desk_runs WHERE id=last_run) last_state,(SELECT answer FROM desk_turns WHERE rowid=(SELECT turn_id FROM desk_runs WHERE id=last_run)) last_answer FROM bot_schedules WHERE bot=? AND project=? ORDER BY at',(key,project))
        outputs=store.all('SELECT a.id AS artifact,a.name AS filename FROM desk_artifacts a JOIN desk_turns t ON t.rowid=a.turn WHERE t.project=? AND t.thread=? ORDER BY a.turn',owner) if profile else []
        return {'outputs':outputs,'schedules':schedules,'usage':{'calls':usage['calls'],'tokens':usage['inputs']+usage['outputs'],'hit':round(100*usage['cached']/max(usage['inputs'],1))},'links':[row['url'] for row in links],'options':json.loads(look['body']) if look else {},'memory':bot_runtime.notes(store,owner),'turns':turns,'run':run,'folder':return_folder}

    @app.post('/api/personal/bots/{key}/{project}/memory')
    def bot_note(key:str,project:str,body:dict):
        return bot_runtime.remember(store,(project,'bot-'+key),body)

    @app.post('/api/personal/bots/{key}/appearance')
    def appearance(key:str,body:dict):
        if key!='chief' and not store.one("SELECT id FROM personal_apps WHERE id=? AND kind='bot'",(key,)):
            raise HTTPException(404)
        store.execute('INSERT OR REPLACE INTO bot_appearance VALUES(?,?)',(key,validated_options(body)))
        return {'ok':True}

    @app.post('/api/personal/apps')
    def register(body:dict):
        if body.get('kind')=='bot' and (body.get('members') or 'options' in body):
            kind,name,guide=validate_app(body)
            key=uuid4().hex
            with store.connect(True) as db:
                db.execute('INSERT INTO personal_apps VALUES(?,?,?,?)',(key,kind,name,guide))
                set_members(db,key,body.get('members',[]))
                db.execute('INSERT INTO bot_appearance VALUES(?,?)',(key,validated_options(body.get('options',{}))))
            return {'id':key}
        return register_app(store,body)

    @app.post('/api/personal/apps/{key}/profile')
    def profile(key:str,body:dict):
        _,name,guide=validate_app({'kind':'bot','name':body.get('name'),'value':body.get('guide')})
        with store.connect(True) as db:
            if not db.execute("UPDATE personal_apps SET name=?,value=? WHERE kind='bot' AND id=?",(name,guide,key)).rowcount:
                raise HTTPException(404)
            if 'options' in body:db.execute('INSERT OR REPLACE INTO bot_appearance VALUES(?,?)',(key,validated_options(body['options'])))
            if 'members' in body:set_members(db,key,body['members'])
            db.execute('UPDATE personal_bots SET name=?,guide=? WHERE thread=?',(name,guide,'bot-'+key))
        return {'ok':True}

    @app.delete('/api/personal/apps/{key}')
    def remove(key:str,confirm_history:bool=False):
        if key == 'chief':
            raise HTTPException(400,'Chief는 삭제할 수 없습니다.')
        if not confirm_history and store.one("SELECT 1 FROM personal_apps WHERE kind='bot' AND id=?",(key,)):
            raise HTTPException(409,'봇의 모든 대화와 첨부 삭제를 확인하세요.')
        thread='bot-'+key
        with app.state.deleting_bot(thread), store.connect(True) as db:
            bot=db.execute("SELECT 1 FROM personal_apps WHERE id=? AND kind='bot'",(key,)).fetchone()
            if bot:
                import hashlib
                owners=db.execute("""SELECT p.project,coalesce(c.scope,'@workspace') FROM personal_bots p
                    LEFT JOIN desk_legacy_drafts c USING(project,thread) WHERE p.thread=?""",(thread,)).fetchall()
                for project,scope in owners:
                    folder=hashlib.sha256(json.dumps([project,thread,scope],ensure_ascii=False).encode()).hexdigest()
                    db.execute('INSERT OR IGNORE INTO bot_draft_cleanup VALUES(?,?)',(key,folder))
                db.execute("DELETE FROM personal_bots WHERE (project,thread) IN (SELECT project,thread FROM bot_bindings WHERE bot=?)",(key,))
                db.execute("DELETE FROM bot_bindings WHERE bot=?",(key,))
                runs="SELECT run FROM desk_run_labels WHERE thread=?"
                for table in ('desk_pending','desk_job_receipts','desk_pending_artifact','desk_panel_requests','desk_browser_open'):
                    db.execute(f'DELETE FROM {table} WHERE run IN ({runs})',(thread,))
                db.execute(f'DELETE FROM desk_runs WHERE id IN ({runs})',(thread,))
                db.execute('DELETE FROM desk_refs WHERE turn_id IN (SELECT rowid FROM desk_turns WHERE thread=?)',(thread,))
                for table in ('desk_run_labels','bot_notes','bot_assignments','desk_turns','personal_bots',
                              'desk_thread_course','desk_legacy_drafts','desk_archive','desk_thread_meta','desk_agent_checkpoint','desk_code'):
                    db.execute(f'DELETE FROM {table} WHERE thread=?',(thread,))
            db.execute('DELETE FROM personal_apps WHERE id=?',(key,))
        import re,shutil
        parent=store.root/'pi-workspaces'
        for row in store.all('SELECT folder FROM bot_draft_cleanup WHERE bot=?',(key,)):
            name=row['folder']
            path=parent/name
            if not re.fullmatch('[0-9a-f]{64}',name) or parent.resolve()!=parent or path.resolve()!=parent/name:
                raise ValueError('봇 작업 폴더 경로를 확인하세요.')
            if path.exists():
                shutil.rmtree(path)
            store.execute('DELETE FROM bot_draft_cleanup WHERE bot=? AND folder=?',(key,name))
        return {'ok':True}

    @app.get('/api/personal/apps/{key}/html')
    def html(key:str):
        row=store.one("SELECT value FROM personal_apps WHERE id=? AND kind='html'",(key,))
        if not row: raise HTTPException(404)
        # Set up the per-app data bridge before any app script runs.
        import re
        bridge="""<script>window.spaceData=Object.freeze({load:()=>callSpaceData('load'),save:v=>callSpaceData('save',v)});
        function callSpaceData(op,value){return new Promise((resolve,reject)=>{
          const channel=new MessageChannel();const timer=setTimeout(()=>{channel.port1.close();reject(Error('저장소 연결 시간 초과'));},10000);
          channel.port1.onmessage=e=>{clearTimeout(timer);channel.port1.close();if(e.data.error)reject(Error(e.data.error));else resolve(e.data.value);};
          parent.postMessage({spaceToken:location.hash.slice(1),op,value},'*',[channel.port2]);
        });}</script>"""
        source=re.sub(r'^\s*<!doctype[^>]*>', '',row['value'],count=1,flags=re.I)
        return HTMLResponse('<!doctype html>'+bridge+source)

    @app.get('/api/personal/apps/{key}/data')
    def app_data(key:str):
        row=store.one("SELECT body FROM personal_app_data WHERE app=?",(key,))
        return {'value':json.loads(row['body']) if row else None}

    @app.post('/api/personal/apps/{key}/data')
    def save_data(key:str,body:dict):
        value=json.dumps(body.get('value'),ensure_ascii=False,allow_nan=False)
        if len(value.encode())>1_000_000: raise ValueError('앱별 저장 공간은 1 MB예요.')
        with store.connect(True) as db:
            if not db.execute("SELECT 1 FROM personal_apps WHERE id=? AND kind='html'",(key,)).fetchone():
                raise HTTPException(404)
            db.execute("INSERT OR REPLACE INTO personal_app_data VALUES(?,?)",(key,value))
        return {'ok':True}

    @app.post('/api/personal/apps/{key}/bind')
    def bind(key:str,body:dict):
        project,thread=body.get('project'),body.get('thread','bot-'+key)
        if isinstance(thread,str) and thread.startswith('bot-') and thread!='bot-'+key:
            raise ValueError('봇 대화가 일치하지 않아요.')
        with store.connect(True) as db:
            bot=db.execute("SELECT name,value FROM personal_apps WHERE id=? AND kind='bot'",(key,)).fetchone()
            if key=='chief' and thread=='bot-chief':
                bot={'name':'Chief','value':'개인 봇 팀의 대표다. 사용자와 한국어로 대화하고, 사용자가 봇 생성을 요청하면 create_personal_bot으로 이름과 구체적인 역할 지침을 등록한다. 다른 봇이 일을 마쳤다고 추측하지 않는다.'}
            if not bot or not isinstance(thread,str) or not 1<=len(thread)<=80 or not db.execute('SELECT id FROM desk_projects WHERE id=?',(project,)).fetchone():
                raise ValueError('봇과 대화를 확인하세요.')
            db.execute('INSERT OR REPLACE INTO personal_bots VALUES(?,?,?,?)',(project,thread,bot['name'],bot['value']))
            db.execute('INSERT OR REPLACE INTO bot_bindings VALUES(?,?,?)',(project,thread,key))
        return {'ok':True,'thread':thread}
