"""Opt-in local Linux rootless Podman backend. Never runs submitted code on host."""
import base64
import json
import os
from pathlib import Path
import re
import selectors
import stat
import subprocess
import sys
import threading
import time

CLI = '/usr/bin/podman'
PIN = Path('/etc/lecture-workbench/image-id')  # administrator approval, NOT request data
NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}\Z')
LIMIT = 4 << 20
WIRE = 6 << 20
SLOTS = threading.BoundedSemaphore(1)


def reply(status, stdout='', outputs=None):
    return dict(ok=status=='ok',status=status,stdout=stdout,outputs=outputs or {})


def payload(source, inputs):
    if type(source) is not str or not 0<len(source)<=65536 or len(source.encode())>65536:
        raise ValueError()
    if type(inputs) is not dict or len(inputs)>16 or any(type(k) is not str or not NAME.fullmatch(k) or type(v) is not bytes for k,v in inputs.items()) or sum(map(len,inputs.values()))>LIMIT:
        raise ValueError()
    return json.dumps({'source':source,'inputs':{k:base64.b64encode(v).decode() for k,v in inputs.items()}}).encode()


def approved():
    if sys.platform!='linux' or os.geteuid()==0:return None
    for path in (PIN,*PIN.parents,Path(CLI)):
        s=path.lstat()
        if s.st_uid or s.st_mode & 0o022 or stat.S_ISLNK(s.st_mode):return None
    if not stat.S_ISREG(PIN.stat().st_mode) or PIN.stat().st_size>80:return None
    pin=PIN.read_text('ascii').strip()
    return pin if re.fullmatch('sha256:[0-9a-f]{64}',pin) else None


def opts(pin):
    return ['create','--interactive','--pull=never','--network=none','--ipc=private','--pid=private','--uts=private','--cgroupns=private','--read-only','--read-only-tmpfs=false','--image-volume=ignore','--no-hosts','--http-proxy=false','--user=65534:65534','--cap-drop=ALL','--security-opt=no-new-privileges','--pids-limit=32','--memory=256m','--memory-swap=256m','--cpus=1','--timeout=15','--log-driver=none','--shm-size=8m','--tmpfs=/work:rw,noexec,nosuid,nodev,size=24m,mode=1777','--workdir=/work','--entrypoint=/usr/local/bin/python3',pin,'-I','-B','/opt/workbench/worker.py']


def exchange(command, data, env, timeout, limit):
    # Linux nonblocking pipes: never accumulate unbounded subprocess output.
    with subprocess.Popen(command,env=env,cwd='/',stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,bufsize=0) as p:
        end=time.monotonic()+timeout; pos=0; out=bytearray()
        try:
            with selectors.DefaultSelector() as sel:
                for stream,event in ((p.stdin,selectors.EVENT_WRITE),(p.stdout,selectors.EVENT_READ)):
                    os.set_blocking(stream.fileno(),False);sel.register(stream,event)
                while sel.get_map():
                    remaining=end-time.monotonic()
                    if remaining<=0:raise TimeoutError()
                    for k,_ in sel.select(remaining):
                        if k.fileobj is p.stdin:
                            try:pos+=os.write(k.fd,data[pos:pos+65536]) if pos<len(data) else 0
                            except BrokenPipeError:pos=len(data)
                            if pos==len(data):sel.unregister(p.stdin);p.stdin.close()
                        else:
                            chunk=os.read(k.fd,65536)
                            if not chunk:sel.unregister(p.stdout)
                            elif len(out)+len(chunk)>limit:raise OverflowError()
                            else:out.extend(chunk)
            if p.wait(timeout=max(.01,end-time.monotonic())):raise RuntimeError()
            return bytes(out)
        finally:
            if p.poll() is None:p.kill()


def decode(blob):
    obj=json.loads(blob)
    if obj['status'] in ('guest_failed','output_limit','deadline','runtime_unavailable'):return reply(obj['status'])
    if obj['status']!='ok' or type(obj['stdout']) is not str or len(obj['stdout'].encode())>65536:raise ValueError()
    entries=obj['outputs'];files={};total=0
    if type(entries) is not dict or len(entries)>16:raise ValueError()
    for name,v in entries.items():
        if not NAME.fullmatch(name) or type(v) is not str:raise ValueError()
        b=base64.b64decode(v,validate=True);total+=len(b)
        if total>LIMIT:raise OverflowError()
        files[name]=b
    return reply('ok',obj['stdout'],files)


def run_python(source:str, inputs:dict[str,bytes])->dict:
    try:data=payload(source,inputs)
    except (ValueError,TypeError):return reply('invalid_input')
    if not SLOTS.acquire(False):return reply('busy')
    try:
        if sys.platform=='win32':
            # Local operator opt-in only; never derive approval from guest input.
            script=Path(__file__).resolve()
            locations={}
            configured=os.environ.get('ROOST_WORKBENCH_SCRIPT')
            if configured:
                approved_script=Path(configured)
                if approved_script.is_absolute() and approved_script.resolve()==script and len(script.drive)==2:
                    locations[script]='/mnt/'+script.drive[0].lower()+'/'+script.as_posix()[3:]
            installed = Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs/RoostDesktop/app/workbench_runner.py'
            if installed.is_absolute() and installed.drive.lower() == 'c:':
                locations[installed] = '/mnt/c/' + installed.as_posix()[3:]
            if script not in locations:return reply('runtime_unavailable')
            command=[r'C:\Windows\System32\wsl.exe','--distribution','Ubuntu','--cd','/','--exec','/usr/bin/python3','-I','-B',locations[script],'--bridge']
            proc=subprocess.run(command,input=data,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=50,creationflags=subprocess.CREATE_NO_WINDOW,env={'SystemRoot':r'C:\Windows'})
            if proc.returncode or len(proc.stdout)>WIRE:return reply('runtime_unavailable')
            return decode(proc.stdout)
        pin=approved()
        if not pin:return reply('runtime_unavailable')
        import pwd,fcntl
        uid=os.geteuid();home=pwd.getpwuid(uid).pw_dir;runtime=Path('/run/user')/str(uid)
        if runtime.stat().st_uid!=uid or runtime.stat().st_mode & 0o077:return reply('runtime_unavailable')
        env={'HOME':home,'XDG_RUNTIME_DIR':str(runtime),'PATH':'/usr/bin:/bin','LANG':'C'}
        def cli(args,data=b'',seconds=6,limit=65536):return exchange([CLI,'--remote=false',*args],data,env,seconds,limit)
        with (runtime/'lecture-workbench.lock').open('a') as lock:
            try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:return reply('busy')
            # Fixed container name prevents overlap even if the caller died before cleanup.
            if cli(['info','--format','{{.Host.Security.Rootless}} {{.Host.CgroupsVersion}}']).strip()!=b'true v2':return reply('runtime_unavailable')
            cid=cli([*opts(pin)[:1],'--name=lecture-workbench-locked',*opts(pin)[1:]]).decode().strip()
            if not re.fullmatch('[0-9a-f]{64}',cid):return reply('runtime_unavailable')
            try:
                info=json.loads(cli(['container','inspect',cid],limit=512*1024))[0]
                if info['Image'].removeprefix('sha256:')!=pin[7:] or any(m['Type']!='tmpfs' or m['Destination']!='/work' for m in info['Mounts']) or info['HostConfig'].get('Binds'):return reply('runtime_unavailable')
                return decode(cli(['start','--attach','--interactive',cid],data,20,WIRE))
            finally:cli(['rm','--force','--time=0',cid])
    except (TimeoutError,subprocess.TimeoutExpired):return reply('deadline')
    except OverflowError:return reply('output_limit')
    except Exception:return reply('runtime_unavailable')
    finally:SLOTS.release()


if __name__=='__main__' and sys.argv[1:]==['--bridge'] and sys.platform=='linux':
    try:
        req=json.loads(sys.stdin.buffer.read(WIRE+1));result=run_python(req['source'],{k:base64.b64decode(v,validate=True) for k,v in req['inputs'].items()});result['outputs']={k:base64.b64encode(v).decode() for k,v in result['outputs'].items()}
    except Exception:result=reply('invalid_input')
    print(json.dumps(result))
