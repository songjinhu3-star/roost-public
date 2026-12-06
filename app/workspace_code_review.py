"""Review a chat attachment in memory, never a path. Caller MUST resolve the
attachment within the authorized current conversation and supply its recorded SHA256.
No upload lookup, filesystem access, general Python execution or router here.
Cases: [{'inputs': {'x': 4}, 'output': '8\n'}]; inputs default to {}.
Before-cases may alternatively specify 'error': 'assertion_failed' or 'division_by_zero'.
Every case starts a fresh python-subset machine with integer assignments prepended.
"""
import difflib
import hashlib
import io
import json
import re
import zipfile

from . import workspace_compute as vm


class _Invalid(ValueError):
    pass


def _require(ok, error):
    if not ok:
        raise _Invalid(error)


def _decode(data):
    _require(type(data) is bytes and 0 < len(data) <= vm.SOURCE, 'invalid_source_bytes')
    _require(data.isascii() and all(c in (9, 10, 13) or 32 <= c <= 126 for c in data)
             and b'\r' not in data.replace(b'\r\n', b''), 'invalid_source_bytes')
    _require(data.strip(), 'empty_source')
    return data.decode('ascii')


def _cases(source, cases, before):
    _require(type(cases) is list and 1 <= len(cases) <= 8, 'invalid_cases')
    results = []
    for number, case in enumerate(cases, 1):
        _require(type(case) is dict and len(case) <= 2 and set(case) <= {'inputs','output','error'}
                 and ('output' in case) != ('error' in case), 'invalid_cases')
        inputs = case.get('inputs', {})
        _require(type(inputs) is dict and len(inputs) <= 8, 'invalid_cases')
        prefix = ''
        for name, value in inputs.items():
            _require(type(name) is str and re.fullmatch('[a-zA-Z][a-zA-Z0-9_]{0,31}', name)
                     and type(value) is int and value.bit_length() <= vm.INT_BITS, 'invalid_cases')
            prefix += f'{name}={value}\n'
        expected = case.get('output', '')
        status = case.get('error', 'ok')
        _require(type(expected) is str and len(expected) <= vm.OUTPUT and expected.isascii()
                 and ('error' not in case or (before and type(status) is str and
                      status in ('assertion_failed', 'division_by_zero'))), 'invalid_cases')
        actual = vm.run_code('python-subset', prefix + source)
        results.append({'case': number, 'inputs': inputs.copy(), 'expected_status': status,
                        'actual_status': actual['status'], 'expected_output': expected,
                        'actual_output': actual['output'], 'passed': actual['status'] == status
                        and actual['ok'] == (status == 'ok') and actual['output'] == expected})
    return results


def _diff(old, new):
    # Split ONLY on LF to preserve CRLF and lack of final line ending byte-for-byte.
    patch = []
    for line in difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                     fromfile='original.py', tofile='revised.py'):
        patch.append(line)
        if not line.endswith('\n'):
            patch.append('\n\\ No newline at end of file\n')
    return ''.join(patch)


def review_code(filename, original, revised, expected_sha256, before_cases, after_cases):
    """Return {ok, status, report, bundle}; bundle is ZIP bytes only on verified change."""
    report = {'runtime': 'python-subset', 'general_python': False, 'os_execution': False}
    try:
        _require(type(filename) is str and 3 < len(filename) <= 128 and filename.endswith('.py')
                 and all(c.isalnum() or c in ' _.-' for c in filename) and not filename.startswith('.'),
                 'invalid_filename')
        old, new = _decode(original), _decode(revised)
        digest = hashlib.sha256(original).hexdigest()
        _require(type(expected_sha256) is str and expected_sha256 == digest, 'original_hash_mismatch')
        new_digest = hashlib.sha256(revised).hexdigest()
        report.update(filename=filename, original_sha256=digest, revised_sha256=new_digest)
        _require(new_digest != digest, 'unchanged')
        report['before'] = _cases(old, before_cases, True)
        report['after'] = _cases(new, after_cases, False)
        _require(all(c['passed'] for group in ('before','after') for c in report[group]), 'verification_failed')
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as archive:
            archive.writestr('revised.py', revised)
            archive.writestr('changes.diff', _diff(old, new))
            archive.writestr('verification.json', json.dumps(report, ensure_ascii=False, indent=2))
        return dict(ok=True, status='verified', report=report, bundle=buf.getvalue())
    except _Invalid as exc:
        status = str(exc)
    except Exception:
        status = 'review_unavailable'
    return dict(ok=False, status=status, report=report, bundle=None)
