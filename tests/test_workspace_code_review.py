import hashlib
import io
import json
import unittest
import zipfile
from unittest.mock import patch

from app.workspace_code_review import review_code


class ReviewTests(unittest.TestCase):
    def review(self, **changes):
        original = b'print(x+1)\r\n'
        args = dict(filename='계산.py', original=original, revised=b'print(x*2)',
                    expected_sha256=hashlib.sha256(original).hexdigest(),
                    before_cases=[dict(inputs={'x': 3}, output='4\n')],
                    after_cases=[dict(inputs={'x': 3}, output='6\n'),
                                 dict(inputs={'x': -2}, output='-4\n')])
        args.update(changes)
        return review_code(**args)

    def test_bundle(self):
        original = b'print(x+1)\r\n'
        result = self.review(original=original)
        self.assertTrue(result['ok'], result)
        with zipfile.ZipFile(io.BytesIO(result['bundle'])) as z:
            self.assertEqual(set(z.namelist()), {'revised.py', 'changes.diff', 'verification.json'})
            self.assertEqual(z.read('revised.py'), b'print(x*2)')
            self.assertEqual(z.read('changes.diff'), b'--- original.py\n+++ revised.py\n@@ -1 +1 @@\n-print(x+1)\r\n+print(x*2)\n\\ No newline at end of file\n')
            report = json.loads(z.read('verification.json'))
            self.assertEqual(report, result['report'])
            self.assertEqual(report['original_sha256'], hashlib.sha256(original).hexdigest())
            self.assertEqual(report['revised_sha256'], hashlib.sha256(z.read('revised.py')).hexdigest())
            self.assertFalse(report['general_python'] or report['os_execution'])
            self.assertEqual([len(report[k]) for k in ('before','after')], [1,2])

    def test_integrity_gate(self):
        for args, status in [({'expected_sha256': '0'*64}, 'original_hash_mismatch'),
                             ({'revised': b'print(x+1)\r\n'}, 'unchanged')]:
            with patch('app.workspace_code_review.vm.run_code') as execute:
                r = self.review(**args)
                self.assertEqual(r['status'], status)
                self.assertIsNone(r['bundle'])
                execute.assert_not_called()

    def test_reject_paths_and_bad_cases(self):
        for args in [dict(filename='../item.py'), dict(original='item.py'), dict(filename='bad.js'),
                     dict(after_cases=[]), dict(after_cases=[dict(error='division_by_zero')]),
                     dict(after_cases=[dict(inputs={'x;print(1)': 3}, output='6\n')])]:
            self.assertIsNone(self.review(**args)['bundle'])

    def test_expected_baseline_error(self):
        old = b'print(3//x)'
        r = self.review(original=old, expected_sha256=hashlib.sha256(old).hexdigest(),
                        before_cases=[dict(inputs={'x':0}, error='division_by_zero')])
        self.assertTrue(r['ok'], r)

    def test_failures_reported_separately(self):
        for key in ('before_cases', 'after_cases'):
            r = self.review(**{key:[dict(inputs={'x': 3}, output='999\n')]})
            self.assertEqual(r['status'], 'verification_failed')
            self.assertIsNone(r['bundle'])
            self.assertFalse(r['report'][key.split('_')[0]][0]['passed'])

    def test_no_execution_fallback(self):
        for src, status in [(b'import os', 'unsupported_syntax'), (b'while 1: pass','cpu_limit')]:
            r = self.review(revised=src)
            self.assertEqual(r['report']['after'][0]['actual_status'], status)
            self.assertIsNone(r['bundle'])
        with patch('app.workspace_code_review.vm.run_code', side_effect=RuntimeError):
            self.assertEqual(self.review()['status'], 'review_unavailable')
