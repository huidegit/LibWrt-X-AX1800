#!/usr/bin/env python3
"""在本机复核整套文件，草稿资源和 APK 源齐全后才公开 Release。"""

import base64
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from release import REPO, require, stage

REMOTE = f'https://github.com/{REPO}.git'
API = f'repos/{REPO}'
BRANCH = '25.12-nss'


def gh(*args):
    return subprocess.check_output(['gh', *args], encoding='utf-8').strip()


def append_repo(apk, tag, repo):
    # 只取最新的目录树和本次文件，避免为每次发布检出历代固件的全部 APK。
    def git(*args):
        return subprocess.check_output([
            'git', '-c', 'credential.helper=', '-c', 'credential.helper=!gh auth git-credential',
            '-c', 'core.autocrlf=false', '-c', 'user.name=ax1800-build',
            '-c', 'user.email=ax1800-build@users.noreply.github.com', *args,
        ], cwd=repo, encoding='utf-8').strip()

    repo.mkdir()
    git('init', '-q')
    git('remote', 'add', 'origin', REMOTE)
    path = f'builds/{tag}'
    (repo / 'builds').mkdir()
    apk.rename(repo / path)
    git('add', '-f', '--', path)
    snapshot = git('write-tree', f'--prefix={path}/')
    for attempt in range(3):
        git('fetch', '-q', '--depth=1', '--filter=blob:none', '--no-tags', 'origin', 'refs/heads/apk-repo')
        base = git('rev-parse', 'FETCH_HEAD')
        if git('ls-tree', base, '--', path):
            require(git('rev-parse', f'{base}:{path}') == snapshot, '同名 APK 源已存在且内容不同')
            return
        git('read-tree', base)
        git('read-tree', f'--prefix={path}/', snapshot)
        commit = git('commit-tree', git('write-tree'), '-p', base, '-m', f'apk-repo: {tag}')
        try:
            git('push', 'origin', f'{commit}:refs/heads/apk-repo')
            return
        except subprocess.CalledProcessError:
            if attempt == 2:
                raise
            print('重新获取 apk-repo，在最新提交上追加本轮软件源')


def draft(bundle, info):
    tag, commit = info['tag'], info['commit']
    expected = {p.split('/')[1]: 'sha256:' + digest for p, digest in info['files'].items()
                if p.startswith('assets/')}

    def assets():
        view = json.loads(gh('release', 'view', tag, '-R', REPO, '--json', 'isDraft,targetCommitish,assets'))
        require(view['isDraft'] and view['targetCommitish'] == commit, '拒绝修改已发布或其他提交的版本')
        remote = {a['name']: a.get('digest') for a in view['assets'] if a['state'] == 'uploaded'}
        require(len(remote) == len(view['assets']) and remote.items() <= expected.items(),
                '草稿资产不完整或与本轮哈希不符，请检查该草稿')
        return remote

    view = subprocess.run(['gh', 'release', 'view', tag, '-R', REPO, '--json', 'isDraft'],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if view.returncode:
        gh('release', 'create', tag, '-R', REPO, '--draft', '--target', commit,
           '--title', tag, '--notes-file', bundle / 'notes.md')
    # 断线恢复时只上传缺少的文件；公开版本永远不做逐个替换。
    for attempt in range(3):
        missing = expected.keys() - assets().keys()
        if not missing:
            return
        try:
            gh('release', 'upload', tag, '-R', REPO, *(bundle / 'assets' / n for n in sorted(missing)))
        except subprocess.CalledProcessError:
            print(f'第 {attempt + 1} 次上传中断，重新核对草稿')
    require(assets() == expected, '草稿未上传完整，保留草稿以便重试')


def record_upstream(info):
    upstream = info['upstream']
    if upstream == info['previous']:
        return
    # 仅给已进入默认分支的构建推进基线；比较旧值和 blob SHA，避免回退或覆盖并发更新。
    comparison = gh('api', f"{API}/compare/{info['commit']}...{BRANCH}", '--jq', '.status')
    if comparison not in ('identical', 'ahead'):
        print('[i] 源码不在默认分支，已在 Release 记录上游，不更改默认分支基线')
        return
    path = f'{API}/contents/.upstream-state'
    current = json.loads(gh('api', f'{path}?ref={BRANCH}'))
    if base64.b64decode(current['content']).decode().strip() != info['previous']:
        print('[i] 另一轮发布已更新基线，跳过回写')
        return
    data = base64.b64encode((upstream + '\n').encode()).decode()
    gh('api', '--method', 'PUT', path, '-f', f'branch={BRANCH}', '-f', f"sha={current['sha']}",
       '-f', f'content={data}', '-f', f"message=chore: 记录 {info['tag']} 已发布的上游 {upstream[:12]}")


def publish(root):
    with tempfile.TemporaryDirectory(prefix='ax1800-') as tmp:
        bundle = Path(tmp) / 'snapshot'
        info = stage(root, bundle)
        tag = info['tag']
        require(gh('api', f"{API}/commits/{info['commit']}", '--jq', '.sha') == info['commit'],
                '请先推送构建所用的源码提交')
        draft(bundle, info)
        append_repo(bundle / 'apk', tag, Path(tmp) / 'repo')
        gh('release', 'edit', tag, '-R', REPO, '--target', info['commit'], '--draft=false',
           '--title', tag, '--notes-file', bundle / 'notes.md')
        print(f'[+] 发布成功：https://github.com/{REPO}/releases/tag/{tag}')
        record_upstream(info)


if __name__ == '__main__':
    try:
        publish(Path(sys.argv[1]))
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        sys.exit(f'[x] 发布流程中止：{exc}')
