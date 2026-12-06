import base64
import json
import os
import sys
import unittest
from unittest.mock import patch
from app import workbench_runner as r


class RunnerTests(unittest.TestCase):
    def test_missing_runtime_no_host_execution(self):
        with patch.object(sys,'platform','linux'), patch.object(r,'approved',return_value=None), patch.object(r.subprocess,'Popen') as launch:
            self.assertEqual(r.run_python('print(42)',{}),dict(ok=False,status='runtime_unavailable',stdout='',outputs={}))
            launch.assert_not_called()

    @unittest.skipUnless(sys.platform=='win32','Windows transport')
    def test_windows_bridge_only_no_fallback(self):
        with patch.dict(os.environ, {'ROOST_WORKBENCH_SCRIPT': str(r.Path(r.__file__).resolve())}), patch.object(r.subprocess,'run',side_effect=OSError('missing WSL')) as transport, patch.object(r.subprocess,'Popen') as fallback:
            result=r.run_python('print(42)',{})
            self.assertEqual(result['status'],'runtime_unavailable');fallback.assert_not_called();transport.assert_called_once()
            args=transport.call_args.args[0];self.assertEqual(args[0],r'C:\Windows\System32\wsl.exe');self.assertEqual(args[-1],'--bridge');self.assertNotIn('print(42)',args);self.assertEqual(json.loads(transport.call_args.kwargs['input'])['source'],'print(42)')

    def test_bad_input(self):
        for src,files in [('x',{'../a':b'x'}),('',{}),('x',{'ok':'text'}),('x',{'big':b'x'*(r.LIMIT+1)}),('x',{str(i):b'' for i in range(17)})]:
            self.assertEqual(r.run_python(src,files)['status'],'invalid_input')

    @unittest.skipUnless(sys.platform=='win32','Windows transport')
    def test_source_bridge_requires_operator_opt_in(self):
        with patch.dict(os.environ, {'ROOST_WORKBENCH_SCRIPT': '', 'LOCALAPPDATA': ''}), patch.object(r.subprocess,'run') as transport:
            self.assertEqual(r.run_python('print(42)',{})['status'],'runtime_unavailable')
            transport.assert_not_called()

    def test_busy(self):
        with r.SLOTS:self.assertEqual(r.run_python('x',{})['status'],'busy')

    def test_command(self):
        pin='sha256:'+'1'*64;args=r.opts(pin)
        for flag in ('--pull=never','--cap-drop=ALL','--security-opt=no-new-privileges','--read-only','--network=none','--user=65534:65534','--memory=256m','--memory-swap=256m','--pids-limit=32','--log-driver=none','--timeout=15',pin):self.assertIn(flag,args)
        self.assertFalse(set(args)&{'--privileged','--volume','--mount','--env-host'})

    def test_protocol_limits(self):
        packet=json.loads(r.payload('print(1)',{'in.bin':b'\xff'}));self.assertEqual(base64.b64decode(packet['inputs']['in.bin']),b'\xff')
        def decode(**kwargs):return r.decode(json.dumps(dict(status='ok',stdout='x',outputs={})|kwargs).encode())
        self.assertEqual(decode(outputs={'result': 'AA=='})['outputs'],{'result':b'\0'})
        for bad in [{'stdout':'x'*65537},{'outputs':{'../x':'AA=='}},{'outputs':{'x':'?'}},{'outputs':{'x':base64.b64encode(b'y'*(r.LIMIT+1)).decode()}}]:
            with self.assertRaises((ValueError,OverflowError)):decode(**bad)

    @unittest.skipUnless(sys.platform=='linux' and os.environ.get('WORKBENCH_ACCEPTANCE')=='1','requires approved local rootless Podman image')
    def test_live_container(self):
        result=r.run_python("from pathlib import Path\nprint('ok')\nPath('outputs/result.bin').write_bytes(Path('inputs/in.bin').read_bytes()[::-1])",{'in.bin':b'abc'})
        self.assertEqual(result,dict(ok=True,status='ok',stdout='ok\n',outputs={'result.bin':b'cba'}))
        self.assertFalse(r.run_python('while True: pass',{})['ok'])
        self.assertEqual(r.run_python("print('x'*70000)",{})['status'],'output_limit')
