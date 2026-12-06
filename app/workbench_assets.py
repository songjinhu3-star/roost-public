"""Turn-local asset boundary. Construct only from trusted request context; no filesystem I/O."""
import base64
import re
import secrets
import unicodedata
import uuid

MAX_FILE = 8 << 20
MAX_TOTAL = 24 << 20
MAX_FILES = 12
_HISTORY = {'saved': ('desk_originals', 'raw'), 'artifact': ('desk_artifacts', 'data')}


def _name(name):
    if type(name) is not str:
        raise ValueError('파일명은 문자열이어야 합니다.')
    name = unicodedata.normalize('NFKC', name)
    if (not 1 <= len(name) <= 120 or name.startswith(('.', '-', ' ')) or name.endswith(('.', ' '))
            or not all(c.isalnum() or c in ' ._()-' for c in name)
            or re.fullmatch(r'CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9]', name.split('.')[0].rstrip(), re.I)
            or name.lower().endswith(('.lnk','.url','.website','.webloc','.desktop','.symlink','.library-ms','.search-ms','.scf','.appref-ms','.application','.pif','.wsh','.hta','.settingcontent-ms','.searchconnector-ms'))):
        raise ValueError('경로·링크가 아닌 안전한 파일명만 허용됩니다.')
    return name


def _unique(name, used):
    head, dot, ext = name.rpartition('.')
    if not dot: head, ext = name, ''
    else: ext = dot+ext
    candidate = name
    n = 1
    while candidate.casefold() in used:
        n += 1
        candidate = f'{head} ({n}){ext}'
    used.add(candidate.casefold())
    return candidate


class WorkbenchAssets:
    """One instance per Tools/turn. Never deserialize project/thread/refs from a model as context."""
    def __init__(self, store, project, thread, current_files=(), source_artifact=None):
        self.source_artifact = source_artifact
        self._store = store
        self._owner = (project, thread)
        self._items = {}
        self._candidates = {}
        self._output_total = 0
        if not all(type(v) is str and v for v in self._owner): raise ValueError('대화 범위가 필요합니다.')
        if not isinstance(current_files,(list,tuple)) or len(current_files)>MAX_FILES: raise ValueError('현재 첨부 개수 제한 초과')
        total = 0
        for f in current_files:
            if type(f) is not dict: raise ValueError('잘못된 첨부')
            name = _name(f.get('name')); encoded = f.get('data')
            if type(encoded) is not str or len(encoded) > ((MAX_FILE+2)//3)*4: raise ValueError('현재 첨부 크기 또는 형식 오류')
            raw = base64.b64decode(encoded,validate=True); total += len(raw)
            if len(raw)>MAX_FILE or total>MAX_TOTAL: raise ValueError('현재 첨부 용량 제한 초과')
            self._add('current',name,len(raw),raw)
        for kind,(table,col) in _HISTORY.items():
            rows=store.all(f'SELECT f.id,f.name,length(f.{col}) AS size FROM {table} f JOIN desk_turns t ON t.rowid=f.turn WHERE t.project=? AND t.thread=? AND typeof(f.{col})=\'blob\' AND length(f.{col})<=? ORDER BY (f.id=?) DESC,f.turn DESC,f.id DESC LIMIT 100', (*self._owner,MAX_FILE,source_artifact if kind=='artifact' else None))
            for row in rows:
                try: name=_name(row['name'])
                except ValueError: continue  # paths/shortcuts are never selectable
                self._add(kind,name,row['size'],row['id'])

    def _add(self,kind,name,size,key):
        self._items[secrets.token_urlsafe(24)] = (kind,name,size,key)

    def inventory(self):
        rows = []
        for ref, (kind, name, size, key) in self._items.items():
            row = dict(ref=ref, kind=kind, name=name, size=size)
            if kind == 'artifact' and key == self.source_artifact:
                row['selected_for_revision'] = True
            rows.append(row)
        return rows

    def inputs(self, refs):
        if type(refs) is not list or len(refs)>MAX_FILES: raise ValueError('선택 개수 제한 초과')
        rows=[]; size=0; seen=set()
        for ref in refs:
            if type(ref) is not str or ref not in self._items or ref in seen: raise ValueError('현재 턴의 서로 다른 입력 참조가 필요합니다.')
            seen.add(ref); item=self._items[ref];size+=item[2];rows.append(item)
        if size>MAX_TOTAL: raise ValueError('선택한 입력 용량 제한 초과')
        result={};used=set()
        for kind,name,size,key in rows:
            if kind=='current': raw=key
            else:
                table,col=_HISTORY[kind]
                row=self._store.one(f'SELECT f.name,f.{col} AS raw FROM {table} f JOIN desk_turns t ON t.rowid=f.turn WHERE t.project=? AND t.thread=? AND f.id=? AND typeof(f.{col})=\'blob\' AND length(f.{col})=?',(*self._owner,key,size))
                if not row or _name(row['name'])!=name: raise ValueError('원본이 변경되었거나 대화에 없습니다.')
                raw=row['raw']
            result[_unique(name,used)]=raw
        return result

    def stage(self, outputs):
        """Accept only the trusted runner's collected regular files, never paths or model blobs."""
        if type(outputs) is not dict or len(outputs)+len(self._candidates)>MAX_FILES: raise ValueError('후보 개수 제한 초과')
        batch={}; total=self._output_total;used={n.casefold() for n,_ in self._candidates.values()}
        for name,raw in outputs.items():
            if type(raw) is not bytes or len(raw)>MAX_FILE: raise ValueError('후보는 제한된 바이트여야 합니다.')
            total+=len(raw)
            if total>MAX_TOTAL: raise ValueError('후보 용량 제한 초과')
            batch[secrets.token_urlsafe(24)]=(_unique(_name(name),used),raw)
        self._candidates.update(batch);self._output_total=total
        return [dict(ref=r,name=n,size=len(b)) for r,(n,b) in batch.items()]

    def select(self, ref):
        """Explicit selection -> existing Tools.art contract; no DB write or link publication here."""
        if type(ref) is not str or ref not in self._candidates: raise ValueError('현재 턴의 결과 후보를 선택하세요.')
        return (uuid.uuid4().hex,*self._candidates[ref])
