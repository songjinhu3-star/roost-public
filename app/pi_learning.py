import json,re,base64
from . import basic_tools,pdf_versions as pv
from .desk_knowledge import public
from .answer_sources import retrieve
from .workbook_pdf import source_image,GUIDE
from . import study_workbook, workbook_sources

def text(v):return {'type':'text','text':v if isinstance(v,str) else json.dumps(v,ensure_ascii=False)}
def image(b):return {'type':'image','mimeType':'image/png','data':base64.b64encode(b).decode()}
class Tools:
 def __init__(self,store,pid,tid,rows,evidence,imgs,status,scope=None,course_ids=()):
  self.scope=scope
  self.course_ids=tuple(course_ids)
  self.workbook_artifact=None
  self.store,self.pid,self.tid,self.rows,self.refs,self.imgs,self.status=store,pid,tid,rows,evidence,imgs,status;self.art=self.record=self.snap=self.old=None;self.seen=set();self.count=0
 def __call__(self,name,a,work):
  previous=self.art
  result=self.dispatch(name,a,work)
  run=getattr(getattr(self,'session',None),'run_id',None)
  if run and previous is not self.art:
   if self.art:
    self.store.execute('INSERT OR REPLACE INTO desk_pending_artifact VALUES(?,?,?,?,?,?)',
                       (run,*self.art,self.record,self.workbook_artifact))
   else:
    self.store.execute('DELETE FROM desk_pending_artifact WHERE run=?',(run,))
  return result
 def dispatch(self,name,a,work):
  self.count+=1
  if self.count>100:raise ValueError('한 요청의 도구 한도를 넘었어요.')
  if name=='spawn_subagents':
   from .bot_runtime import subagents
   return [text(row) for row in subagents(self,work,a.get('jobs'))]
  if name in ('delegate_bot','delegate_team','bot_memory'):
   from . import bot_runtime
   if name=='bot_memory':
    return [text(bot_runtime.remember(self.store,(self.pid,self.tid),a))]
   jobs=[a] if name=='delegate_bot' else a.get('jobs')
   if name=='delegate_team' and a.get('reviewer') is not None:
    if not getattr(self,'harness',{}).get('review',True):
     raise study_workbook.WorkbookToolError('하네스 관리에서 후속 교차 검토가 꺼져 있어요.')
    return [text(result) for result in bot_runtime.delegate_review(self,work,jobs,a['reviewer'])]
   return [text(result) for result in bot_runtime.delegate(self,work,jobs)]
  if name in ('install_space_app','create_personal_bot'):
   from uuid import NAMESPACE_URL, uuid5
   from .personal_space import register_app
   label=a.get('name')
   run=getattr(self.session,'run_id',None)
   is_bot=name=='create_personal_bot'
   kind='bot' if is_bot else 'html'
   namespace='space-bot' if is_bot else 'space-app'
   key=uuid5(NAMESPACE_URL,f'{namespace}/{run}/{label}').hex if run else None
   result=register_app(self.store,{'kind':kind,'name':label,'value':a.get('guide' if is_bot else 'html')},key)
   return [text(dict(result,name=label,location='스페이스'))]
  if name=='document_guide':
   guides={'workbook':study_workbook.GUIDE,
           'pdf':GUIDE+' JSON 원고는 {type:"pdf",title,blocks,style}. desk_file로 저장 후 make_document(file)로 만들고 preview_pdf(page)로 검수한다. 이전 판은 previous_pdf로 열고 previous:true를 쓴다.',
           'xlsx':'desk_file로 {type:"xlsx",title,rows:[[...]]} JSON 원고를 쓴 뒤 make_document(file)로 생성한다.',
           'python':'python_workbench에서 원본 입력을 선택하고 원하는 지면을 작성한다. run 후 후보를 verify, select하고 PDF를 preview_pdf로 확인한다. 다음 편집은 previous_pdf 후 run(previous:true,source:수정 코드)로 보존된 입력을 재사용한다.'}
   if a.get('query') not in guides:raise study_workbook.WorkbookToolError('workbook, pdf, python, xlsx 중 하나를 지정하세요.')
   return [text(guides[a['query']])]
  if name=='course_catalog':
   self.status('강의자료 목록 확인 중')
   return [text([{'file':key,**entry} for key,entry in workbook_sources.catalog(self.store,self.course_ids).items()])]
  if name=='course_read':
   self.status('강의자료 원문 확인 중')
   try:
    start=a.get('start',1)
    result,pages=workbook_sources.read(self.store,self.course_ids,a.get('file'),start,a.get('end',start))
   except ValueError as error:
    raise study_workbook.WorkbookToolError(str(error)) from error
   return [text(result),*[image(page) for page in pages]]
  if name=='python_workbench':
   from .workbench_tool import dispatch
   return [text(dispatch(self,a,work))]
  if name=='merge_csv':
   import uuid
   from .workspace_data import merge_csv_to_xlsx
   self.status('CSV 병합·엑셀 검수 중')
   if 'first_id' in a or 'second_id' in a:
    ids=(a.get('first_id'),a.get('second_id'))
    if any(type(k)!=int or k<=0 for k in ids) or ids[0]==ids[1]:raise ValueError('서로 다른 첨부 번호 2개를 지정하세요.')
    rows=[self.store.one('SELECT f.name,f.raw FROM desk_originals f JOIN desk_turns t ON t.rowid=f.turn WHERE t.project=? AND t.thread=? AND f.id=? AND length(f.raw)<=2097152',(self.pid,self.tid,k)) for k in ids]
    if not all(rows):raise ValueError('이 대화에서 사용할 수 있는 CSV 2개가 필요합니다.')
    files=[(r['name'],r['raw']) for r in rows]
   else:
    rows=[f for f in getattr(self,'current_files',[]) if f['name'].lower().endswith('.csv')]
    if len(rows)!=2 or any(len(f['data'])>2796204 for f in rows):raise ValueError('이번 메시지에 2 MiB 이하 CSV 2개를 첨부하세요.')
    files=[(f['name'],base64.b64decode(f['data'],validate=True)) for f in rows]
   filename,raw=merge_csv_to_xlsx(*files,date_column=a.get('date_column'),amount_column=a.get('amount_column'));self.art=(uuid.uuid4().hex,filename,raw);self.record=None;self.seen.clear();return [text('엑셀 생성 및 재열기 검수 완료: '+filename)]
  if name=='official_source':
   import os
   from .workspace_research import _DOCUMENTS,fetch_official_source
   enabled=os.environ.get('NOTES_OFFICIAL_READER')=='1'
   if not a.get('url'):return [text({'network_enabled':enabled,'documents':['https://'+h+p for h,p in sorted(_DOCUMENTS)]})]
   self.status('공식 출처 원문 확인 중')
   return [text(fetch_official_source(a['url'],network_enabled=enabled))]
  if name=='workspace_wasm':
   from .workspace_wasm import run_wasm
   encoded=a.get('query');self.status('격리된 WebAssembly 계산 중')
   if not isinstance(encoded,str) or len(encoded)>5464:raise ValueError('4 KiB 이하의 모듈만 지원합니다.')
   return [text(run_wasm(base64.b64decode(encoded,validate=True)))]
  if name=='review_code':
   from .workspace_code_tool import dispatch
   self.status('첨부 코드 확인·수정 검산 중')
   return [text(dispatch(self,a))]
  if name=='workspace_compute':
   from .workspace_compute import run_code
   self.status('정수 계산·검산 중')
   return [text(run_code('python-subset',a.get('query')))]
  if name=='workspace_assets':
   from .workspace_assets import inventory
   return [text(inventory(self.store,self.pid,self.tid))]
  if name=='thread_attachment':
   from .thread_files import lookup
   self.status('이 대화의 이전 첨부 확인 중');return lookup(self.store,self.pid,self.tid,a)
  if name=='ask_user':
   from .ai_chat import ChatInterrupted
   question=a.get('question')
   run=self.session.run_id
   if not run or not isinstance(question,str) or not 0<len(question.strip())<=1500:raise ValueError('질문을 확인하세요.')
   with self.store.connect(True) as db:
    if not db.execute("UPDATE desk_runs SET state='waiting' WHERE id=? AND state='running'",(run,)).rowcount:raise ChatInterrupted()
    db.execute("INSERT INTO desk_questions SELECT ?,coalesce(max(seq),0)+1,?,NULL FROM desk_questions WHERE run=?",(run,question.strip(),run))
   raise ChatInterrupted()
  if name in ('web_panel','open_browser','open_terminal','work_checkpoint','work_history','classroom'):
   try:
    if name=='web_panel':return [text(self.session.web_panel(a))]
    if name=='work_history':return [text(self.session.history(a.get('before')))]
    if name=='work_checkpoint':
     note=self.session.checkpoint(a.get('note'))
     if self.session.run_id and a.get('note') is not None:
      self.store.execute('INSERT OR REPLACE INTO desk_run_checkpoint VALUES(?,?)',(self.session.run_id,note))
     return [text({'note':note})]
    if name=='classroom':
     from .classroom_tool import wait_for_classroom
     wait_for_classroom(self.store)
     self.status('강의실 자료와 작업 확인 중')
     if getattr(self,'general',False) and a.get('op') in ('courses','connect'):
      bound=getattr(self,'material_course','')
      if bound:
       if a['op']=='connect' and a.get('course')!=bound:
        raise ValueError('입력창에서 연결한 과목의 자료를 사용하세요.')
       return [text(self.session.classroom({'op':'courses'}) if a['op']=='courses' else {'id':bound,'name':self.session.courses[bound]})]
      if a['op']=='courses':
       from .classroom_bridge import courses
       return [text(courses(self.store))]
      from .classroom_bridge import courses
      row=next(iter(courses(self.store,a.get('course'))),None) if a.get('course') else None
      if not row: raise ValueError('연결할 과목을 확인하세요.')
      if self.session.run_id:
       self.store.execute('UPDATE desk_run_labels SET course=? WHERE run=?',(row['id'],self.session.run_id))
      self.session.courses.clear()
      self.session.courses[row['id']]=row['name']
      self.course_ids=(row['id'],)
      self.materials=True
      from .answer_sources import pool
      self.rows=lambda:[dict(item,course=row['name']) for item in pool(self.store,row['id'])]
      return [text(row)]
     return [text(self.session.classroom(a))]
    panel='browser' if name=='open_browser' else 'terminal'
    return [text(self.session.open_panel(panel, a.get('url','')))]
   except ValueError as error:
    raise study_workbook.WorkbookToolError(str(error)) from error
  self.status({'practice_history':'예제 풀이 기록 조회 중','project_notes':'프로젝트 자료 조회 중','make_document':'문서 생성 중','preview_pdf':'PDF 페이지 확인 중','source_page':'원본 페이지 확인 중','course_search':'과목 자료 검색 중','previous_pdf':'이전 PDF 확인 중'}[name]);resolve=lambda ref:source_image(self.store,ref)
  if name=='practice_history':
   if getattr(self,'general',False) and not getattr(self,'materials',False):return [text('이 요청에는 강의자료 조회 권한이 없어요.')]
   from .learning_signals import learning_summary
   return [text(learning_summary(self.store,self.course_ids[0] if len(self.course_ids)==1 else ''))]
  if name=='project_notes':
   guide=self.store.one('SELECT guide FROM desk_guides WHERE project=?',(self.pid,))
   if 'number' in a:
    number,start=a['number'],a.get('start',0)
    if type(number)!=int or type(start)!=int or start<0:raise ValueError('문서 번호와 시작 위치를 확인하세요.')
    doc=self.store.one('SELECT name,substr(body,?,6000) AS text,length(body) AS size FROM desk_docs WHERE project=? AND rowid=?',(start+1,self.pid,number))
    if not doc:raise ValueError('프로젝트에 해당 문서가 없습니다.')
    return [text(dict(doc,next=start+6000 if start+6000<doc['size'] else None))]
   docs=self.store.all('SELECT rowid AS number,name,substr(body,1,2000) AS excerpt FROM desk_docs WHERE project=? ORDER BY rowid DESC LIMIT 8',(self.pid,))
   return [text({'guide':guide['guide'] if guide else '', 'documents':[dict(d) for d in docs]})]
  if name=='course_search':
   q=a['query'];assert isinstance(q,str) and 0<len(q)<=500
   rows = self.rows() if callable(self.rows) else self.rows
   hits = public(retrieve(self.store, None, [q], rows=rows, per_kind=3, max_chars=9000)) if rows else []
   result = []
   for h in hits:
    old=next((r for r in self.refs if all(r[k]==h[k] for k in ('file_id','location','text'))),None)
    if old is None:h['number']=len(self.refs)+1;self.refs.append(h);old=h
    result.append(old)
   return [text(result)]
  if name=='source_page':
   r=next((r for r in self.refs if r['number']==a.get('number')),None);b=resolve(r) if r else None
   return [text('이미지가 없는 출처입니다.')] if not b else [text(r['location']),image(b)]
  if name=='previous_pdf':
   source=getattr(self,'source_artifact',None)
   self.old=(self.store.one("SELECT a.id,a.name FROM desk_artifacts a JOIN desk_turns t ON t.rowid=a.turn WHERE a.id=? AND t.project=? AND t.thread=?",(source,self.pid,self.tid))
             if source else pv.latest(self.store,self.pid,self.tid))
   if not self.old:return [text('이전 PDF 없음')]
   self.snap,info,pages=pv.load(self.store,self.old['id'])
   if self.snap and self.snap['doc'].get('type') in (study_workbook.FORMAT,'python_pdf'):
    draft=json.dumps(info['원고'],ensure_ascii=False,indent=2)
    if len(draft)>22000:
     name='previous-'+self.old['id'][:16]+'.json'
     path=work/name
     try:
      with path.open('x',encoding='utf8') as saved:saved.write(draft)
     except FileExistsError:
      if path.is_symlink() or not path.is_file() or path.stat().st_size>500000:
       raise study_workbook.WorkbookToolError('이전 원고 사본을 열 수 없어요.')
     del info['원고']
     info['원고 파일']=name
   return [text(info),image(pages[0])]
  if name=='make_document':
   import unicodedata
   n=a.get('file');stem=n[:-5] if isinstance(n,str) and n[-5:].lower()=='.json' else ''
   if not (1<=len(stem)<=49 and stem[0].isalnum() and not stem.endswith(' ') and all(ch.isalnum() or unicodedata.category(ch).startswith('M') or ch in '_ -' for ch in stem) and not re.fullmatch(r'con|aux|nul|prn|com[0-9]|lpt[0-9]',stem,re.I)):raise ValueError('현재 대화의 JSON 원고 이름을 확인하세요.')
   p=work/n
   if p.is_symlink() or p.resolve().parent!=work.resolve() or not p.is_file() or p.stat().st_nlink!=1 or p.stat().st_size>500000:raise ValueError('현재 대화 폴더의 일반 원고만 변환할 수 있어요.')
   d=json.loads(p.read_text('utf8'));inputs=(self.refs,self.imgs,resolve)
   if d.get('type')==study_workbook.FORMAT:
    try:
     previous=self.snap if a.get('previous') else None
     if a.get('previous') and (not previous or previous['doc'].get('type')!=study_workbook.FORMAT):
      raise ValueError('이전 문제집 원고를 먼저 previous_pdf로 불러오세요.')
     course_catalog=workbook_sources.catalog(self.store,self.course_ids)
     art,record,counts,reviews=study_workbook.build(d,course_catalog,previous.get('course_files') if previous else None)
    except ValueError as error:
     raise study_workbook.WorkbookToolError(str(error)) from error
    self.art,self.record=art,record
    self.workbook_artifact=art[0]
    self.seen.clear()
    return [text({'파일':art[1],'권':counts,'자동 검사':'최종 PDF 전 페이지 렌더링 · 목차 · 내장 글꼴 확인 완료'}),*[image(review) for review in reviews]]
   if d.get('type')=='pdf_overlay':
    if getattr(self,'agent_workbench',False):
     self.art=self.record=None;self.seen.clear();return [text('이 대화의 원본 편집은 python_workbench로 진행하세요. 이번 호출로 전달할 PDF는 없습니다.')]
    from . import pdf_overlay
    from . import workspace_assets as assets
    name,raw=assets.output_pdf(self.store,self.pid,self.tid,d['output_id']) if 'output_id' in d else pdf_overlay.source(self.store,self.pid,self.tid,d.get('source'),getattr(self,'current_files',[]))
    self.art=pdf_overlay.build(raw,name,d.get('notes'),lambda k:assets.figure(self.store,self.pid,self.tid,k));self.record=None;self.seen.clear();return [text('원본을 보존한 풀이 편집본 생성: '+self.art[1])]
   if a.get('previous') and self.snap and 'assets' in self.snap:inputs=pv.inputs(self.snap)
   art=basic_tools.build(d,*inputs);record=pv.snapshot(d,*inputs) if d['type']=='pdf' else None;self.art,self.record=art,record;self.seen.clear();return [text('생성됨: '+art[1])]
  if name=='preview_pdf' and self.art and self.art[0]==self.workbook_artifact:
   try:
    label,raw=study_workbook.page_image(self.art[2],self.art[1],a.get('page',1))
   except ValueError as error:
    raise study_workbook.WorkbookToolError(str(error)) from error
   self.seen.add(a.get('page',1))
   return [text(label),image(raw)]
  if name=='preview_pdf' and self.art and self.art[1].endswith('.pdf'):
   import pymupdf
   with pymupdf.open(stream=self.art[2],filetype='pdf') as doc:
    i=a.get('page',1);assert type(i)==int and 1<=i<=len(doc);self.seen.add(i);return [text(f'{i}/{len(doc)}쪽'),image(doc[i-1].get_pixmap(matrix=pymupdf.Matrix(1.2,1.2),alpha=False).tobytes('png'))]
  raise ValueError('먼저 PDF를 생성하세요.')
 def deliver(self,answer):
  if self.art:
   key,name,_=self.art;answer=f'[{name} 다운로드](/api/study-workspace/artifacts/{key})\n\n'+answer
   if self.old:answer+='\n\n[이전 파일](/api/study-workspace/artifacts/'+self.old['id']+')'
   if key==self.workbook_artifact:
    counts=json.loads(self.record)['counts']
    pages=sum(volume['pages'] for volume in counts)
    answer+=f'\n\n최종 PDF {pages}쪽을 자동 렌더링하고 목차와 내장 글꼴을 확인했어요.'
   elif name.endswith('.pdf') and not self.seen:answer+='\n\n페이지 미리보기 검수는 수행하지 않았어요.'
  return answer,self.art,self.record
