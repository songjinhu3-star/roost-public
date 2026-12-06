from fastapi import HTTPException

def install(app, store):
    store.execute('CREATE TABLE IF NOT EXISTS desk_code(project TEXT,thread TEXT,name TEXT,body TEXT,rev INTEGER,PRIMARY KEY(project,thread))',())
    def check(project,thread):
        if not all(isinstance(v,str) and 0<len(v)<=80 for v in (project,thread)) or not store.one('SELECT id FROM desk_projects WHERE id=?',(project,)):raise ValueError('대화를 확인하세요.')
    @app.get('/api/study-workspace/practice-code')
    def load(project:str,thread:str):
        check(project,thread)
        return store.one('SELECT name,body,rev FROM desk_code WHERE project=? AND thread=?',(project,thread)) or {'name':'practice.py','body':'','rev':0}
    @app.post('/api/study-workspace/practice-code')
    def save(data:dict):
        project,thread,name,body,rev=[data.get(k) for k in ('project','thread','name','body','rev')];check(project,thread)
        if not isinstance(name,str) or not 1<=len(name.strip())<=120 or any(c in name for c in '/\\\r\n') or not isinstance(body,str) or len(body)>250000 or type(rev)!=int:raise ValueError('파일 이름이나 크기를 확인하세요 (최대 25만 자).')
        with store.connect(True) as db:
            old=db.execute('SELECT rev FROM desk_code WHERE project=? AND thread=?',(project,thread)).fetchone()
            if (old[0] if old else 0)!=rev:raise HTTPException(409,'다른 창에서 저장했어요. 코드를 복사한 후 다시 여세요.')
            db.execute('INSERT OR REPLACE INTO desk_code VALUES(?,?,?,?,?)',(project,thread,name.strip(),body,rev+1))
        return {'rev':rev+1}
