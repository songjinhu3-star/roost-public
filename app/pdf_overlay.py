from html import escape
from pathlib import Path
import uuid,math
import pymupdf as z

def build(raw,name,notes,figure=None):
 if not isinstance(notes,list) or not 1<=len(notes)<=100:raise ValueError('notes에는 1~100개 풀이가 필요합니다.')
 with z.open(stream=raw,filetype='pdf') as doc:
  if doc.needs_pass or len(doc)>200:raise ValueError('지원하지 않는 PDF입니다.')
  for n in notes:
   i=n['page'];b=n['box'];drawing=n.get('figure_turn');txt=n.get('text','그림' if drawing is not None else '');
   if type(i)!=int or not 1<=i<=len(doc) or not isinstance(b,list) or len(b)!=4 or not all(type(x) in (int,float) and 0<=x<=1 for x in b) or not isinstance(txt,str) or not 0<len(txt.strip())<=6000:raise ValueError('페이지·영역·풀이를 확인하세요.')
   p=doc[i-1];w,h=p.rect.width,p.rect.height
   if p.rotation or max(w,h)>3000:raise ValueError('회전 또는 대형 페이지는 지원하지 않습니다.')
   rect=z.Rect(b[0]*w,b[1]*h,b[2]*w,b[3]*h)
   if rect.width<30 or rect.height<15:raise ValueError('풀이 영역이 너무 작습니다.')
   px=p.get_pixmap(clip=rect,colorspace=z.csGRAY,alpha=False,annots=True)
   if min(px.samples,default=255)<210:raise ValueError(f'{i}쪽 풀이 영역이 기존 내용과 겹칩니다.')
   if drawing is not None:
    if figure is None or 'text' in n:raise ValueError('그림과 글은 별도 영역에 배치하세요.')
    with z.open(stream=figure(drawing),filetype='svg') as svg, z.open(stream=svg.convert_to_pdf(),filetype='pdf') as vector:p.show_pdf_page(rect,vector,0)
    continue
   wrap='<div>'+escape(txt).replace('\n','<br>')+'</div>';space,scale=p.insert_htmlbox(rect,wrap,css='div{font-family:sans-serif;font-size:10.5pt;line-height:1.4;color:#204737}',scale_low=.86)
   if space<0:raise ValueError(f'{i}쪽 여백에 풀이가 다 들어가지 않습니다. 영역을 바꾸거나 풀이를 줄이세요.')
  doc.subset_fonts();return uuid.uuid4().hex,Path(name).stem+'-풀이편집본.pdf',doc.tobytes(garbage=3,deflate=True)

def source(store,pid,tid,num,files):
 import base64
 if num==0:
  pdfs=[f for f in files if f['name'].lower().endswith('.pdf')];
  if len(pdfs)!=1:raise ValueError('이번 메시지에 PDF가 한 개여야 합니다.')
  return pdfs[0]['name'],base64.b64decode(pdfs[0]['data'],validate=True)
 row=store.one('SELECT f.name,f.raw FROM desk_originals f JOIN desk_turns t ON t.rowid=f.turn WHERE t.project=? AND t.thread=? AND f.id=?',(pid,tid,num))
 if not row or not row['name'].lower().endswith('.pdf'):raise ValueError('이 대화의 원본 PDF 번호가 필요합니다.')
 return row['name'],row['raw']
