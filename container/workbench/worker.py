"""Image entry point only. Refuse execution outside the approved container profile."""
import base64
import json
import os
from pathlib import Path
import re
import resource
import signal
import stat
import subprocess
import sys

LIMIT=4<<20
NAME=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}\Z')


def isolated():
    status=dict(line.split(':',1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
    cg=Path('/sys/fs/cgroup');cpu,period=map(int,(cg/'cpu.max').read_text().split())
    if not (os.getpid()==1 and os.getuid()==65534 and status['Seccomp'].strip()=='2' and status['NoNewPrivs'].strip()=='1' and int(status['CapEff'],16)==0 and set(os.listdir('/sys/class/net'))=={'lo'} and int((cg/'memory.max').read_text())<=256<<20 and int((cg/'memory.swap.max').read_text())==0 and int((cg/'pids.max').read_text())<=32 and 0<cpu<=period):return False
    # Reject injected secrets, custom volumes and runtime hooks that mounted extra files.
    allowed={'/','/work','/proc','/sys','/sys/fs/cgroup','/dev','/dev/pts','/dev/shm','/dev/mqueue','/dev/console','/etc/hostname','/etc/hosts','/etc/resolv.conf','/run/.containerenv','/run/containers/init/.containerenv','/proc/acpi','/proc/asound','/proc/interrupts','/proc/kcore','/proc/keys','/proc/latency_stats','/proc/timer_list','/proc/scsi','/proc/bus','/proc/fs','/proc/irq','/proc/sys','/proc/sysrq-trigger','/sys/firmware','/sys/devices/virtual/powercap'}
    m={}
    for line in Path('/proc/self/mountinfo').read_text().splitlines():
        lhs,rhs=line.split(' - ',1); fields=lhs.split();point=fields[4];m[point]=(fields[5].split(','),rhs.split()[0]);
        devices={'/dev/null':(1,3),'/dev/zero':(1,5),'/dev/full':(1,7),'/dev/tty':(5,0),'/dev/random':(1,8),'/dev/urandom':(1,9)}
        if point in devices:
            s=os.lstat(point)
            if not (stat.S_ISCHR(s.st_mode) and (os.major(s.st_rdev),os.minor(s.st_rdev))==devices[point] and fields[3]==point[4:] and rhs.split()[0]=='devtmpfs' and {'nosuid','noexec'}<=set(m[point][0])):return False
        elif point=='/sys/fs/selinux':
            if not (stat.S_ISDIR(os.lstat(point).st_mode) and fields[3]=='/' and 'ro' in m[point][0] and rhs.split()[:2]==['tmpfs','tmpfs'] and 'size=0k' in rhs.split()[2].split(',') and not os.listdir(point)):return False
        elif point not in allowed:return False
    return 'ro' in m['/'][0] and m['/work'][1]=='tmpfs' and {'nosuid','nodev','noexec'}<=set(m['/work'][0])


def execute():
    if not isolated():return {'status':'runtime_unavailable'}
    req=json.loads(sys.stdin.buffer.read(6<<20));src=req['source'];inputs=req['inputs'];work=Path('/work');inp=work/'inputs';out=work/'outputs';inp.mkdir();out.mkdir();(work/'main.py').write_text(src,'utf8')
    for k,v in inputs.items():
        if not NAME.fullmatch(k):raise ValueError()
        (inp/k).write_bytes(base64.b64decode(v,validate=True))
    def limits():
        for typ,val in [(resource.RLIMIT_CORE,0),(resource.RLIMIT_CPU,8),(resource.RLIMIT_NOFILE,64),(resource.RLIMIT_FSIZE,LIMIT)]:resource.setrlimit(typ,(val,val))
    # Private STDIO, non-inherited parent environment, no parent stdin or workspace paths.
    import selectors,time
    proc=subprocess.Popen([sys.executable,'-I','-B','/work/main.py'],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,cwd=work,env={'HOME':'/work','TMPDIR':'/work','LANG':'C.UTF-8','PATH':'/usr/local/bin:/usr/bin:/bin'},start_new_session=True,preexec_fn=limits);log=bytearray();end=time.monotonic()+10
    try:
        with selectors.DefaultSelector() as sel:
            sel.register(proc.stdout,selectors.EVENT_READ)
            while True:
                left=end-time.monotonic()
                if left<=0 or not sel.select(left):return {'status':'deadline'}
                b=os.read(proc.stdout.fileno(),8192)
                if not b:break
                log.extend(b)
                if len(log)>65536:return {'status':'output_limit'}
        if proc.wait(timeout=max(.01,end-time.monotonic())):return {'status':'guest_failed'}
    except subprocess.TimeoutExpired:return {'status':'deadline'}
    finally:
        try:os.killpg(proc.pid,signal.SIGKILL)
        except ProcessLookupError:pass
    files={};total=0
    fd=os.open(out,os.O_NOFOLLOW|os.O_DIRECTORY)
    try:
        for name in os.listdir(fd):
            if not NAME.fullmatch(name) or len(files)>=16:return {'status':'output_limit'}
            if not stat.S_ISREG(os.stat(name,dir_fd=fd,follow_symlinks=False).st_mode):return {'status':'guest_failed'}
            with os.fdopen(os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd),'rb') as f:
                if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):return {'status':'guest_failed'}
                data=f.read(LIMIT-total+1)
            total+=len(data)
            if total>LIMIT:return {'status':'output_limit'}
            files[name]=base64.b64encode(data).decode()
    finally:os.close(fd)
    msg=log.decode('utf8','replace');return {'status':'ok','stdout':msg,'outputs':files} if len(msg.encode())<=65536 else {'status':'output_limit'}


if __name__=='__main__':
    try:result=execute()
    except Exception:result={'status':'runtime_unavailable'}
    print(json.dumps(result))
