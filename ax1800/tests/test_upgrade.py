"""在临时目录验证真实 fwtool 和升级脚本，分区容量用扇区数模拟。"""

import io
import json
import os
from pathlib import Path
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

    def test_late_radio_is_configured_during_first_boot(self):
        config = self.work / 'config'
        config.mkdir()
        uci = self.work / 'uci'
        uci.write_text(r'''#!/usr/bin/env python3
import os, shlex, sys
from pathlib import Path
path=Path(os.environ['UCI_CONFIG_DIR'])/'wireless'
args=sys.argv[1:]
if args and args[0]=='-q': args=args[1:]
if args[0]=='show':
    for line in path.read_text().splitlines():
        fields=shlex.split(line)
        if len(fields)==3 and fields[0]=='config': print('wireless.'+fields[2]+'='+fields[1])
        elif len(fields)==3 and fields[0]=='option': print("wireless."+fields[1]+"='"+fields[2]+"'")
elif args[0]=='get':
    key=args[1].split('.')
    section,option=key[1],key[2] if len(key)>2 else None
    lines=path.read_text().splitlines()
    current=None
    for line in lines:
        fields=shlex.split(line)
        if fields and fields[0]=='config':
            current=fields[2]
            if current==section and option is None:
                print(fields[1]); raise SystemExit(0)
        elif fields and fields[0]=='option' and current==section and fields[1]==option:
            print(fields[2]); raise SystemExit(0)
    raise SystemExit(1)
elif args[0] in ('set','add_list','delete'):
    key,value=(args[1].split('=',1)+[''])[:2] if args[0]!='delete' else (args[1],'')
    parts=key.split('.'); section,option=parts[1],parts[2]
    lines=path.read_text().splitlines(); out=[]; current=None; done=False
    for line in lines:
        fields=shlex.split(line)
        if fields and fields[0]=='config':
            current=fields[2]
        if current==section and len(fields)>=3 and fields[0] in ('option','list') and fields[1]==option:
            if args[0]=='add_list': out.append("\tlist "+option+" "+shlex.quote(value)); done=True; continue
            if args[0]=='set': out.append("\toption "+option+" "+shlex.quote(value)); done=True; continue
            continue
        out.append(line)
    if not done and args[0] in ('set','add_list'):
        index=max(i for i,line in enumerate(out)
                  if line.startswith('config ') and shlex.split(line)[2]==section)
        out.insert(index+1,"\toption "+option+" "+shlex.quote(value))
    path.write_text('\n'.join(out)+'\n')
elif args[0]=='commit': pass
else: raise SystemExit(2)
''')
        uci.chmod(0o755)
        (self.work / 'flock').write_text('#!/bin/sh\nexec /usr/bin/flock "$@"\n')
        (self.work / 'flock').chmod(0o755)
        wifi = self.work / 'wifi'
        wifi.write_text('''#!/bin/sh
case "$1" in
  config)
    n=$(cat "$WIFI_COUNT" 2>/dev/null || echo 0)
    n=$((n + 1))
    echo "$n" > "$WIFI_COUNT"
    if [ "$n" -eq 1 ]; then
      cat > "$UCI_CONFIG_DIR/wireless" <<'EOF'
config wifi-device 'radio0'
 option band '2g'
config wifi-iface 'default_radio0'
 option device 'radio0'
 option mode 'ap'
 option ssid 'OpenWrt'
 option encryption 'none'
EOF
    elif ! grep -q radio1 "$UCI_CONFIG_DIR/wireless"; then
      cat >> "$UCI_CONFIG_DIR/wireless" <<'EOF'
config wifi-device 'radio1'
 option band '5g'
config wifi-iface 'default_radio1'
 option device 'radio1'
 option mode 'ap'
 option ssid 'OpenWrt'
 option encryption 'none'
EOF
    fi
    ;;
  up) exit 0 ;;
esac
''')
        wifi.chmod(0o755)
        (config / '.ax1800-wifi-pending').touch()
        count = self.work / 'wifi-count'
        (self.work / 'sleep').write_text('#!/bin/sh\nexit 0\n')
        (self.work / 'sleep').chmod(0o755)
        (self.work / 'logger').write_text('#!/bin/sh\nexit 0\n')
        (self.work / 'logger').chmod(0o755)
        env = dict(os.environ, PATH=f"{self.work}:{os.environ['PATH']}", UCI_CONFIG_DIR=str(config),
                   AX1800_CONFIG_DIR=str(config), AX1800_LOCK=str(self.work / 'wifi.lock'),
                   WIFI_COUNT=str(count))
        pending = subprocess.run(['sh', WIFI_GUARD], env=env, capture_output=True, text=True)
        self.assertEqual(pending.returncode, 1, pending.stdout + pending.stderr)
        self.assertTrue((config / '.ax1800-wifi-pending').exists())
        retry = subprocess.run(['sh', WIFI_GUARD, 'retry'], env=env, capture_output=True, text=True)
        self.assertEqual(retry.returncode, 0, retry.stdout + retry.stderr)
        result = subprocess.check_output([uci, '-q', 'get', 'wireless.default_radio1.ssid'],
                                         env=env, text=True).strip()
        self.assertEqual(result, 'CLI')
        self.assertFalse((config / '.ax1800-wifi-pending').exists())
