"""Per-turn orchestration. Only the isolated runner executes agent source."""
import base64
import json
from .workbench_assets import WorkbenchAssets
from .workbench_runner import run_python


def dispatch(t, args, work=None):
    if not getattr(t,'agent_workbench',False):
        raise ValueError('이 에이전트 대화에서는 Python 작업공간을 사용할 수 없습니다.')
    if not hasattr(t,'bench'):
        t.bench=WorkbenchAssets(t.store,t.pid,t.tid,t.current_files,getattr(t,"source_artifact",None))
        t.bench_latest=set();t.bench_verified=set()
    q=json.loads(args['query']); op=q.get('op')
    if op=='list':return t.bench.inventory()
    t.art=t.record=None;t.seen.clear()
    if op=='run':
        t.bench_latest.clear();t.bench_verified.clear()
        from .workbench_runner import NAME
        from pathlib import Path
        source=q.get('source')
        program=q.get('source_file')
        if program is not None:
            if (not work or not isinstance(program,str) or Path(program).name!=program
                    or not program.endswith('.py') or source is not None
                    or not all(c.isalnum() or c in ' ._-' for c in program)):
                raise ValueError('작업 폴더에 저장한 Python 원고 하나를 지정하세요.')
            path=work/program
            if (path.is_symlink() or path.resolve().parent!=work.resolve() or not path.is_file()
                    or path.stat().st_nlink!=1 or path.stat().st_size>65536):
                raise ValueError('저장된 Python 원고를 확인하세요.')
            source=path.read_text('utf8')
        if q.get('previous') is True:
            previous=getattr(t,'snap',None) or {}
            recipe=previous.get('doc',{})
            if recipe.get('type')!='python_pdf' or any(q.get(k) for k in ('refs','drafts','figure_turns')):
                raise ValueError('previous_pdf로 이전 자유 조판 PDF를 먼저 열고 원본 입력을 재사용하세요.')
            mapped={n:base64.b64decode(raw,validate=True) for n,raw in previous['inputs'].items()}
            if source is None:
                source=recipe['source']
        else:
            originals=t.bench.inputs(q.get('refs',[]))
            drafts=q.get('drafts',[])
            if type(drafts) is not list or len(drafts)+len(originals)>12:raise ValueError('선택 개수 초과')
            for n in drafts:
                if not work or not isinstance(n,str) or Path(n).name!=n or not n or not all(c.isalnum() or c in ' ._-' for c in n) or Path(n).suffix.lower() not in ('.txt','.md','.json') or n in originals:raise ValueError('원고 이름 확인')
                p=work/n
                if p.is_symlink() or not p.resolve().parent==work.resolve() or not p.is_file() or p.stat().st_nlink!=1 or p.stat().st_size>500000:raise ValueError('일반 원고만 허용')
                originals[n]=p.read_bytes()
            figures=q.get('figure_turns',[])
            if type(figures) is not list or len(figures)+len(originals)>12:raise ValueError('선택 개수 초과')
            from .workspace_assets import figure
            for turn in figures:
                name=f'figure_{turn}.svg'
                if name in originals:raise ValueError('선택 이름 중복')
                originals[name]=figure(t.store,t.pid,t.tid,turn)
            mapped={};reserved={n.lower() for n in originals};counter=0
            for name,data in originals.items():
                local=name
                if not NAME.fullmatch(local):
                    suffix=Path(name).suffix.lower();suffix=suffix if NAME.fullmatch('f'+suffix) else '.bin'
                    while True:
                        counter+=1;local=f'input_{counter:02d}{suffix}'
                        if local.lower() not in reserved:break
                mapped[local]=data
        res=run_python(source,mapped)
        t.bench_recipe=(source,mapped)
        t.bench_checks={}
        candidates=t.bench.stage(res['outputs']) if res['ok'] else []
        t.bench_latest={c['ref'] for c in candidates}
        return dict(ok=res['ok'],status=res['status'],stdout=res['stdout'],candidates=candidates)
    ref=q.get('ref')
    if ref not in t.bench_latest:raise ValueError('최근 실행에서 생성한 파일만 선택할 수 있습니다.')
    if op=='verify':
        t.bench_verified.discard(ref)
        _,name,data=t.bench.select(ref)
        res=run_python(q['source'],{name:data})
        if res['ok']:
            t.bench_verified.add(ref)
            t.bench_checks[ref]=q['source']
        return dict(ok=res['ok'],status=res['status'],stdout=res['stdout'])
    if op=='select' and ref in t.bench_verified:
        t.art=t.bench.select(ref)
        if t.art[1].lower().endswith('.pdf'):
            source,inputs=t.bench_recipe
            recipe={'type':'python_pdf','source':source,'verify':t.bench_checks[ref],'files':list(inputs)}
            t.record=json.dumps({'doc':recipe,'inputs':{n:base64.b64encode(b).decode() for n,b in inputs.items()}},
                                ensure_ascii=False)
        return dict(ok=True,selected=t.art[1])
    raise ValueError('결과 파일을 검수한 뒤 선택하세요.')
