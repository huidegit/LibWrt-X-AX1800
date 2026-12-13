"""AX1800 本地与 CI 共用的发布快照格式。"""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

REPO = 'huidegit/LibWrt-X-AX1800'
BUNDLE = Path('bin/ax1800-release')
LAYOUTS = {'6144': '6M', '12288': '12M'}


def require(ok, message):
    if not ok:
        raise SystemExit(f'[x] {message}')


def sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def inventory(directory):
    files = {}
    for item in sorted(directory.rglob('*')):
        require(not item.is_symlink(), f'发布文件不能是符号链接：{item}')
        if item.is_file() and item != directory / 'build.json':
            require(item.stat().st_size, f'文件为空：{item}')
            files[item.relative_to(directory).as_posix()] = sha(item)
    return files


def validate(info):
    layout = LAYOUTS[info['kernel_size']]
    tag = info['tag']
    require(re.fullmatch(rf'ax1800-{layout}-[0-9]{{8}}-(ci|local)-[0-9]+-[0-9a-f]+', tag), '标签与布局不符')
    for key in ('commit', 'upstream', 'previous'):
        require(re.fullmatch('[a-f0-9]{40}', info[key]), f'{key} 不是完整提交号')
    files = set(info['files'])
    required = {'notes.md', 'assets/verify-firmware.py', 'assets/sha256sums', 'assets/kmods.json', 'apk/public-key.pem',
                'apk/target/packages.adb', 'apk/kmods/packages.adb', f"apk/target/kernel-{info['abi']}.apk"}
    require(required <= files, '发布清单缺少说明、校验工具、索引或内核包')
    for suffix in ('-factory.bin', '-sysupgrade.bin', '.manifest'):
        matches = [p for p in files if p.startswith('assets/') and p.endswith(suffix)]
        require(len(matches) == 1 and f'-{layout}' in matches[0], f'{suffix} 缺失、不唯一或布局不符')
    require(sum(p.startswith('apk/kmods/kmod-') for p in files) >= 800, '软件源模块不足 800 个')


def stage(root, dest):
    # Windows 上先从 WSL UNC 路径复制到本地，之后只使用复核过的快照。
    # UNC 使用发行版的默认用户；它可能无法遍历 /root 下的构建目录。
    wsl_root = (os.name == 'nt' and root.drive.lower().startswith(('\\\\wsl.localhost\\', '\\\\wsl$\\'))
                and root.parts[1:2] == ('root',))

    def wsl(*args):
        distro = root.drive.split('\\')[-1]
        return subprocess.check_output(['wsl.exe', '-d', distro, '-u', 'root', '--exec', *args],
                                       encoding='utf-8').strip()

    def read(name):
        if wsl_root:
            return wsl('cat', f'{linux_root}/{name}')
        return (root / name).read_text(encoding='utf-8').strip()

    def ready():
        require(read('.build-exit') == '0', '构建未成功')
        return read('.build-ready')

    linux_root = '/' + '/'.join(root.parts[1:])
    stamp = ready()
    if wsl_root:
        wsl('cp', '-R', '--', f'{linux_root}/{BUNDLE.as_posix()}', wsl('wslpath', '-u', dest.as_posix()))
    else:
        shutil.copytree(root / BUNDLE, dest, symlinks=True)
    require(sha(dest / 'build.json') == stamp == ready(), '构建已变更，请等待本轮完成')
    info = json.loads((dest / 'build.json').read_text(encoding='utf-8'))
    validate(info)
    context = read('bin/ax1800-build').splitlines()
    require(context == [info[k] for k in ('commit', 'upstream', 'kernel_size', 'tag')], '构建上下文与发布清单不符')
    require(info['files'] == inventory(dest), '发布文件缺失、多余或哈希不匹配')
    return info
