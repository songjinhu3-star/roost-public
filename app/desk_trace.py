"""Only public replies, registered tool names and changes to this chat's own drafts."""
import difflib,json,re
from itertools import islice
from pathlib import Path

def drafts(work):
    out={}
    for p in islice(work.iterdir(),128):
        if not re.fullmatch(r'[^\W_](?:[\w -]{0,47}[\w-])?\.(?:json|txt|md|py)',p.name,re.I):continue
        try:
            if p.is_symlink() or not p.is_file() or p.stat().st_nlink!=1 or p.stat().st_size>500000:continue
            out[p.name]=p.read_text('utf8')
        except (OSError,UnicodeError):continue
    return out

def trace(raw,allowed,before,after):
    events=[]; last=None
    for line in raw.splitlines():
        try:e=json.loads(line)
        except ValueError:continue
        if not isinstance(e,dict):continue
        if e.get('type')=='message_end':
            m=e.get('message',{}); role=m.get('role'); blocks=m.get('content',[])
            if role=='assistant':
                txt=''.join(str(b.get('text','')) for b in blocks if isinstance(b,dict) and b.get('type')=='text').strip();last=None
                if txt and len(events)<100:last={'reply':txt[:1800]};events.append(last)
            elif role=='toolResult' and m.get('toolName') in allowed and len(events)<100:events.append({'tool':m['toolName'],'ok':not m.get('isError')})
    if last is not None and events and last is events[-1]:events.pop()
    diffs=[]
    for name in sorted(before.keys()|after.keys()):
        a=before.get(name,'');b=after.get(name,'')
        if a==b:continue
        def lines(x):
            if name.lower().endswith('.json'):
                try:x=json.dumps(json.loads(x),ensure_ascii=False,indent=2)
                except ValueError:pass
            return x.splitlines()
        aa,bb=lines(a),lines(b)
        if aa==bb:aa,bb=a.splitlines(True),b.splitlines(True)
        if len(aa)+len(bb)>10000:d='대용량 변경 · 원고 '+str(len(a))+'자 → '+str(len(b))+'자 (비교 생략)'
        else:d='\n'.join(islice(difflib.unified_diff(aa,bb,'이전','이후',n=2,lineterm=''),150))
        diffs.append({'name':name,'diff':d[:7500]+ ('\n…' if len(d)>7500 else '')})
        if len(diffs)>=8:break
    return {'events':events,'diffs':diffs}
