"""Preassembled trusted fixture modules; no guest WAT parser in the runtime."""
from pathlib import Path
import unittest
from unittest.mock import patch
from app import workspace_wasm as wasm


def binary(payload):
    return wasm.MAGIC + bytes.fromhex(payload)


MUL = binary('0105016000017f03020100070801046d61696e00000a09010700410641076c0b')
LOOP = binary('0105016000017f03020100070801046d61696e00000a0b01090003400c000b41000b')
START_LOOP = binary('0108026000006000017f0303020001070801046d61696e00010801000a0e02070003400c000b0b0400412a0b')
GROW = binary('0105016000017f030201000503010001070801046d61696e00000a08010600410240000b')
THREE_PAGES = binary('0105016000017f030201000503010003070801046d61696e00000a060104003f000b')
WASI = binary('0108026000006000017f02230116776173695f736e617073686f745f70726576696577310866645f7772697465000003020101070801046d61696e00010a0601040041010b')


class WasmTests(unittest.TestCase):
    def test_real_wasm(self):
        self.assertEqual(wasm.run_wasm(MUL), {'ok':True,'status':'ok','value':42})

    def test_fuel_for_main_and_start(self):
        for blob in (LOOP, START_LOOP):
            self.assertEqual(wasm.run_wasm(blob)['status'], 'fuel_limit')

    def test_memory_limit(self):
        self.assertEqual(wasm.run_wasm(THREE_PAGES)['status'], 'instantiation_failed')
        self.assertEqual(wasm.run_wasm(GROW), {'ok':True,'status':'ok','value':-1})

    def test_imports_and_entrypoint(self):
        self.assertEqual(wasm.run_wasm(WASI)['status'], 'imports_denied')
        self.assertEqual(wasm.run_wasm(wasm.MAGIC)['status'], 'invalid_entrypoint')

    def test_reject_nonbinary_and_missing_worker(self):
        for invalid in (b'(module)', 'path.wasm', MUL+b'a'*4096):
            self.assertEqual(wasm.run_wasm(invalid)['status'], 'invalid_binary')
        with patch.object(wasm,'PYTHON',Path(__file__).with_suffix('.missing')):
            self.assertEqual(wasm.run_wasm(MUL)['status'], 'runtime_unavailable')
