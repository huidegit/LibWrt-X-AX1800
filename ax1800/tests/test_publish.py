"""只模拟 GitHub 响应，不需要网络或登录。"""

import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import publish


class PublishTest(unittest.TestCase):
    def setUp(self):
        self.info = {'tag': 'test', 'commit': 'a' * 40,
                     'files': {'assets/factory.bin': '1' * 64, 'assets/sysupgrade.bin': '2' * 64}}
        self.assets = []
        self.uploads = []

    def fake_gh(self, *args):
        if args[0] == 'api':
            return self.info['commit']
        if args[1] == 'view':
            return json.dumps({'isDraft': True, 'targetCommitish': self.info['commit'], 'assets': self.assets})
        if args[1] == 'upload':
            self.uploads.append([p.name for p in args if isinstance(p, Path)])
            raise subprocess.CalledProcessError(1, 'gh')
        self.fail(f'不应公开 Release: {args}')

    def interrupted(self):
        with patch.object(publish, 'stage', return_value=self.info), \
             patch.object(publish, 'gh', side_effect=self.fake_gh), \
             patch.object(publish.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)), \
             patch.object(publish, 'append_repo') as push, \
             patch.object(publish, 'record_upstream') as record:
            with self.assertRaises(SystemExit):
                publish.publish(Path('.'))
            push.assert_not_called()
            record.assert_not_called()

    def test_dropped_upload_preserves_existing_asset(self):
        self.assets.append({'name': 'factory.bin', 'state': 'uploaded', 'digest': 'sha256:' + '1' * 64})
        self.interrupted()
        self.assertTrue(self.uploads)
        self.assertTrue(all(batch == ['sysupgrade.bin'] for batch in self.uploads))

    def test_mixed_draft_stops_before_upload(self):
        self.assets.append({'name': 'factory.bin', 'state': 'uploaded', 'digest': 'sha256:' + '9' * 64})
        self.interrupted()
        self.assertFalse(self.uploads)
