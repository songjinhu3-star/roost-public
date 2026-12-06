"""Current-turn or same-project/thread code attachment adapter (no path arguments)."""
import base64
import hashlib
import json
import uuid

from .workspace_code_review import review_code
from .workspace_compute import SOURCE


def fail(code):
    return {'ok': False, 'status': code}


def dispatch(tools, args):
    try:
        query = args['query']
        if type(query) is not str or len(query) > 32768:
            return fail('invalid_query')
        q = json.loads(query)
        if type(q) is not dict:
            return fail('invalid_query')
        op = q.get('action', q.get('op'))
        allowed = {'action', 'op', 'number'}
        if op == 'apply':
            allowed.update(('expected_sha256', 'revised', 'before_cases', 'after_cases'))
        if op not in ('inspect', 'apply') or q.keys() - allowed or ('op' in q and 'action' in q):
            return fail('invalid_query')
        if 'number' in q:
            k = q['number']
            if type(k) is not int or not 0 < k < 2**63:
                return fail('invalid_number')
            row = tools.store.one('SELECT f.name,f.raw FROM desk_originals f JOIN desk_turns t ON t.rowid=f.turn WHERE t.project=? AND t.thread=? AND f.id=? AND length(f.raw)<=?', (tools.pid, tools.tid, k, SOURCE))
            if row is None:
                return fail('attachment_unavailable')
            name, raw = row['name'], row['raw']
        else:
            files = [f for f in tools.current_files if f['name'].endswith('.py')]
            if len(files) != 1:
                return fail('need_one_current_py')
            name, data = files[0]['name'], files[0]['data']
            if type(data) is not str or len(data) > ((SOURCE+2)//3)*4:
                return fail('invalid_attachment')
            raw = base64.b64decode(data, validate=True)
        if not (type(name) is str and 3 < len(name) <= 128 and name.endswith('.py') and not name.startswith('.') and all(c.isalnum() or c in ' _.-' for c in name) and type(raw) is bytes and 0 < len(raw) <= SOURCE and raw.isascii() and all(c in (9,10,13) or 32 <= c <= 126 for c in raw)):
            return fail('invalid_attachment')
        if op == 'inspect':
            return dict(ok=True, status='inspected', filename=name, sha256=hashlib.sha256(raw).hexdigest(), source=raw.decode('ascii'), runtime='python-subset')
        revised = q.get('revised')
        if type(revised) is not str or not revised.isascii() or len(revised)>SOURCE:
            return fail('invalid_revision')
        result = review_code(name, raw, revised.encode('ascii'), q.get('expected_sha256'), q.get('before_cases'), q.get('after_cases'))
        bundle = result.pop('bundle')
        if result['ok']:
            tools.art = (uuid.uuid4().hex, 'code-review.zip', bundle)
            tools.record = None
            tools.seen.clear()
        return result
    except (ValueError, KeyError, TypeError, RecursionError):
        return fail('invalid_request')
    except Exception:
        return fail('tool_unavailable')
