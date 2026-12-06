"""Allow-listed public documentation MCPs. No credentials or local file transport."""
import json,time
import httpx
from contextlib import contextmanager
CAT={'https://learn.microsoft.com/api/mcp':('Microsoft Learn',{'microsoft_docs_search','microsoft_code_sample_search'}),'https://developers.openai.com/mcp':('OpenAI Docs',{'search_openai_docs','list_openai_docs'})}
@contextmanager
def remote(url):
 if url not in CAT:raise ValueError('지원 목록에 있는 공식 HTTPS 주소만 연결할 수 있어요.')
 with httpx.Client(timeout=15,follow_redirects=False,trust_env=False) as client:
  headers={'Accept':'application/json, text/event-stream'};seq=0
  def rpc(method,params=None,notify=False):
   nonlocal seq
   seq+=1;body={'jsonrpc':'2.0','method':method};start=time.monotonic()
   if not notify:body['id']=seq
   if params is not None:body['params']=params
   with client.stream('POST',url,json=body,headers=headers) as r:
    if not r.is_success:raise ValueError('공식 서버 응답: HTTP '+str(r.status_code))
    if method=='initialize' and r.headers.get('Mcp-Session-Id'):headers['Mcp-Session-Id']=r.headers['Mcp-Session-Id']
    if notify:return
    buf=bytearray();sse='text/event-stream' in r.headers.get('content-type','');total=0
    for chunk in r.iter_bytes():
     buf.extend(chunk);total+=len(chunk)
     if total>2_000_000 or time.monotonic()-start>30:raise ValueError('외부 응답 한도를 넘었어요.')
     if sse:
      buf[:]=buf.replace(b'\r\n',b'\n');
      while b'\n\n' in buf:
       block,_,rest=buf.partition(b'\n\n');buf[:]=rest;data=b'\n'.join(x[5:].lstrip() for x in block.splitlines() if x.startswith(b'data:'))
       if data:
        event=json.loads(data)
        if event.get('id')==seq:return unpack(event,seq)
    if not sse:return unpack(json.loads(buf),seq)
    raise ValueError('MCP 응답이 끝나기 전에 연결이 끊겼어요.')
  def unpack(v,i):
   if v.get('id')!=i or 'result' not in v:raise ValueError('공식 서버에서 MCP 요청을 거절했어요.')
   return v['result']
  try:
   info=rpc('initialize',{'protocolVersion':'2025-03-26','capabilities':{},'clientInfo':{'name':'roost','version':'1'}});headers['MCP-Protocol-Version']=info['protocolVersion'];rpc('notifications/initialized',notify=True);yield rpc
  except (httpx.HTTPError,KeyError,json.JSONDecodeError) as e:raise ValueError('MCP 통신을 완료하지 못했어요. 주소와 네트워크를 확인하세요.') from e
  finally:
   if 'Mcp-Session-Id' in headers:
    try:client.delete(url,headers=headers,timeout=3)
    except httpx.HTTPError:pass

def routes(app,s):
 with s.connect(True) as c:c.execute('CREATE TABLE IF NOT EXISTS desk_mcp(url TEXT PRIMARY KEY,tools TEXT NOT NULL)')
 @app.get('/api/study-workspace/mcp')
 def listing():return [{'url':u,'name':n,'connected':bool(r),'tools':json.loads(r['tools']) if r else []} for u,(n,_) in CAT.items() for r in [s.one('SELECT tools FROM desk_mcp WHERE url=?',(u,))]]
 @app.post('/api/study-workspace/mcp')
 def act(body:dict):
  u=body.get('url');action=body.get('action');
  if not isinstance(u,str) or u not in CAT:raise ValueError('아직 지원하지 않는 공식 주소예요.')
  if action=='disconnect':s.execute('DELETE FROM desk_mcp WHERE url=?',(u,));return {'ok':True}
  if action=='connect':
   with remote(u) as rpc:tools=[{'name':t['name'],'schema':t.get('inputSchema',{}),'allowed':t['name'] in CAT[u][1]} for t in rpc('tools/list')['tools']];s.execute('INSERT OR REPLACE INTO desk_mcp VALUES(?,?)',(u,json.dumps(tools)))
   return {'ok':True}
  name=body.get('tool');args=body.get('args');r=s.one('SELECT tools FROM desk_mcp WHERE url=?',(u,));
  if action!='call' or not r or name not in CAT[u][1] or not any(t['name']==name for t in json.loads(r['tools'])) or not isinstance(args,dict) or len(json.dumps(args))>6000:raise ValueError('연결과 도구 입력을 확인하세요.')
  with remote(u) as rpc:res=rpc('tools/call',{'name':name,'arguments':args})
  if res.get('isError'):raise ValueError('도구 입력값을 확인하세요.')
  return {'text':'\n'.join(x['text'] for x in res.get('content',[]) if x.get('type')=='text')[:10000]}
