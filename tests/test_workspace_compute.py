import unittest
from unittest.mock import patch

from app import workspace_compute as wc


class ComputeTests(unittest.TestCase):
    def run_guest(self, code):
        return wc.run_code('python-subset', code)

    def rejected(self, code, status=None):
        result = self.run_guest(code)
        self.assertIs(result['ok'], False, result)
        self.assertEqual(result['output'], '')
        if status:
            self.assertEqual(result['status'], status)

    def test_sum_and_assert(self):
        result = self.run_guest('i=0\ns=0\nwhile i<10:\n i=i+1\n s=s+i\nassert s==55\nprint(s)')
        self.assertEqual(result, dict(ok=True, status='ok', output='55\n'))

    def test_infinite_loop(self):
        self.rejected('while 1:\n pass', 'cpu_limit')

    def test_output_boundary(self):
        base = 'x=0\nwhile x<512:\n print(0)\n x=x+1'
        self.assertEqual(len(self.run_guest(base)['output']), 1024)
        self.rejected(base+'\nprint(0)', 'output_limit')

    def test_variable_memory_boundary(self):
        code = '\n'.join(f'v{i}=0' for i in range(32))
        self.assertTrue(self.run_guest(code)['ok'])
        self.rejected(code+'\nv32=1', 'memory_limit')

    def test_integer_bounds(self):
        self.rejected('print(9223372036854775807+1)', 'integer_limit')
        self.assertEqual(self.run_guest('print(-7//3)')['output'], '-3\n')

    def test_no_host_interfaces(self):
        for code in ['import os', 'open(1)', 'socket()', 'getenv(1)', 'system(1)',
                     'if 0:\n open(1)', 'print(x.y)', 'print(x[0])', 'x=[]',
                     'def fn():\n pass', 'print(2**3)', 'print("text")']:
            with self.subTest(code=code):
                self.rejected(code)

    def test_source_bounds(self):
        self.rejected(' '*2049, 'source_limit')
        self.rejected('x=1\n'*80, 'source_limit')

    def test_fail_closed(self):
        with patch.object(wc, '_program', side_effect=RuntimeError('private diagnostic')):
            self.rejected('print(1)', 'runtime_unavailable')
        self.assertEqual(wc.run_code('python', 'print(1)')['status'], 'unsupported_language')

    def test_no_state_or_partial_output_on_failure(self):
        self.assertTrue(self.run_guest('x=123')['ok'])
        self.rejected('print(x)', 'undefined_variable')
        self.rejected('print(1)\nassert 0', 'assertion_failed')
        self.rejected('print(0//0)', 'division_by_zero')
