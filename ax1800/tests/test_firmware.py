"""用项目的真实 fwtool 生成测试文件，不接触构建目录中的镜像。"""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
FWTOOL = os.environ.get('FWTOOL', 'staging_dir/host/bin/fwtool')


class FirmwareTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'test.bin'
        self.meta = {'supported_devices': ['jdcloud,re-ss-01'],
                     'version': {'board': 'jdcloud_re-ss-01', 'target': 'qualcommax/ipq60xx'}}

    def make_image(self, metadata):
        self.path.write_bytes(b'payload' * 1024)
        subprocess.run([FWTOOL, '-I', '-', self.path], input=metadata, check=True)
        return self.path.read_bytes()

    def check(self, expected, *options):
        before = self.path.read_bytes()
        proc = subprocess.run([sys.executable, SCRIPTS / 'verify-firmware.py', '--json', self.path, *options],
                              capture_output=True, encoding='utf-8')
        self.assertEqual(proc.returncode, 0 if expected else 1, proc.stdout + proc.stderr)
        self.assertIs(json.loads(proc.stdout)['ok'], expected)
        self.assertEqual(self.path.read_bytes(), before)

    def test_intact_and_damaged(self):
        data = self.make_image(json.dumps(self.meta).encode())
        self.check(True, '--expect', hashlib.sha256(data).hexdigest())
        self.check(False, '--expect', 'f' * 64)
        for bad in (b'', data[:-1], data[:-16], data + b'new tail', b'!' + data[1:],
                    data[:-8] + b'\x02' + data[-7:], data[:-4] + bytes(4)):
            with self.subTest(length=len(bad)):
                self.path.write_bytes(bad)
                self.check(False)

    def test_metadata_with_valid_crc(self):
        for wrong in (b'{', b'{}', b'[]', json.dumps(dict(self.meta, supported_devices=[])).encode(),
                      json.dumps(self.meta).replace('ipq60xx', 'ipq80xx').encode(),
                      json.dumps(self.meta).replace('jdcloud_', 'other_').encode()):
            self.make_image(wrong)
            self.check(False)

    def test_signature_and_sha_only(self):
        data = self.make_image(json.dumps(self.meta).encode())
        subprocess.run([FWTOOL, '-S', '-', self.path], input=b'signature', check=True)
        self.check(True)
        self.path.write_bytes(data + b'signature')
        digest = hashlib.sha256(self.path.read_bytes()).hexdigest()
        self.check(False, '--expect', digest)
        self.check(True, '--sha-only', '--expect', digest)
