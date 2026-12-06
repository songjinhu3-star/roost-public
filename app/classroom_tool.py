"""Course-scoped tools available to the agent when a request needs classroom data."""
import base64
import io
import json
import time
from .ai_chat import ChatInterrupted


def wait_for_classroom(store):
    ready=getattr(store,'classroom_ready',None)
    if ready is not None:
        try:
            ready.result()
        except Exception as exc:
            raise ValueError('강의실 복구에 실패했습니다. 서버 로그를 확인하세요.') from exc


class ClassroomTool:
    def __init__(self, store, owner, courses, files, run_id, cancelled, status, *, receipt_table="desk_job_receipts"):
        self.receipt_table = receipt_table
        self.store, self.owner, self.courses = store, owner, courses
        self.files, self.run_id = files, run_id
        self.cancelled, self.status = cancelled, status
        self.jobs = {}
        if run_id:
            for row in store.all(f'SELECT receipt FROM {self.receipt_table} WHERE run=?',(run_id,)):
                item = json.loads(row['receipt'])
                self.jobs[item['job']] = item

    def __call__(self, args):
        wait_for_classroom(self.store)
        op = args.get('op')
        if op == 'courses':
            return [{'id':cid, 'name':name} for cid,name in self.courses.items()]
        cid = args.get('course')
        if not cid and len(self.courses) == 1:
            cid = next(iter(self.courses))
        if cid not in self.courses:
            raise ValueError('이 요청에서 사용 가능한 과목을 선택하세요.')
        client = self.store.classroom_client
        args = dict(args,course=cid)
        if op == 'save':
            name, raw = self.attachment(args)
            files = [dict(name=name,data=base64.b64encode(raw).decode())]
            args.pop('saved_attachment', None)
            args['attachment'] = 1
        else:
            files = []
        if op == 'wait_file':
            return self.wait(lambda:client.call('file_status',cid=cid,file=args.get('file')),
                             ('pending','processing'),'강의자료 추출 대기 중')
        if op == 'wait':
            return self.wait(lambda:self(dict(args,op='status')),('queued','running','cancelling'),'강의실 작업 결과 대기 중')
        result = client.call('tool',args=args,courses=self.courses,run=self.run_id,files=files)
        if op == 'create':
            jid = result['job_id']
            item = {'course':cid,'job':jid,'kind':args['kind']}
            self.jobs[jid] = item
            if self.run_id:
                self.store.execute('INSERT OR IGNORE INTO desk_job_receipts VALUES(?,?,?,?)',
                    (self.run_id,json.dumps(args,sort_keys=True),json.dumps(item),json.dumps(result)))
        return result
    def attachment(self,args):
        index = args.get('attachment')
        saved = args.get('saved_attachment')
        if (index is None) == (saved is None):
            raise ValueError('현재 첨부 순번 또는 이전 첨부 ID 하나를 지정하세요.')
        if index is not None:
            if type(index) is not int or not 1 <= index <= len(self.files):
                raise ValueError('이번 메시지의 첨부를 선택하세요.')
            f = self.files[index-1]
            name, raw = f['name'], base64.b64decode(f['data'], validate=True)
        else:
            if type(saved) is not int or saved < 1:
                raise ValueError('이전 첨부 ID를 확인하세요.')
            row = self.store.one('SELECT f.name,f.raw FROM desk_originals f JOIN desk_turns t ON t.rowid=f.turn '
                                 'WHERE t.project=? AND t.thread=? AND f.id=?', (*self.owner, saved))
            if not row:
                raise ValueError('이 대화에 저장된 첨부를 선택하세요.')
            name, raw = row['name'], row['raw']
        return name, raw

    def wait(self, read, active, label):
        self.status(label)
        while not self.cancelled():
            row = read()
            if row['status'] not in active:
                return row
            time.sleep(.5)
        raise ChatInterrupted()
