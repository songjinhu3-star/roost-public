"""Trial-only: run one import-free core WebAssembly binary, main() -> i32.
No paths, WAT, native/precompiled images, WASI, host functions or stdio for guests.
The fixed, trusted worker venv is provisioned separately; never install on demand.
Linear memory cap is not an OS process RSS limit. Fuel meters guest execution,
not compilation. A separate process deadline also covers compilation and startup.
"""
import json
import os
from pathlib import Path
import subprocess
import sys

VERSION = '51.0.0'
WHEEL_SHA256 = 'ee0f1c5da515e1b8caaeb755102421a610704777830771d06290fb1e37a9cc49'
PYTHON = Path(os.environ.get('ROOST_WASMTIME_PYTHON') or Path(__file__).resolve().parents[1]/'tools/wasmtime/python.exe')
MAGIC = b'\0asm\x01\0\0\0'
MAX_BYTES = 4096
MEMORY = 2 * 65536
FUEL = 10000
DEADLINE = 5


def _error(status):
    return {'ok': False, 'status': status}


def _valid(blob):
    return type(blob) is bytes and len(blob) <= MAX_BYTES and blob.startswith(MAGIC)


def _worker(blob):
    if not _valid(blob):
        return _error('invalid_binary')
    from importlib.metadata import version
    if version('wasmtime') != VERSION:
        return _error('runtime_unavailable')
    import wasmtime as w
    cfg = w.Config()
    cfg.consume_fuel = True
    cfg.parallel_compilation = False
    cfg.wasm_threads = cfg.wasm_memory64 = cfg.wasm_multi_memory = False
    cfg.wasm_gc = False
    cfg.wasm_stack_switching = cfg.wasm_exceptions = False
    cfg.max_wasm_stack = 128 * 1024
    cfg.memory_reservation = MEMORY
    cfg.memory_reservation_for_growth = 0
    engine = w.Engine(cfg)
    try:
        module = w.Module(engine, blob)
    except w.WasmtimeError:
        return _error('invalid_module')
    if module.imports:
        return _error('imports_denied')
    main = next((e.type for e in module.exports if e.name == 'main'), None)
    if not isinstance(main, w.FuncType) or main.params or main.results != [w.ValType.i32()]:
        return _error('invalid_entrypoint')
    store = w.Store(engine)
    store.set_limits(memory_size=MEMORY, table_elements=0, instances=1, tables=0, memories=1)
    store.set_fuel(FUEL)  # Includes module start function.
    try:
        instance = w.Instance(store, module, [])
        value = instance.exports(store)['main'](store)
    except w.Trap as exc:
        return _error('fuel_limit' if exc.trap_code == w.TrapCode.OUT_OF_FUEL else 'guest_trap')
    except w.WasmtimeError:
        return _error('instantiation_failed')
    return {'ok': True, 'status': 'ok', 'value': value}


def run_wasm(blob):
    if not _valid(blob):
        return _error('invalid_binary')
    if not PYTHON.is_file():
        return _error('runtime_unavailable')
    try:
        p = subprocess.run([str(PYTHON), '-I', '-B', str(Path(__file__).resolve()), '--worker'],
                           input=blob, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           timeout=DEADLINE, shell=False, cwd=PYTHON.parent,
                           env={'SystemRoot': os.environ.get('SystemRoot', r'C:\Windows')})
        if p.returncode == 0 and len(p.stdout) <= 128:
            return json.loads(p.stdout)
    except subprocess.TimeoutExpired:
        return _error('deadline')
    except (ValueError, OSError):
        pass
    return _error('runtime_unavailable')


if __name__ == '__main__' and sys.argv[1:] == ['--worker']:
    try:
        reply = _worker(sys.stdin.buffer.read(MAX_BYTES + 1))
    except Exception:
        reply = _error('runtime_unavailable')
    print(json.dumps(reply))
