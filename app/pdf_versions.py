import json,re,base64,copy
from .pdf_review import preview
PAT=r'(?ms)^```studytool\s*\n(.*?)^```[ \t]*(?=\n|$)'
GUIDE='''현재 대화 직전 PDF를 확인·수정·비교하려면 먼저 answer에 ```studytool 블록 {"type":"open_previous_pdf"}를 반환한다. 이전 대화 텍스트만 보고 PDF 모양을 추측하지 마라. PDF 디자인은 pdf의 style 객체로 지정: title_color, heading_color, accent(각 #RRGGBB), font(sans 또는 serif), margin(좌우 pt 24~76), body_size(9~15). 개별 callout 블록에 background(#RRGGBB)를 지정하면 해당 상자만 채운다.'''
def payload(text):
 m=re.search(PAT,text);return json.loads(m[1]) if m else {}
def wrap(d):return '```studytool\n'+json.dumps(d,ensure_ascii=False)+'\n```'
def install(store):
 with store.connect(True) as c:
  c.execute('CREATE TABLE IF NOT EXISTS desk_pdf_edits(id TEXT PRIMARY KEY,snapshot TEXT NOT NULL)');c.execute('CREATE TRIGGER IF NOT EXISTS pdf_edits_cleanup AFTER DELETE ON desk_artifacts BEGIN DELETE FROM desk_pdf_edits WHERE id=OLD.id; END')
def latest(store,pid,tid):
 return store.one("""SELECT a.id,a.name FROM desk_turns t
    JOIN desk_artifacts a ON a.turn=t.rowid
    LEFT JOIN desk_pdf_edits e ON a.id=e.id
    WHERE t.project=? AND t.thread=?
      AND (a.name LIKE '%.pdf' OR (a.name LIKE '%.zip' AND json_extract(e.snapshot,'$.doc.type')='workbook'))
    ORDER BY t.rowid DESC LIMIT 1""",(pid,tid))
def load(store,key):
 row=store.one('SELECT a.name,a.data,e.snapshot FROM desk_artifacts a LEFT JOIN desk_pdf_edits e ON a.id=e.id WHERE a.id=?',(key,))
 snap=json.loads(row['snapshot']) if row['snapshot'] else None
 if snap and snap['doc'].get('type')=='workbook':
  from .study_workbook import page_image
  _,cover=page_image(row['data'],row['name'])
  return snap,{'편집원고':True,'파일':row['name'],'권':snap['counts'],'원고':snap['doc']},[cover]
 total,ids,pages=preview(row['data'])
 import pymupdf
 with pymupdf.open(stream=row['data'],filetype='pdf') as doc:text='\n'.join(p.get_text() for p in doc)[:70000]
 info={'페이지수':total,'페이지이미지':[i+1 for i in ids],'추출본문':text,'편집원고':bool(snap)}
 if snap:info['원고']=snap['doc']
 return snap,info,pages

def revise(snap,patch):
 d=copy.deepcopy(snap['doc']);d['style']={**d.get('style',{}),**patch.get('style',{})};blocks=d.get('blocks',[])
 for op in patch.get('block_edits',[]):
  i=op['index'];assert_ok=type(i)==int and 0<=i<len(blocks)
  if not assert_ok:raise ValueError('수정 블록 번호를 확인하세요.')
  if 'background' in op:
   if blocks[i]['kind']!='callout' and blocks[i]['kind'] in ('paragraph','heading'):blocks[i]['kind']='callout';blocks[i]['label']=op.get('label','정답')
   blocks[i]['background']=op['background']
 return d

def snapshot(d,refs,images,resolver):
 assets={};rmap={r['number']:r for r in refs};
 for b in d.get('blocks',[]):
  if b.get('kind')!='figure':continue
  a=b.get('attachment_image');n=b.get('figure_source');key=None;raw=None
  if type(a)==int and 1<=a<=len(images):key='a'+str(a);raw=images[a-1]
  elif type(n)==int and n in rmap:key='s'+str(n);raw=resolver(rmap[n])
  if key and raw and key not in assets:assets[key]=base64.b64encode(raw).decode()
 return json.dumps({'doc':d,'refs':[{k:r[k] for k in ('number','name','location','file_id')} for r in refs],'assets':assets},ensure_ascii=False)
def inputs(snap):
 assets={k:base64.b64decode(v) for k,v in snap['assets'].items()};nums=[int(k[1:]) for k in assets if k.startswith('a')];return snap['refs'],[assets.get('a'+str(i)) for i in range(1,max(nums,default=0)+1)],lambda r:assets.get('s'+str(r['number']))
