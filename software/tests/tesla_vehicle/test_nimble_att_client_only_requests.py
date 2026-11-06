"""F2: real ATT request injection into the pinned NimBLE host code, before and after sdk.patch.

Compiles the SDK's own ble_att.c (pristine pinned file, then the same file with the ble_att.c section of
lib-builder/nimble-init-v2/sdk.patch applied) together with the real ble_att_svr.c/ble_att_cmd.c and the
SDK's generated sdkconfig.h (BLE_GATTS=0 client-only build) for the host. Only the layers below ATT are
fakes (tests/tesla_vehicle/host/nimble_att_request_harness.c). Peer MTU_REQ/READ_REQ/... PDUs are
injected through ble_att_rx_extended(); the recorded transmitted PDUs are checked.
RED is part of the test: the pristine client-only code must fail (requests dropped without response),
otherwise the test would not detect the defect it guards.
"""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

S = Path(__file__).resolve().parents[2]
SDK_ROOT = Path(os.environ.get('TESLA_BLE_SDK_SOURCE_ROOT', str(S / '.pio/tesla-sdk')))
IDF = Path(os.environ.get('TESLA_BLE_HOST_IDF_SOURCE', str(SDK_ROOT / 'esp-idf-secure')))
BUILDER = Path(os.environ.get('TESLA_BLE_HOST_FRAMEWORK_SOURCE', str(SDK_ROOT / 'builder')))
NAME = 'components/bt/host/nimble/nimble/nimble/host/src/ble_att.c'
HOST = S / 'tests/tesla_vehicle/host'
N = IDF / 'components/bt/host/nimble'


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class ClientOnlyAttRequests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        policy = json.loads((S / 'lib-builder/nimble-init-v2/source-policy.json').read_text())
        cls.entry = policy['files'][NAME]
        cls.td = tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR'))
        t = Path(cls.td.name)
        patch = str(S / 'lib-builder/nimble-init-v2/sdk.patch')
        # tesla_sdk.py prepare applies sdk.patch in place, so the SDK tree may hold either the
        # pinned pristine file or the exact patched file. Derive both from it via the policy hashes.
        pristine_root = t / 'pristine'
        pristine = pristine_root / NAME
        pristine.parent.mkdir(parents=True)
        shutil.copy2(IDF / NAME, pristine)
        if sha(pristine) == cls.entry['after_sha256']:
            subprocess.run(['git', 'apply', '-R', '--include=' + NAME, patch], cwd=pristine_root, check=True)
        assert sha(pristine) == cls.entry['before_sha256'], 'SDK ble_att.c is neither pinned pristine nor policy-patched'
        patched_root = t / 'patched'
        (patched_root / NAME).parent.mkdir(parents=True)
        shutil.copy2(pristine, patched_root / NAME)
        subprocess.run(['git', 'apply', '--include=' + NAME, patch], cwd=patched_root, check=True)
        assert sha(patched_root / NAME) == cls.entry['after_sha256']
        cls.sources = {'pristine': pristine, 'patched': patched_root / NAME}
        inc = [HOST / 'nimble_shim', BUILDER / 'build/config', N / 'nimble/nimble/host/src', N / 'nimble/nimble/host/include',
               N / 'nimble/nimble/include', N / 'nimble/porting/nimble/include', N / 'port/include',
               N / 'nimble/porting/npl/linux/include', N / 'nimble/nimble/host/util/include',
               N / 'nimble/nimble/host/store/config/include', N / 'nimble/nimble/transport/include',
               IDF / 'components/bt/porting/include', IDF / 'components/bt/include/esp32/include',
               IDF / 'components/bt/common/osi/include', IDF / 'components/bt/common/include']
        flags = ['gcc', '-DESP_PLATFORM', '-include', str(HOST / 'nimble_shim/esp_err.h'), '-std=gnu17', '-g', '-w']
        flags += ['-I' + str(p) for p in inc]
        if os.environ.get('TESLA_ATT_SANITIZE') == '1':
            flags += ['-fsanitize=address,undefined', '-fno-omit-frame-pointer']
        cls.exe = {}
        for label, src in cls.sources.items():
            exe = t / ('run-' + label)
            subprocess.run(flags + ['-x', 'c', str(src), str(N / 'nimble/nimble/host/src/ble_att_svr.c'),
                                    str(N / 'nimble/nimble/host/src/ble_att_cmd.c'),
                                    str(HOST / 'nimble_att_request_harness.c'), '-o', str(exe)], check=True)
            cls.exe[label] = exe

    @classmethod
    def tearDownClass(cls):
        cls.td.cleanup()

    def run_exe(self, label):
        r = subprocess.run([str(self.exe[label])], capture_output=True, text=True)
        print(f'--- {label} rc={r.returncode}\n{r.stdout}{r.stderr}', flush=True)
        return r

    def test_sources_are_the_pinned_policy_files(self):
        self.assertEqual(sha(self.sources['pristine']), self.entry['before_sha256'])
        self.assertEqual(sha(self.sources['patched']), self.entry['after_sha256'])

    def test_red_pristine_client_only_drops_requests(self):
        r = self.run_exe('pristine')
        self.assertEqual(r.returncode, 1)
        self.assertIn('FAIL MTU_REQ(512) -> exactly one ERROR_RSP', r.stdout)
        self.assertIn('FAIL READ_REQ(handle 3) -> exactly one ERROR_RSP', r.stdout)
        self.assertIn('FAIL defer queue full: MTU_REQ', r.stdout)

    def test_green_patched_answers_every_request(self):
        r = self.run_exe('patched')
        self.assertEqual(r.returncode, 0)
        self.assertNotIn('FAIL', r.stdout)
        self.assertIn('PASS MTU_REQ answer keeps ATT MTU unchanged', r.stdout)


if __name__ == '__main__':
    unittest.main()
