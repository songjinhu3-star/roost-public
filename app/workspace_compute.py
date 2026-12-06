"""Bounded integer-only Python subset. This interpreter never executes Python bytecode.

run_code('python-subset', source) -> {ok, status, output}. One fresh state per call.
Syntax: integer literals, variables, + - * // %, comparisons, if/else, while,
assert and print(integer). No other expressions, statements, inputs or host APIs.
Limits apply per invocation, not to concurrent callers or the enclosing server.
"""
import ast
import io
import operator
import tokenize

SOURCE = 2048
TOKENS = 256
NODES = 256
DEPTH = 24
FUEL = 10000
VARIABLES = 32
OUTPUT = 1024
INT_BITS = 63

_BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
           ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod}
_COMPARE = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt,
            ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge}


class _Stop(Exception):
    pass


def _need(condition, status='unsupported_syntax'):
    if not condition:
        raise _Stop(status)


def _integer(value):
    _need(type(value) is int and value.bit_length() <= INT_BITS, 'integer_limit')
    return value


def _variable(node):
    _need(type(node) is ast.Name and node.id.isascii() and len(node.id) <= 32
          and not node.id.startswith('_') and node.id != 'print')
    return node.id


def _compile(node, depth=0):
    """Translate only recognized shapes into data. No guest object or callable escapes."""
    _need(depth <= DEPTH, 'source_limit')
    child = lambda n: _compile(n, depth + 1)
    block = lambda ns: tuple(child(n) for n in ns)
    kind = type(node)
    if kind is ast.Module:
        return block(node.body)
    if kind is ast.Assign and len(node.targets) == 1:
        return ('set', _variable(node.targets[0]), child(node.value))
    if kind is ast.Expr:
        call = node.value
        _need(type(call) is ast.Call and type(call.func) is ast.Name and call.func.id == 'print'
              and len(call.args) == 1 and not call.keywords)
        return ('print', child(call.args[0]))
    if kind is ast.Assert and node.msg is None:
        return ('assert', child(node.test))
    if kind is ast.If:
        return ('if', child(node.test), block(node.body), block(node.orelse))
    if kind is ast.While and not node.orelse:
        return ('while', child(node.test), block(node.body))
    if kind is ast.Pass:
        return ('pass',)
    if kind is ast.Name:
        return ('var', _variable(node))
    if kind is ast.Constant:
        return ('num', _integer(node.value))
    if kind is ast.UnaryOp and type(node.op) in (ast.USub, ast.UAdd):
        return ('signed', -1 if type(node.op) is ast.USub else 1, child(node.operand))
    if kind is ast.BinOp and type(node.op) in _BINARY:
        return ('binary', _BINARY[type(node.op)], child(node.left), child(node.right))
    if kind is ast.Compare and len(node.ops) == 1 and type(node.ops[0]) in _COMPARE:
        return ('compare', _COMPARE[type(node.ops[0])], child(node.left), child(node.comparators[0]))
    raise _Stop('unsupported_syntax')


def _program(source):
    _need(type(source) is str and 0 < len(source) <= SOURCE and source.isascii(), 'source_limit')
    # Bound parser input and exclude strings (including f-strings), floats and comments.
    for i, token in enumerate(tokenize.generate_tokens(io.StringIO(source).readline), 1):
        _need(i <= TOKENS and len(token.string) <= 64, 'source_limit')
        _need(token.type in (tokenize.NAME, tokenize.NUMBER, tokenize.OP, tokenize.NEWLINE,
                             tokenize.NL, tokenize.INDENT, tokenize.DEDENT, tokenize.ENDMARKER))
        if token.type == tokenize.NUMBER:
            _need(token.string.isdecimal() and len(token.string) <= 19, 'integer_limit')
    tree = ast.parse(source, mode='exec')  # AST only; no eval/exec/bytecode compilation
    _need(sum(1 for _ in ast.walk(tree)) <= NODES, 'source_limit')
    return _compile(tree)


class _Machine:
    def __init__(self):
        self.vars = {}
        self.fuel = FUEL
        self.output = bytearray()

    def tick(self):
        self.fuel -= 1
        _need(self.fuel >= 0, 'cpu_limit')

    def value(self, inst):
        self.tick()
        op = inst[0]
        if op == 'num':
            return inst[1]
        if op == 'var':
            _need(inst[1] in self.vars, 'undefined_variable')
            return self.vars[inst[1]]
        if op == 'signed':
            return inst[1] * self.value(inst[2])
        if op in ('binary', 'compare'):
            result = inst[1](self.value(inst[2]), self.value(inst[3]))
            return int(result) if op == 'compare' else _integer(result)
        raise _Stop('runtime_unavailable')

    def run(self, block):
        for inst in block:
            self.tick()
            op = inst[0]
            if op == 'set':
                _need(inst[1] in self.vars or len(self.vars) < VARIABLES, 'memory_limit')
                self.vars[inst[1]] = self.value(inst[2])
            elif op == 'print':
                line = (str(self.value(inst[1])) + '\n').encode('ascii')
                _need(len(self.output) + len(line) <= OUTPUT, 'output_limit')
                self.output.extend(line)
            elif op == 'assert':
                _need(self.value(inst[1]), 'assertion_failed')
            elif op == 'if':
                self.run(inst[2] if self.value(inst[1]) else inst[3])
            elif op == 'while':
                while self.value(inst[1]):
                    self.run(inst[2])
            elif op != 'pass':
                raise _Stop('runtime_unavailable')


def run_code(language, source):
    try:
        _need(type(language) is str and language == 'python-subset', 'unsupported_language')
        program = _program(source)
        machine = _Machine()
        machine.run(program)
        return {'ok': True, 'status': 'ok', 'output': machine.output.decode('ascii')}
    except _Stop as exc:
        status = exc.args[0]
    except (SyntaxError, ValueError, tokenize.TokenError, RecursionError):
        status = 'invalid_source'
    except ZeroDivisionError:
        status = 'division_by_zero'
    except Exception:
        status = 'runtime_unavailable'
    return {'ok': False, 'status': status, 'output': ''}
