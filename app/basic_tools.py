"""Bounded study artifacts and public search."""
import io, json, re, uuid
from urllib.parse import quote
from fastapi import HTTPException, Response

GUIDE='''사용자가 PDF 또는 엑셀 파일 생성을 원하면 설명이나 가짜 링크 대신 답변 끝에 ```studytool 코드블록 하나를 작성하라. 블록 내용은 JSON: {"type":"pdf","title":"제목","text":"완성된 본문"} 또는 {"type":"xlsx","title":"제목","rows":[["열 제목"],[12]]}. 단일 시트 값만 지원, 수식 금지. 숫자는 숫자로. 코드 실행 도구는 없으므로 실행했다고 말하지 않는다. 일반 질문에는 도구 블록 불필요. 웹 검색은 /검색 으로 시작한 질문에서만 가능하다.'''

from .workbook_pdf import GUIDE as PDF_GUIDE,render
GUIDE+='\n'+PDF_GUIDE

def build(d,refs=(),images=(),page_image=None):
    kind=d['type'];buf=io.BytesIO();title=re.sub(r'[^\w 가-힣.-]','_',str(d.get('title') or '학습자료'))[:64].strip(' .') or '학습자료'
    if kind=='pdf':
        buf.write(render(title,d,refs,images,page_image))
    elif kind=='xlsx':
        import xlsxwriter
        rows=d['rows']
        if not isinstance(rows,list) or not 1<=len(rows)<=1000:raise ValueError('표는 최대 1000행입니다.')
        with xlsxwriter.Workbook(buf,{'in_memory':True,'strings_to_formulas':False,'strings_to_urls':False}) as book:
            sheet=book.add_worksheet('학습자료');header=book.add_format({'bold':True,'bg_color':'#E4F2EE'});cols=0
            for i,row in enumerate(rows):
                if not isinstance(row,list) or not 1<=len(row)<=40:raise ValueError('표는 최대 40열입니다.')
                for j,v in enumerate(row):
                    if v is not None and (type(v) not in (str,int,float,bool) or len(str(v))>4000):raise ValueError('셀 값을 확인하세요.')
                    sheet.write(i,j,v,header if i==0 else None)
                cols=max(cols,len(row))
            sheet.set_column(0,cols-1,22);sheet.freeze_panes(1,0)
    else:raise ValueError('지원하지 않는 파일 형식입니다.')
    return uuid.uuid4().hex,title+'.'+kind,buf.getvalue()

def finish(answer,refs=(),images=(),page_image=None):
    hit=re.search(r'(?ms)^```studytool\s*\n(.*?)^```[ \t]*(?=\n|$)',answer)
    if not hit:return answer,None
    clean=(answer[:hit.start()]+answer[hit.end():]).strip();artifact=None
    try:
        if len(hit[1])>180000:raise ValueError()
        d=json.loads(hit[1]);
        artifact=build(d,refs,images,page_image);extra='['+artifact[1]+' 다운로드](/api/study-workspace/artifacts/'+artifact[0]+')'
    except (ValueError,TypeError,KeyError,ArithmeticError,SyntaxError):return '도구를 실행하지 못했어요. 파일 내용이나 형식을 확인해 주세요.',None
    return extra+'\n\n'+clean,artifact

def web_results(query):
    import httpx, xml.etree.ElementTree as ET
    from urllib.parse import urlsplit
    if not 1<=len(query)<=350:raise ValueError('웹 검색어는 350자까지 입력하세요.')
    try:
        with httpx.stream('GET','https://www.bing.com/search',params={'q':query,'format':'rss','setlang':'ko'},timeout=10) as r:
            r.raise_for_status();data=bytearray()
            for part in r.iter_bytes():
                data.extend(part)
                if len(data)>500000:raise ValueError()
        items=ET.fromstring(data).findall('./channel/item')
    except (ValueError,httpx.HTTPError,ET.ParseError):raise ValueError('웹 검색에 연결할 수 없어요.') from None
    lines=[]
    for item in items[:6]:
        url=item.findtext('link','');title=re.sub(r'[\[\]<>`*_\\\r\n]',' ',item.findtext('title',''))[:140]
        if urlsplit(url).scheme=='https' and not re.search(r'[\s<>()]',url):lines.append('- ['+title+']('+url+')')
    return 'Bing 웹 검색 결과\n\n'+'\n'.join(lines) if lines else '표시할 검색 결과가 없어요.'

def install(app,store):
    from .workspace_file_open import install as install_file_open
    install_file_open(app,store)
    with store.connect(True) as c:
        c.execute('CREATE TABLE IF NOT EXISTS desk_artifacts(id TEXT PRIMARY KEY, turn INTEGER NOT NULL,name TEXT NOT NULL,data BLOB NOT NULL)');c.execute('CREATE TRIGGER IF NOT EXISTS desk_artifact_cleanup AFTER DELETE ON desk_turns BEGIN DELETE FROM desk_artifacts WHERE turn=OLD.rowid; END')
    @app.get('/api/study-workspace/artifacts/{key}/page/{page}')
    def preview(key:str,page:int):
        import pymupdf
        r=store.one('SELECT data FROM desk_artifacts WHERE id=? AND lower(name) LIKE ?', (key,'%.pdf')) if re.fullmatch('[a-f0-9]{32}',key) else None
        if not r:raise HTTPException(404,'PDF가 없어요.')
        with pymupdf.open(stream=r['data'],filetype='pdf') as doc:
            if not 1<=page<=len(doc):raise HTTPException(404,'페이지가 없어요.')
            p=doc[page-1];scale=min(1.6,1600/max(1,p.rect.width,p.rect.height));img=p.get_pixmap(matrix=pymupdf.Matrix(scale,scale),alpha=False)
            return Response(img.tobytes('png'),media_type='image/png',headers={'X-Page-Count':str(len(doc)),'Cache-Control':'private, no-store'})
    @app.get('/api/study-workspace/artifacts/{key}')
    def download(key:str):
        r=store.one('SELECT name,data FROM desk_artifacts WHERE id=?',(key,)) if re.fullmatch('[a-f0-9]{32}',key) else None
        if not r:raise HTTPException(404,'파일이 없어요.')
        return Response(content=r['data'],media_type={'.pdf':'application/pdf','.xlsx':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','.zip':'application/zip'}.get('.'+r['name'].rsplit('.',1)[-1].lower(),'application/octet-stream'),headers={'Content-Disposition':"attachment; filename*=UTF-8''"+quote(r['name'],safe=''),'Cache-Control':'private, no-store'})
