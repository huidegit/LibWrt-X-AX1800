"""将内核配置、镜像清单与 APK 源绑定到本轮构建。"""

from pathlib import Path
import re

from release import require

MIN_MODULES = 800
NSS = {'kmod-qca-nss-drv', 'kmod-qca-nss-ecm', 'kmod-ath11k',
       'kmod-qca-nss-drv-bridge-mgr', 'kmod-qca-nss-drv-pppoe', 'kmod-qca-nss-drv-vlan-mgr'}


def check_kernel(abi, ks, build_dir=Path('build_dir')):
    match = re.fullmatch(r'(\d+\.\d+\.\d+)~([0-9a-f]{32})-r\d+', abi)
    require(match, f'无法识别内核 ABI {abi}')
    version, magic = match.groups()
    candidates = []
    for path in build_dir.glob(f'target-*/linux-qualcommax_ipq60xx/linux-{version}'):
        stamp = path / '.vermagic'
        if stamp.is_file() and stamp.read_text().strip() == magic and (path / '.config').is_file():
            candidates.append(path / '.config')
    require(len(candidates) == 1, f'内核 {abi} 匹配 {len(candidates)} 份配置，无法确认本次内核')
    enabled = set(re.findall(r'^CONFIG_(\w+)=y$', candidates[0].read_text(), re.M))
    if ks == '12288':
        honk = {'DEBUG_INFO_BTF', 'BPF_SYSCALL', 'BPF_JIT', 'CGROUP_BPF', 'NET_NS', 'XDP_SOCKETS'}
        require(honk <= enabled, f'12M 内核缺少 honk 所需配置 {sorted(honk - enabled)}')
        for flag in ('NET_CLS_ACT', 'NET_XGRESS', 'FUNCTION_TRACER', 'DYNAMIC_FTRACE'):
            if flag not in enabled:
                print(f'[w] CONFIG_{flag} 未内置，部分 honk 功能可能不可用')
    for flag in ('SKB_RECYCLER', 'SKB_RECYCLER_MULTI_CPU'):
        if flag not in enabled:
            print(f'[w] CONFIG_{flag} 未启用')
    print(f'[+] 已核对内核配置 {candidates[0]}')


def module_report(config, packageinfo, manifest, modules, abi):
    # 去掉同前缀的 Kconfig 子选项，只对比实际有包定义的模块。
    names = set(re.findall(r'^Package: (kmod-\S+)$', packageinfo, re.M))
    selected = {name: mode for name, mode in re.findall(r'^CONFIG_PACKAGE_(kmod-[^=\s]+)=([ym])$', config, re.M)
                if name in names}
    installed = dict(re.findall(r'^(kmod-\S+) - (\S+)$', manifest, re.M))
    require(NSS <= installed.keys(), f'镜像缺少关键模块 {sorted(NSS - installed.keys())}')
    required = {name for name, mode in selected.items() if mode == 'y'} | installed.keys()
    optional = {name for name, mode in selected.items() if mode == 'm'}
    require(len(optional) > MIN_MODULES, f'有效可选模块只有 {len(optional)} 个，请检查 ALL_KMODS 和包定义')
    indexed = {}
    for pkg in modules:
        name = pkg['name']
        require(name.startswith('kmod-') and name not in indexed, f'模块索引存在重复或非模块包 {name}')
        require(f'kernel={abi}' in pkg.get('depends', []), f'{name} 不匹配 {abi}，请清理旧包再构建')
        indexed[name] = pkg['version']
    missing = sorted(required - indexed.keys())
    require(not missing, f'软件源缺少必需模块 {missing}')
    for name, version in installed.items():
        require(indexed[name] == version, f'{name} 的 APK 版本与镜像不符')
    lost = sorted(optional - indexed.keys())
    if lost:
        print(f'[w] 未编出的 {len(lost)} 个可选模块：{" ".join(lost)}')
    require(len(lost) * 20 <= len(optional), '缺少超过 5% 的可选模块，停止打包')
    require(len(selected.keys() & indexed.keys()) >= MIN_MODULES, '本轮实际选中并编出的模块不足 800 个')
    print(f'[+] {len(indexed)} 个模块匹配 {abi}，缺少可选模块 {len(lost)}/{len(optional)}')
    return dict(abi=abi, selected=selected, indexed=indexed, missing_optional=lost)
