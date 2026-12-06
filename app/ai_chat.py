"""App-owned, durable study conversations through the signed-in Codex CLI."""
import json
import os
import re
import queue
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from .store import dumps,uid


class ChatInterrupted(Exception):pass


def cli_path():
    found=shutil.which('codex')
    if found:return found
    base=Path(os.environ.get('LOCALAPPDATA',''))/'OpenAI'/'Codex'/'bin'
    found=list(base.glob('*/codex.exe'))
    return str(max(found,key=lambda p:p.stat().st_mtime)) if found else None


def cli_env():
    # Use the existing CLI sign-in, never an API key inherited by the server.
    return {k:v for k,v in os.environ.items() if not (k.upper().endswith(('_API_KEY','_TOKEN','_SECRET')) or k.upper() in ('ACCESS_TOKEN','CODEX_ACCESS_TOKEN'))}


_models_lock=threading.Lock()
_models_cache=(0,[])


def cli_models():
    """Ask the installed CLI for its catalog without creating a thread/turn."""
    global _models_cache
    with _models_lock:
        if time.monotonic()-_models_cache[0]<300 and _models_cache[1]:return _models_cache[1]
        executable=cli_path()
        if not executable:raise ValueError('서버 PC에서 Codex CLI를 찾을 수 없습니다.')
        flags={'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=='nt' else {}
        with tempfile.TemporaryDirectory(prefix='study-models-') as temp:
            p=subprocess.Popen([executable,'app-server','--listen','stdio://','-c','forced_login_method="chatgpt"'],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,cwd=temp,env=cli_env(),**flags)
            responses=queue.Queue()
            def read():
                for line in p.stdout:
                    try:responses.put(json.loads(line))
                    except ValueError:pass
                responses.put(None)
            reader=threading.Thread(target=read,daemon=True);reader.start()
            def send(method,params,rid=None):
                message={'method':method,'params':params}
                if rid is not None:message['id']=rid
                p.stdin.write((json.dumps(message)+'\n').encode());p.stdin.flush()
            def receive(rid):
                deadline=time.monotonic()+20
                while True:
                    if time.monotonic()>deadline:raise ValueError('모델 목록 조회 시간이 초과되었습니다. 다시 열어 주세요.')
                    try:message=responses.get(timeout=max(.01,deadline-time.monotonic()))
                    except queue.Empty:raise ValueError('모델 목록을 불러오지 못했습니다. 잠시 후 다시 열어 주세요.')
                    if message is None:raise ValueError('Codex 모델 연결이 종료되었습니다.')
                    if message.get('id')==rid:
                        if 'error' in message:raise ValueError('Codex에서 모델 목록을 가져오지 못했습니다.')
                        return message['result']
            try:
                send('initialize',{'clientInfo':{'name':'lecture_notes','title':'Study chat','version':'1.1'}},1);receive(1)
                send('initialized',{})
                models=[];cursor=None
                for rid in range(2,12):
                    params={'limit':100,'includeHidden':False}
                    if cursor:params['cursor']=cursor
                    send('model/list',params,rid);result=receive(rid)
                    for m in result.get('data',[]):
                        if not m.get('hidden'):
                            models.append({k:m.get(k) for k in ('id','model','displayName','defaultReasoningEffort','supportedReasoningEfforts','inputModalities','isDefault')})
                    cursor=result.get('nextCursor')
                    if not cursor:break
                if not models:raise ValueError('선택 가능한 Codex 모델이 없습니다. PC의 로그인 상태를 확인해 주세요.')
                _models_cache=(time.monotonic(),models)
                return models
            finally:
                if p.poll() is None:p.terminate()
                try:p.wait(timeout=5)
                except subprocess.TimeoutExpired:p.kill();p.wait(timeout=5)
                reader.join(timeout=2)
                p.stdin.close();p.stdout.close()


class ModelRuntime:
    def __init__(self,store,runner=None,catalog=cli_models):
        self.store,self.runner,self.catalog=store,runner,catalog
