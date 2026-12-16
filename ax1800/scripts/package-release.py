#!/usr/bin/env python3
"""根据实际包清单与已签名的 APK 索引生成说明、资产和完整性清单。"""

import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys

from release import BUNDLE, LAYOUTS, inventory, require, sha, validate
from kernel_checks import check_kernel, module_report


def git(*args):
    return subprocess.check_output(['git', *args], encoding='utf-8').strip()


def check_abi(work, abi, manifest):
    def packages(name):
        return json.loads((work / f'{name}.json').read_text(encoding='utf-8'))['packages']

    kernels = [pkg['version'] for pkg in packages('target') if pkg['name'] == 'kernel']
    require(kernels == [abi], 'APK 索引的 kernel 与镜像 manifest 不符')
    return module_report(Path('.config').read_text(), Path('tmp/.packageinfo').read_text(errors='replace'),
                         manifest, packages('kmods'), abi)


def package(work, manifest):
    commit, upstream, ks, tag = Path('bin/ax1800-build').read_text().splitlines()
    require(git('rev-parse', 'HEAD') == commit, '构建期间源码提交已变更')
    layout = LAYOUTS[ks]
    text = manifest.read_text(encoding='utf-8')
    packages = text.splitlines()
    abi, = [line.split()[-1] for line in packages if line.startswith('kernel ')]
    check_kernel(abi, ks)
    report = check_abi(work, abi, text)
    assets = BUNDLE / 'assets'
    assets.mkdir()
    (assets / 'kmods.json').write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    prefix = manifest.stem
    for kind in ('factory', 'sysupgrade'):
        image = manifest.with_name(f'{prefix}-squashfs-{kind}.bin')
        shutil.copyfile(image, assets / f'{prefix}-{layout}-squashfs-{kind}.bin')
    shutil.copyfile(manifest, assets / f'{prefix}-{layout}.manifest')
    shutil.copyfile(Path(__file__).with_name('verify-firmware.py'), assets / 'verify-firmware.py')
    checksums = ''.join(f'{sha(p)}  {p.name}\n' for p in sorted(assets.iterdir()))
    (assets / 'sha256sums').write_text(checksums, encoding='utf-8')

    with (manifest.parent / f'{prefix}-squashfs-factory.bin').open('rb') as f:
        _, fit = struct.unpack('>II', f.read(8))
    prev = git('show', f'{commit}:.upstream-state')
    git('merge-base', '--is-ancestor', prev, upstream)
    changes = git('log', '-40', '--format=- %h %s', f'{prev}..{upstream}', '--',
                  'target', 'package', 'include', 'config', 'toolchain', 'scripts')
    urls = Path('files/etc/apk/repositories.d/00-ax1800.list').read_text().splitlines()
    lan_ip = json.loads(Path('files/etc/ax1800/defaults.json').read_text(encoding='utf-8'))['lan_ip']
    honk = '内置 honk（BTF）' if ks == '12288' else '不含 honk（6M 分区）'
    notes = f'''## AX1800 Pro · {layout} 布局（{ks}k）
- 仅适用 {layout} 分区表。不同布局不能互刷。
- 源码 `{commit}`，已合入上游 `{upstream}`
- 内核 ABI `{abi}`，FIT {fit} 字节，{len(packages)} 个软件包
- 模块源含 {len(report['indexed'])} 个模块，缺少 {len(report['missing_optional'])} 个可选模块，详见 `kmods.json`
- {honk}，内置 OpenClash 和 WireGuard

## 刷前校验
- 先运行 `sha256sum -c sha256sums --ignore-missing`，确认要刷写的文件显示 OK。
- 再运行 `python3 verify-firmware.py <镜像.bin>`，应显示 CRC 匹配。失败请重新下载，禁止 `sysupgrade -F`。
- U-Boot `/firmware.html` 使用 `*factory.bin`，同布局 LuCI 升级使用 `*sysupgrade.bin`。

## 固件内置 APK 源
- {urls[0]}
- {urls[1]}

## 首次登录
- LuCI 默认地址为 `https://{lan_ip}`。同一镜像的设备共用初始 root 密码，首次登录后请修改。
- 首次启动后通过有线 SSH 登录，运行 `cat /root/ax1800-wifi.txt` 查看该设备随机生成的 Wi-Fi 凭据。

## 上游更新（自上次发布，最多 40 条）
{changes or '- 上游目标目录没有新提交'}
'''
    (BUNDLE / 'notes.md').write_text(notes, encoding='utf-8')
    info = dict(commit=commit, upstream=upstream, previous=prev, kernel_size=ks, tag=tag,
                abi=abi, files=inventory(BUNDLE))
    validate(info)
    index = BUNDLE / 'build.json'
    index.write_text(json.dumps(info, indent=2) + '\n', encoding='utf-8')
    Path('.build-ready').write_text(sha(index) + '\n')
    print(notes)


if __name__ == '__main__':
    package(Path(sys.argv[1]), Path(sys.argv[2]))
