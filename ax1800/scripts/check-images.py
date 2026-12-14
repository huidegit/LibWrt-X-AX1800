#!/usr/bin/env python3
"""同时检查两种镜像，确保它们采用同一内核、rootfs、源码与本轮 APK 源。"""

import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile

TARGET = Path('bin/targets/qualcommax/ipq60xx')
REPOS = 'etc/apk/repositories.d/00-ax1800.list'
BOARD = 'jdcloud_re-ss-01'


def require(ok, message):
    if not ok:
        sys.exit(f'[x] {message}')


def image(kind, source, ks):
    paths = list(TARGET.glob(f'*{BOARD}-squashfs-{kind}.bin'))
    require(len(paths) == 1 and paths[0].stat().st_size, f'{kind} 镜像缺失、为空或不唯一')
    path = paths[0]
    # -i 的第一个参数是输出文件，不能传镜像本身。保留 fwtool 的 stderr。
    subprocess.run(['staging_dir/host/bin/fwtool', '-i', '/dev/null', path], check=True)
    check = subprocess.run([sys.executable, Path(__file__).with_name('verify-firmware.py'),
                            '--json', path], stdout=subprocess.PIPE, text=True)
    result = json.loads(check.stdout)
    require(check.returncode == 0 and result['ok'], f"{path}: {result.get('error')}")
    require(result['metadata'].get('ax1800_kernel_kib') == int(ks), f'{path} 布局标记缺失或不匹配')
    revision = result['metadata']['version']['revision'].split('-')[-1]
    require(len(revision) >= 7 and source.startswith(revision), f'{path} 修订号与构建提交不符')
    print(f"[+] {path.name} CRC {result['crc_calc']}，SHA-256 {result['sha256']}")
    return path, result['payload_size']


def check_pair(factory, size, upgrade, limit, root):
    with factory.open('rb') as fw, tarfile.open(upgrade, 'r:') as tar:
        magic, fit = struct.unpack('>II', fw.read(8))
        require(magic == 0xd00dfeed and 0 < fit <= limit, 'FIT 头异常或超出内核分区')
        fw.seek(0)
        prefix = f'sysupgrade-{BOARD}/'
        entries = tar.getmembers()
        require(len(entries) == 4 and tar.getmember(prefix.rstrip('/')).isdir() and
                tar.getmember(prefix + 'CONTROL').isfile(), '升级包目录或 CONTROL 不符合设备端要求')
        kernel = tar.getmember(prefix + 'kernel')
        require(kernel.isfile() and fit <= kernel.size <= limit and
                fw.read(kernel.size) == tar.extractfile(kernel).read(), '两份镜像的内核不一致')
        member = tar.getmember(prefix + 'root')
        require(member.isfile() and member.size >= size - limit > 48, 'sysupgrade 缺少完整 rootfs')
        with tar.extractfile(member) as src, root.open('wb') as dest:
            shutil.copyfileobj(src, dest)
        fw.seek(limit)
        with root.open('rb') as fs:
            require(fs.read(4) == b'hsqs', 'sysupgrade root 不是 SquashFS')
            fs.seek(40)
            used, = struct.unpack('<Q', fs.read(8))
            require(48 < used <= size - limit, 'SquashFS 大小或分区边界异常')
            fs.seek(0)
            while used:
                n = min(used, 1024 * 1024)
                require(fs.read(n) == fw.read(n), '两份镜像的 rootfs 或分区布局不一致')
                used -= n
    print(f'[+] FIT {fit} 字节，rootfs 偏移 {limit}，两份镜像内容一致')


def check_root(root, ks, tag):
    files = set(subprocess.check_output(['unsquashfs', '-l', root], text=True).splitlines())
    required = ['etc/ax1800/defaults.json', 'etc/rc.local', 'etc/hotplug.d/iface/99-ax1800-udpgro',
                'etc/uci-defaults/99-ax1800-wifi', 'etc/apk/repositories.d/00-ax1800.list',
                'lib/upgrade/zz-ax1800.sh', 'lib/upgrade/keep.d/ax1800',
                'lib/wifi/mac80211.uc',
                'usr/sbin/ax1800-status', 'usr/libexec/ax1800-wifi',
                'etc/hotplug.d/ieee80211/99-ax1800-wifi',
                'etc/init.d/tailscale', 'usr/sbin/tailscaled', 'etc/init.d/openclash',
                'www/luci-static/argon']
    required.extend(str(p.relative_to('ax1800/files')) for p in Path('ax1800/files/etc/uci-defaults').iterdir())
    if ks == '12288':
        required.extend(['etc/init.d/honk', 'usr/bin/honk-core'])
    for name in required:
        require(f'squashfs-root/{name}' in files, f'rootfs 缺少 /{name}')
    urls = subprocess.check_output(['unsquashfs', '-cat', root, REPOS])
    require(urls == (Path('files') / REPOS).read_bytes() and f'/builds/{tag}/'.encode() in urls,
            '镜像内置 APK 源与本次构建不符')


if __name__ == '__main__':
    source, _, ks, tag = Path('bin/ax1800-build').read_text().splitlines()
    factory, size = image('factory', source, ks)
    upgrade, _ = image('sysupgrade', source, ks)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / 'root.sqfs'
        check_pair(factory, size, upgrade, int(ks) * 1024, root)
        check_root(root, ks, tag)
