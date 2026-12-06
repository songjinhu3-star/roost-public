"""Daily bot tasks use the ordinary durable run queue; saved times are Korea Standard Time."""
import datetime as dt
import json
import logging
import re
import threading
from uuid import NAMESPACE_URL, uuid4, uuid5

from fastapi import HTTPException

KST=dt.timezone(dt.timedelta(hours=9))

def next_due(at,now):
    hour,minute=map(int,at.split(':'))
    candidate=now.astimezone(KST).replace(hour=hour,minute=minute,second=0,microsecond=0)
    return int((candidate if candidate>now else candidate+dt.timedelta(days=1)).timestamp())

def install(app,store):
    with store.connect(True) as db:
        db.execute('CREATE TABLE IF NOT EXISTS bot_schedules(id TEXT PRIMARY KEY,bot TEXT,project TEXT,at TEXT,prompt TEXT,due INTEGER)')
        if 'last_run' not in [row[1] for row in db.execute('PRAGMA table_info(bot_schedules)')]:
            db.execute('ALTER TABLE bot_schedules ADD COLUMN last_run TEXT')
        db.execute('CREATE TRIGGER IF NOT EXISTS bot_schedule_cleanup AFTER DELETE ON personal_apps BEGIN DELETE FROM bot_schedules WHERE bot=OLD.id; END')
    @app.post('/api/personal/bots/{bot}/{project}/schedules')
    def add(bot:str,project:str,body:dict):
        at=body.get('at');prompt=body.get('prompt')
        if not isinstance(at,str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',at) or not isinstance(prompt,str) or not 1<=len(prompt.strip())<=3000:
            raise ValueError('시간과 작업 내용을 확인하세요.')
        with store.connect(True) as db:
            if not db.execute('SELECT 1 FROM personal_bots WHERE project=? AND thread=?',(project,'bot-'+bot)).fetchone():
                raise ValueError('봇을 먼저 열어 주세요.')
            key=uuid4().hex
            db.execute('INSERT INTO bot_schedules(id,bot,project,at,prompt,due) VALUES(?,?,?,?,?,?)',(key,bot,project,at,prompt.strip(),next_due(at,dt.datetime.now(KST))))
        return {'id':key}
    @app.delete('/api/personal/bots/{bot}/{project}/schedules/{key}')
    def remove(bot:str,project:str,key:str):
        store.execute('DELETE FROM bot_schedules WHERE bot=? AND project=? AND id=?',(bot,project,key))
        return {'ok':True}

def tick(store,start,now):
    for job in store.all('SELECT * FROM bot_schedules WHERE due<=? ORDER BY due LIMIT 32',(int(now.timestamp()),)):
        run=str(uuid5(NAMESPACE_URL,f"lecture-bot-schedule/{job['id']}/{job['due']}"))
        row=store.one('SELECT body FROM bot_appearance WHERE id=?',(job['bot'],))
        options=json.loads(row['body']) if row else {}
        try:
            start(run,{'project':job['project'],'course':'@workspace','thread':'bot-'+job['bot'],'question':job['prompt'],'model':options.get('model',''),'effort':options.get('effort','')})
        except HTTPException as err:
            if err.status_code in (404,409):continue
            raise
        store.execute('UPDATE bot_schedules SET last_run=?,due=? WHERE id=? AND due=?',(run,next_due(job['at'],now),job['id'],job['due']))

def start_worker(app,store):
    stop=threading.Event()
    def loop():
        while not stop.wait(10):
            try:tick(store,app.state.start_bot_run,dt.datetime.now(KST))
            except Exception:logging.exception('Bot schedule dispatch failed')
    worker=threading.Thread(target=loop,daemon=True,name='bot-schedules');worker.start()
    return stop,worker
