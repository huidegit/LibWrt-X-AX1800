"""在临时目录验证真实 fwtool 和升级脚本，分区容量用扇区数模拟。"""

import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
GUARD = ROOT / 'ax1800/files/lib/upgrade/zz-ax1800.sh'
WIFI_GUARD = ROOT / 'ax1800/files/usr/libexec/ax1800-wifi'
FWTOOL = Path(os.environ.get('FWTOOL', 'staging_dir/host/bin/fwtool')).resolve()


class UpgradeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)

    def test_switch_layout(self):
        rule = Path('target/linux/qualcommax/image/ipq60xx.mk')
        dest = self.work / rule
        dest.parent.mkdir(parents=True)
        shutil.copyfile(ROOT / rule, dest)
        for size in ('12288', '6144', '12288'):
            subprocess.run(['sh', ROOT / 'ax1800/scripts/set-kernel-size.sh', size], cwd=self.work, check=True)
            text = dest.read_text()
            self.assertEqual(text.count('"ax1800_kernel_kib"'), 1)
            device = text.split('define Device/jdcloud_re-ss-01\n')[1].split('endef')[0]
            self.assertIn(f'IMAGE_METADATA := "ax1800_kernel_kib": {size}', device)
            self.assertIn(f'KERNEL_SIZE := {size}k', device)

    def test_layout_and_partition_bounds(self):
        image = self.work / 'sysupgrade.bin'
        (self.work / 'fwtool').symlink_to(FWTOOL)
        runner = '''
            board_name() { echo 'jdcloud,re-ss-01'; }
            . "$1"
            ax1800_part_sectors() {
                case "$1" in 0:HLOS) echo "$HLOS" ;; rootfs) echo 8 ;; *) return 1 ;; esac
            }
            if ! command -v jsonfilter >/dev/null; then
                jsonfilter() { python3 -c 'import sys,json; print(json.loads(sys.argv[1]).get(sys.argv[2][2:], ""))' "$2" "$4"; }
            fi
            platform_check_image "$2"
        '''
        for layout, sectors, ksize, rsize, expected in (
                (6144, 12288, 128, 4096, 0), (12288, 24576, 128, 4000, 0),
                (6144, 24576, 128, 2048, 74), (12288, 12288, 128, 2048, 74),
                (None, 24576, 128, 2048, 74), (6144, 12288, 6144 * 1024 + 1, 2048, 74),
                (12288, 24576, 128, 4097, 74), (6144, 12288, 0, 2048, 74)):
            with self.subTest(layout=layout, sectors=sectors, kernel=ksize, root=rsize):
                prefix = 'sysupgrade-jdcloud_re-ss-01/'
                with tarfile.open(image, 'w') as archive:
                    folder = tarfile.TarInfo(prefix)
                    folder.type = tarfile.DIRTYPE
                    archive.addfile(folder)
                    for name, length in [('CONTROL', 32), ('kernel', ksize), ('root', rsize)]:
                        entry = tarfile.TarInfo(prefix + name)
                        entry.size = length
                        archive.addfile(entry, io.BytesIO(bytes(length)))
                meta = {'ax1800_kernel_kib': layout} if layout else {}
                subprocess.run([FWTOOL, '-I', '-', image], input=json.dumps(meta).encode(), check=True)
                env = dict(os.environ, PATH=f"{self.work}:{os.environ['PATH']}", HLOS=str(sectors))
                result = subprocess.run(['sh', '-c', runner, 'test', GUARD, image], env=env,
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)


# The stub only needs named sections and single-token values. Keep each -t
# directory private until commit, so a failed invocation cannot affect a retry.
WIFI_UCI = '''#!/bin/sh
if [ -n "$FAIL_WIFI_KEY" ]; then
    case "$*" in *.key=*) exit 1 ;; esac
fi
if [ -n "$AX1800_TEST_REAL_UCI" ]; then
    exec "$AX1800_TEST_REAL_UCI" -c "$AX1800_CONFIG_DIR" -t "$UCI_SAVEDIR" "$@"
fi
exec python3 -S - "$@" <<'PY'
import os, sys
config = os.environ['AX1800_CONFIG_DIR'] + '/wireless'
savedir = os.environ['UCI_SAVEDIR']
args = sys.argv[1:]
while args[0] in ('-q', '-t'):
    if args.pop(0) == '-t':
        savedir = args.pop(0)
stage = savedir + '/wireless'
cmd, target = args
if cmd == 'commit':
    os.replace(stage, config)
    sys.exit()
sections = {}
for line in open(stage if os.path.exists(stage) else config):
    kind, name, value = line.split()
    if kind == 'config':
        options = []
        sections['wireless.' + value] = (name, options)
    else:
        options.append((kind, name, value))
if cmd == 'show':
    for section, (kind, _) in sections.items():
        print(section + '=' + kind)
    sys.exit()
key, _, value = target.partition('=')
section, _, option = key.rpartition('.')
if cmd == 'get':
    if key in sections:
        print(sections[key][0])
    else:
        values = [v for _, k, v in sections[section][1] if k == option]
        if not values:
            sys.exit(1)
        print(*values)
    sys.exit()
options = sections[section][1]
if cmd in ('set', 'delete'):
    options[:] = [row for row in options if row[1] != option]
if cmd != 'delete':
    options.append(({'set': 'option', 'add_list': 'list'}[cmd], option, value))
with open(stage, 'w') as out:
    for section, (kind, options) in sections.items():
        print('config', kind, section.split('.')[1], file=out)
        for row in options:
            print(*row, file=out)
PY
'''

WIFI_JSONFILTER = '''#!/usr/bin/env python3
import json, sys
value = json.load(open(sys.argv[2]))
expr = sys.argv[4]
for key in expr.removeprefix('@.').removesuffix('[*]').split('.'):
    if key not in value:
        sys.exit(1)
    value = value[key]
for item in value if expr.endswith('[*]') else [value]:
    print(item)
'''


class WifiTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        work = Path(tmp.name)
        config, savedir = work / 'config', work / 'uci-save'
        config.mkdir()
        savedir.mkdir()
        self.wireless = config / 'wireless'
        self.pending = config / '.ax1800-wifi-pending'
        self.pending.touch()
        self.report = work / 'root/ax1800-wifi.txt'
        self.defaults = work / 'defaults.json'
        self.settings = json.loads((ROOT / 'ax1800/config/defaults.json').read_text())
        wifi = self.settings['wifi']
        wifi.update(ssid_prefix='LabWiFi', pmf='2')
        wifi['band_2g']['channels'] = [11]
        wifi['band_5g']['channels'] = [149, 161]
        self.defaults.write_text(json.dumps(self.settings))
        self.env = dict(os.environ, PATH=f"{work}:{os.environ['PATH']}", TMPDIR=str(work),
                        UCI_SAVEDIR=str(savedir), AX1800_CONFIG_DIR=str(config),
                        AX1800_LOCK=str(work / 'wifi.lock'), AX1800_ROOT_DIR=str(self.report.parent),
                        AX1800_DEFAULTS_FILE=str(self.defaults))
        for name in ('wifi', 'logger', 'sleep'):
            (work / name).symlink_to('/bin/true')
        (work / 'uci').write_text(WIFI_UCI)
        (work / 'uci').chmod(0o755)
        if os.environ.get('AX1800_TEST_REAL_JSONFILTER'):
            (work / 'jsonfilter').symlink_to(Path(os.environ['AX1800_TEST_REAL_JSONFILTER']).resolve())
        else:
            (work / 'jsonfilter').write_text(WIFI_JSONFILTER)
            (work / 'jsonfilter').chmod(0o755)

    def add_radio(self, number, custom=False):
        radio = f'radio{number}'
        with self.wireless.open('a') as config:
            print('config wifi-device', radio, file=config)
            print('option band', ('2g', '5g')[number], file=config)
            print('option disabled', int(not custom), file=config)
            print('config wifi-iface default_' + radio, file=config)
            print('option device', radio, file=config)
            print('option mode ap', file=config)
            if custom:
                print('option ssid MyExistingWiFi\noption encryption psk2\noption key example-only', file=config)
            else:
                print('option ssid OpenWrt\noption encryption none', file=config)
            print('option disabled', int(not custom), file=config)

    def provision(self, *args, expected=0, **env):
        result = subprocess.run(['sh', WIFI_GUARD, *args], env={**self.env, **env}, capture_output=True)
        self.assertEqual(result.returncode, expected)
        self.assertEqual(self.pending.exists(), expected != 0)

    def check_radio(self, number):
        # Read the committed file directly. A staged value can survive a missing commit.
        sections = {}
        for line in self.wireless.read_text().splitlines():
            if not line.strip():
                continue
            kind, name, value = shlex.split(line)
            if kind == 'config':
                section = sections[value] = {}
            elif kind == 'list':
                section.setdefault(name, []).append(value)
            else:
                section[name] = value
        radio = sections[f'radio{number}']
        iface = sections[f'default_radio{number}']
        self.assertEqual(radio['channels'], (['11'], ['149', '161'])[number])
        self.assertEqual(radio['htmode'], ('HE20', 'HE80')[number])
        self.assertEqual(radio['disabled'], '0')
        self.assertEqual(iface['disabled'], '0')
        self.assertEqual(iface['ieee80211w'], '2')
        self.assertEqual(iface['encryption'], 'sae-mixed')
        self.assertEqual(self.report.stat().st_mode & 0o777, 0o600)
        self.assertTrue(re.fullmatch(r'LabWiFi-[0-9A-F]{6}', iface['ssid']))
        self.assertTrue(re.fullmatch(r'[0-9a-f]{32}', iface['key']))
        self.assertTrue(self.report.read_text().splitlines() == [
            f"Wi-Fi SSID: {iface['ssid']}", f"Wi-Fi password: {iface['key']}"])

    def test_wifi_delayed_5g(self):
        self.add_radio(0)
        self.provision(expected=1)
        self.check_radio(0)
        first_report = self.report.read_bytes()
        self.add_radio(1)
        self.provision('retry')
        self.assertTrue(self.report.read_bytes() == first_report)
        self.check_radio(0)
        self.check_radio(1)

    def test_wifi_preserves_custom_aps(self):
        for number in (0, 1):
            self.add_radio(number, custom=True)
        original = self.wireless.read_bytes()
        self.provision()
        self.assertTrue(self.wireless.read_bytes() == original)
        self.assertFalse(self.report.exists())

    def check_retry(self, **env):
        for number in (0, 1):
            self.add_radio(number)
        disabled = self.wireless.read_bytes()
        self.provision(expected=1, **env)
        self.assertTrue(self.wireless.read_bytes() == disabled)
        # The normal boot-time commit must have no partial changes to apply.
        delta = Path(self.env['UCI_SAVEDIR']) / 'wireless'
        self.assertFalse(delta.exists() and delta.stat().st_size)
        self.defaults.write_text(json.dumps(self.settings))
        self.provision('retry')
        self.check_radio(0)
        self.check_radio(1)

    def test_wifi_missing_setting(self):
        incomplete = json.loads(self.defaults.read_text())
        del incomplete['wifi']['pmf']
        self.defaults.write_text(json.dumps(incomplete))
        self.check_retry()

    def test_wifi_failed_key_write(self):
        self.check_retry(FAIL_WIFI_KEY='1')
