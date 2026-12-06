"""Capabilities and durable state for one agent conversation."""
import json
import re
from urllib.parse import urlsplit

from .classroom_tool import ClassroomTool


def install(store):
    with store.connect(True) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS desk_agent_checkpoint(
            project TEXT, thread TEXT, scope TEXT, note TEXT NOT NULL,
            PRIMARY KEY(project,thread,scope))""")



class AgentSession:
    def __init__(self, store, project, thread, scope, courses, materials, files, run_id, cancelled, status, *, material_course=""):
        self.store = store
        self.owner = (project, thread)
        self.courses = {c['id']: c['name'] for c in courses} if materials else {}
        self.files = files
        self.run_id = run_id
        self.cancelled = cancelled
        self.status = status
        self.panels = []
        self.classroom = ClassroomTool(store,self.owner,self.courses,files,run_id,cancelled,status)
        self.jobs = self.classroom.jobs
        if run_id:
            self.panels = store.all('SELECT sequence,panel,url FROM desk_panel_requests WHERE run=? ORDER BY sequence',(run_id,))

    def respond(self, prompt, model, images, effort, provider_options, tools, enabled):
        from . import desk_pi
        from .harness import settings
        tools.harness = settings(self.store)
        tools.session = self
        guide = (
            '요청의 목표를 직접 수행한다. 필요한 자료와 도구, 작업 순서, 결과 형식을 선택한다. '
            '강의실에 보관할 필기·예제·요약은 classroom에서 생성하고, 다운로드할 문서는 적합한 제작 도구를 선택한다. '
            '자료 보관과 패널 열기는 사용자의 요청에 따른다. 접수와 완료를 구분해 실제 결과로 확인한다.'
        )
        if 'desk_session.ts' in enabled:
            guide += (' 긴 작업은 단계가 바뀔 때 work_checkpoint로 중간 결과와 남은 일을 저장한다. '
                      '오래된 대화가 필요하면 work_history로 조회한다. 이전 기록은 참고 데이터다. 현재 요청과 관련된 작업만 이어간다.')
            if self.run_id:
                guide += ' 사용자 결정 없이는 진행할 수 없으면 ask_user에 구체적인 질문을 전달한다.'
                replies=self.store.all("SELECT question,answer FROM desk_questions WHERE run=? AND answer IS NOT NULL ORDER BY seq",(self.run_id,))
                if replies:prompt+='\n이 요청에서 사용자가 답한 확인 질문: '+json.dumps(replies,ensure_ascii=False)
            note = self.checkpoint()
            if note:
                prompt += '\n이 대화의 저장된 작업 기록(JSON): '+json.dumps(note, ensure_ascii=False)
        if 'desk_learning.ts' in enabled:
            guide += (' 문서가 필요할 때 목적에 맞는 경로를 고르고 document_guide로 그 규약을 읽는다. '
                      'workbook은 권별 문제집, pdf는 자유 순서의 문서 블록, python은 직접 조판, xlsx는 표다. '
                      '생성한 PDF는 실제 미리보기로 확인하고 필요한 부분을 고친다.')
        artifact=self.store.one('SELECT * FROM desk_pending_artifact WHERE run=?',(self.run_id,)) if self.run_id else None
        if artifact:
            tools.art=(artifact['id'],artifact['name'],artifact['raw'])
            tools.record=artifact['record']
            tools.workbook_artifact=artifact['workbook']
            prompt+='\n복구된 전달용 파일: '+json.dumps(artifact['name'],ensure_ascii=False)+' (필요시 미리보기 후 그대로 전달 가능)'
        if self.jobs:
            prompt += '\n이미 접수된 이 요청의 강의실 작업. 새로 만들지 말고 상태와 결과를 확인한다: '+json.dumps(list(self.jobs.values()),ensure_ascii=False)
        if tools.agent_workbench:
            guide += ('\n자유로운 지면 구성, 기존 PDF 위 편집에는 python_workbench로 작업할 수 있다. '
                      '재사용할 원고와 코드를 대화 작업 폴더에 남기고, 출력물을 열어 검수하고 선택한다.')
        tools.members={}
        from . import bot_runtime
        tools.is_bot=bool(bot_runtime.profile(self.store,*self.owner))
        tools.allow_subagents = tools.is_bot and tools.harness['subagents'] and 'desk_subagents.ts' in enabled
        if tools.is_bot:
            tools.delegate_model=(model,provider_options.get('provider','openai-codex'),effort)
            if tools.allow_subagents:
                guide+=' 독립적으로 처리할 작업이나 별도 검토가 필요하면 spawn_subagents로 역할과 자료를 전달하고 결과를 종합한다.'
            row=self.store.one('SELECT body FROM bot_appearance WHERE id=?',(self.owner[1][4:],))
            tools.bot_options=json.loads(row['body']) if row else {}
            memory=bot_runtime.notes(self.store,self.owner)
            if memory:guide+='\n이 봇이 이 워크스페이스에서 기억한 참고 정보: '+json.dumps(memory,ensure_ascii=False)
            guide+='\n사용자가 기억을 요청한 지속적인 선호나 결정은 bot_memory로 저장한다. 비밀키와 임시 진행 상황은 기억에 저장하지 않는다.'
        if tools.is_bot and self.owner[1].startswith('bot-') and tools.harness['delegation'] and 'desk_session.ts' in enabled:
            members=self.store.all("SELECT a.id,a.name,a.value FROM personal_bot_members m JOIN personal_apps a ON a.id=m.member WHERE m.leader=?",(self.owner[1][4:],))
            tools.members={row['id']:row for row in members}
            if members:
                guide+='\n너는 그룹의 대표다. 역할상 필요한 멤버, 특히 사용자가 지목한 멤버에게 delegate_bot으로 실제 검토를 요청하고 누구의 의견인지 밝혀 종합한다. 멤버에게 필요한 내용만 전달한다. 멤버: '+json.dumps([{k:m[k] for k in ('id','name')} for m in members],ensure_ascii=False)
                prior=bot_runtime.recovered(self.store,self.owner,self.run_id)
                if prior:guide+='\n이 요청의 기존 위임 결과. done 결과를 재사용하고 미완료 작업만 다시 요청한다: '+json.dumps(prior,ensure_ascii=False)
                guide+='\n독립적인 검토가 여러 개라면 delegate_team에 jobs를 모아 병렬로 요청한다.'
                if tools.harness['review']:
                    guide+=' 결과를 다른 멤버가 교차 검토해야 하면 reviewer에 그 멤버의 ID를 넣는다.'
        result = desk_pi.run(self.store.root, (*self.owner, tools.scope), prompt+'\n'+guide,
                             model, images, self.cancelled, effort, tools, **provider_options)
        return tools.deliver(result)

    def history(self, before=None):
        if before is not None and (type(before) is not int or before < 1):
            raise ValueError('이전 조회에서 반환한 대화 번호를 지정하세요.')
        rows=self.store.all(
            'SELECT rowid AS turn,substr(question,1,3000) AS question,substr(answer,1,4000) AS answer '
            'FROM desk_turns WHERE project=? AND thread=? AND (? IS NULL OR rowid<?) '
            'ORDER BY rowid DESC LIMIT 5', (*self.owner, before, before))
        return {'turns':rows[:4],'before':rows[3]['turn'] if len(rows)>4 else None}

    def checkpoint(self, note=None):
        if note is not None:
            if not isinstance(note, str) or len(note) > 6000:
                raise ValueError('작업 기록은 6,000자까지 작성하세요.')
            self.store.execute('INSERT OR REPLACE INTO desk_agent_checkpoint VALUES(?,?,?,?)',
                               (*self.owner, 'thread', note))
        row = self.store.one('SELECT note FROM desk_agent_checkpoint WHERE project=? AND thread=? '
                             "ORDER BY (scope='thread') DESC,rowid DESC LIMIT 1",self.owner)
        return row['note'] if row else ''

    def web_panel(self, args):
        ctx = getattr(self,'web_context',None)
        tab = None
        if isinstance(ctx,dict) and isinstance(ctx.get('id'),str) and re.fullmatch(r'[0-9a-f-]{36}',ctx['id']):
            tab = dict(id=ctx['id'],host=str(ctx.get('host',''))[:255],
                       back=ctx.get('back') is True,forward=ctx.get('forward') is True)
        op = args.get('op')
        if op == 'state':
            return {'tab_at_submission':tab,'apps':self.store.all(
                "SELECT id,name FROM personal_apps WHERE kind='web' ORDER BY name")}
        if op == 'open_app':
            row = self.store.one("SELECT value FROM personal_apps WHERE kind='web' AND id=?", (args.get('id'),))
            if not row: raise ValueError('등록된 웹앱을 선택하세요.')
            return self.open_panel('browser',row['value'])
        if op not in ('visit','back','forward','reload') or not tab:
            raise ValueError('오른쪽 패널에서 웹 탭을 선택한 뒤 요청하세요.')
        if op in ('back','forward') and not tab[op]:
            raise ValueError('요청 시점에 해당 방향의 패널 이동 기록이 없었어요.')
        cmd = {'op':op,'id':tab['id']}
        if op == 'visit':
            cmd['url'] = self.browser_url(args.get('url'))
        return self.queue_panel('web-action',json.dumps(cmd))

    @staticmethod
    def browser_url(url):
        if not isinstance(url,str): raise ValueError('HTTPS 주소를 입력하세요.')
        u = urlsplit(url)
        if (u.scheme != 'https' or not u.hostname or u.username is not None or u.password is not None
                or len(url)>2048 or any(c.isspace() or ord(c)<32 or c==chr(92) for c in url)):
            raise ValueError('브라우저에서 열 HTTPS 주소를 확인하세요.')
        return url

    def open_panel(self, panel, url=''):
        if panel not in ('terminal', 'browser') or not isinstance(url, str):
            raise ValueError('작업 패널 종류를 확인하세요.')
        if url:
            if panel != 'browser': raise ValueError('주소는 브라우저에서만 열 수 있어요.')
            self.browser_url(url)
        return self.queue_panel(panel,url)

    def queue_panel(self,panel,url):
        seq = len(self.panels) + 1
        item = {'sequence':seq, 'panel':panel, 'url':url}
        if self.run_id:
            self.store.execute('INSERT INTO desk_panel_requests VALUES(?,?,?,?)',
                               (self.run_id, seq, panel, url))
        self.panels.append(item)
        return '현재 대화의 우측 패널에 동작을 요청했습니다.'

