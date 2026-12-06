"""Thread-owned inputs and outputs. No host paths, ambient directory access or writes."""
import base64
import re
from . import agent_figures


def inventory(store, project, thread):
    owner = (project, thread)
    rows = store.all('''SELECT f.id, f.name FROM desk_originals f JOIN desk_turns t ON t.rowid=f.turn WHERE t.project=? AND t.thread=? ORDER BY f.id DESC LIMIT 100''', owner)
    outputs = store.all('''SELECT f.id, f.name FROM desk_artifacts f JOIN desk_turns t ON t.rowid=f.turn WHERE t.project=? AND t.thread=? ORDER BY f.turn DESC LIMIT 100''', owner)
    figures = store.all('''SELECT rowid AS id FROM desk_turns WHERE project=? AND thread=? AND (instr(answer,'[[study-figure:')>0 OR instr(answer,'<svg')>0) ORDER BY rowid DESC LIMIT 100''',owner)
    return {'inputs':[dict(r) for r in rows], 'outputs':[dict(r) for r in outputs], 'figure_candidates':[r['id'] for r in figures]}


def figure(store,project,thread,turn):
    if type(turn) is not int:raise ValueError('그림 번호를 확인하세요.')
    row=store.one('SELECT answer FROM desk_turns WHERE project=? AND thread=? AND rowid=?',(project,thread,turn))
    if not row:raise ValueError('같은 대화의 그림만 사용할 수 있어요.')
    answer=row['answer'];m=re.search(r'\[\[study-figure:([A-Za-z0-9+/=]{1,100000})\]\]',answer)
    if m:svg=base64.b64decode(m[1],validate=True).decode('utf8')
    else:
        m=re.search(r'<svg\b[^>]*>.*?</svg>',answer,re.S)
        if not m:raise ValueError('정적 그림이 없어요.')
        svg=m[0]
    packed=agent_figures.pack('```svg\n'+svg+'\n```');m=re.fullmatch(r'\s*\[\[study-figure:([A-Za-z0-9+/=]+)\]\]',packed)
    if not m:raise ValueError('지원하지 않는 그림이에요.')
    return base64.b64decode(m[1],validate=True)


def output_pdf(store,project,thread,key):
    if not isinstance(key,str) or not re.fullmatch('[a-f0-9]{32}',key):raise ValueError('결과물 번호를 확인하세요.')
    row=store.one('SELECT f.name,f.data FROM desk_artifacts f JOIN desk_turns t ON t.rowid=f.turn WHERE t.project=? AND t.thread=? AND f.id=?',(project,thread,key))
    if not row or not row['name'].lower().endswith('.pdf'):raise ValueError('같은 대화의 PDF 결과물이 없어요.')
    return row['name'],row['data']
