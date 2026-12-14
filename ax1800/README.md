# AX1800 构建、刷写与运维手册

本手册对应仓库分支 `25.12-nss` 和京东云亚瑟 AX1800 Pro（`jdcloud,re-ss-01`）。它说明如何构建、校验和维护固件；硬件分区的现场记录单独放在[设备档案](device-partitions.md)。

## 1. 文件导航

| 路径 | 用途 |
|---|---|
| `config/device.config` | 目标设备、默认主题和设备级配置 |
| `config/packages.config`、`config/packages-store.config` | 主软件包与 iStore 配置 |
| `config/defaults.json` | 首启网络、无线、服务和资源默认项 |
| `config/kernel-nss.config`、`config/kernel-dae.config`、`config/no-honk-6144.config` | NSS、12M honk 能力及 6M 覆盖配置 |
| `config/feeds.lock.json` | 构建所用 feed 的完整提交号 |
| `config/repos.config`、`config/apk-repo.config` | APK 运行时源和签名配置 |
| `files/etc/uci-defaults/` | 首启网络、密码、Tailscale、无线等配置 |
| `files/lib/upgrade/zz-ax1800.sh` | sysupgrade 前固件布局与文件边界检查 |
| `files/usr/libexec/ax1800-wifi` | 幂等无线配置及缺失 radio 重试 |
| `files/usr/sbin/ax1800-status` | 只读状态诊断命令 |
| `scripts/local-build.sh` | WSL 本地完整构建 |
| `scripts/quick-check.sh` | PR 与本地快速检查入口 |
| `scripts/check-images.py`、`scripts/verify-firmware.py` | 构建后镜像核对及刷前校验 |
| `scripts/kernel_checks.py` | 核对内核配置、manifest 与 kmod 索引 |
| `scripts/finish-build.sh`、`scripts/package-release.py` | 生成并检查本轮固件和发布快照 |
| `scripts/publish.sh`、`scripts/publish.py` | 校验发布快照并发布 Release 与 APK 源 |

## 2. 构建

### 2.1 环境与命令

本地流程针对 WSL2 Ubuntu 22.04，须在仓库根目录执行。首次构建需要下载上游源码、feeds 和编译依赖；建议使用 Linux 文件系统而不是 `/mnt/c`，并给构建环境预留约 60 GiB 磁盘。完整的 CI 依赖安装命令以 `.github/workflows/build.yml` 为准。

```sh
# 在源码树根目录
sh ax1800/scripts/local-build.sh 12288  # 12M；包含 honk
sh ax1800/scripts/local-build.sh 6144   # 6M；不包含 honk
```

脚本会获取完整 Git 历史以计算上游 merge-base，按 `feeds.lock.json` 固定 feeds，应用布局与默认设置，编译并检查 factory/sysupgrade 镜像。编辑 `config/defaults.json` 可调整本地默认值。环境变量 `AX1800_HOSTNAME`、`AX1800_LAN_IP` 和 `AX1800_WIFI_SSID_PREFIX` 可以覆盖主机名、LAN 地址和 SSID 前缀。不要在另一个工作树的构建目录里混用产物。

### 2.2 密码与 APK 签名密钥

构建必须设置非空、单行的 `ROOT_PASSWORD`，否则本地和 CI 构建都会失败，不再生成共用默认密码。脚本只把 SHA-512 crypt 哈希写入 rootfs，不将明文写入镜像或日志。同一镜像的设备共用初始 root 密码；请为发布设置专用密码，并在首次登录后修改。GitHub Actions 需配置 `ROOT_PASSWORD` Secret。

本地构建前可在 Bash 中交互读取密码，避免把明文写入命令历史。

```bash
IFS= read -rsp '请输入固件初始 root 密码 ' ROOT_PASSWORD
printf '\n'
export ROOT_PASSWORD
sh ax1800/scripts/local-build.sh 12288
unset ROOT_PASSWORD
```

APK 仓库使用 ECDSA 签名。设置 `APK_SIGNING_KEY_FILE` 指向长期保存的私钥，或将 `private-key.pem` 放在仓库根目录。缺少本地密钥时，构建脚本会创建新密钥；此类镜像不能访问由其他私钥签名的仓库。正式发布时要持续复用同一把密钥，并在 GitHub Secrets 中配置 `APK_SIGNING_KEY`。私钥不能提交到 Git。

### 2.3 GitHub Actions

- Pull request 运行脚本、镜像校验器和升级边界的快速检查；不执行固件交叉编译。
- `25.12-nss` 上适配代码变更默认执行 12M 构建，并在校验通过后自动发布 Release 和 APK 源。
- 手动运行 **Build AX1800** 时可选 `6144`、`12288` 或 `both`，也可覆盖主机名、LAN 地址和 SSID 前缀。`both` 用于并行验证，不能同时用于正式发布。
- 单一布局可勾选 `publish` 发布。发布前必须配置稳定的 `APK_SIGNING_KEY`。
- 纯 Markdown 修改不触发该固件工作流。上游同步目前只能手动运行；同步变更进入默认分支后，匹配触发路径的提交会自动构建和发布。

## 3. 构建产物和刷前校验

本地发布快照位于 `bin/ax1800-release/`：`assets/` 包含 factory/sysupgrade 镜像、manifest、SHA-256 清单、固件校验脚本和 `kmods.json`；`apk/` 包含本轮目标包与内核模块索引。Actions 会将本轮快照作为 artifact 保存。

将同一版本的 `assets` 文件放在一起，在该目录运行：

```sh
sha256sum -c sha256sums --ignore-missing
python3 verify-firmware.py <固件镜像.bin>
```

第一条命令检查发布清单中对应的 SHA-256。第二条命令检查固件支持的机型、平台、布局标记、fwtool CRC 和文件摘要。校验器只检查末尾签名块的结构与 CRC，不会完成公钥验签；因此它不替代 SHA-256 清单、来源确认或可信发布渠道。任一检查失败都应重新下载并调查，禁止用 `sysupgrade -F` 绕过。

- 首次安装或救援刷机：使用与目标 GPT/U-Boot 配套的 `*-squashfs-factory.bin`，按[设备档案](device-partitions.md)中的 U-Boot 流程操作。
- 已运行相同布局的固件：使用 `*-squashfs-sysupgrade.bin`。
- 布局切换：不是普通 sysupgrade。先备份设备数据和不可再生分区，确认 U-Boot/GPT 的切换方案，再通过 U-Boot 刷入匹配的 factory 镜像。

新固件的升级 hook 会拒绝缺少有效布局标记的旧镜像，并检查 `0:HLOS`、`rootfs` 分区容量及 sysupgrade 包中的 kernel/root 大小。升级保护不能检测所有硬件版差异，也不能保证失败刷写后一定可恢复。

## 4. 首次启动与日常管理

### 4.1 基础网络与密码

- 默认主机名为 `AX1800-Pro`，LAN 管理地址为 `192.168.1.1`，WAN 默认 DHCP。可以在构建表单或 `config/defaults.json` 修改主机名和 LAN 地址。光猫桥接时可在 LuCI 将 WAN 协议改为 PPPoE 并填写宽带凭据。
- 构建时必须提供非空的 `ROOT_PASSWORD`。同一镜像的设备共用该初始 root 密码，首次登录后建议修改。LuCI 默认地址为 `https://192.168.1.1`，如果构建时自定义了 LAN 地址，请使用发布说明中的地址。证书为自签时浏览器会提示信任确认。
- 首次刷入后先用网线 SSH 登录路由器，运行 `cat /root/ax1800-wifi.txt` 查看本机随机生成的无线名称和密码，再连接 Wi-Fi。这个文件和凭据会在保留配置升级时保存。
- IPv6 使用 WAN DHCPv6/前缀委派和 LAN `/60`，RA 只有在上游提供可用公网前缀时才通告默认路由。首启也设置 24 小时 DHCP 租期、8000 项 DNS 缓存、256 MiB LZO ZRAM 和 256 KiB 系统日志。
- 全锥 IPv4 NAT、Argon 主题和时区由首启配置设置。uSteer 自启动；Tailscale、OpenClash、honk、Samba、UPnP 和 SQM 默认不自启动。已有安装升级时保留 Tailscale 原有启用状态。

### 4.2 无线配置

首次安装会生成带随机后缀的双频 AP 名称（默认为 `AX1800-XXXXXX`）和本机随机密码。ath11k 的两个频段可能分时注册，因此热插拔脚本会尝试补齐缺失频段。初始化只接管系统默认的开放配置。已自定义的 SSID、加密与已完成的 radio 不会被重写。2.4G 使用 HE20 和 1/6/11 候选信道，5G 使用 HE80 和 36/40/44/48/149/153/157/161 候选信道。实际可用信道仍受地区法规和设备校准限制。

若某个频段尚未就绪，检查 `iw dev`、`logread` 和 `/etc/config/.ax1800-wifi-pending`。不要删除无线配置或重置设备来处理暂时的 radio 延迟。

### 4.3 Tailscale 与代理

首启脚本会为 `tailscale0` 补齐网络接口，同时保留已有自定义项。Tailscale 默认关闭，也不预建 LAN/WAN 转发；准备启用子网路由时，在防火墙中按需配置转发，再于 SSH 中授权：

```sh
/etc/init.d/tailscale enable
/etc/init.d/tailscale start
tailscale up --advertise-routes=192.168.1.0/24 --accept-routes --accept-dns=false
```

子网路由是否生效还需在 Tailscale 管理界面审批。不要在没有明确需求时同时启用多个透明代理。12M 固件中的 honk 默认不自动启动；先写好配置再启用服务。honk、OpenClash 和 dae 等会竞争流量接管点，不能默认并行工作。

### 4.4 设备诊断

```sh
ax1800-status
```

该命令只读显示系统、分区、内存、温度、NSS/ECM、UDP GRO 和 Wi-Fi 状态。ECM 调试计数需要 debugfs 已挂载；缺少驱动、工具或无线设备时，相关字段可能显示不可用。

## 5. APK 软件源与包管理

每个正式版本的固件只引用自己的 `apk-repo/builds/<tag>/` 索引。发布脚本检查签名、内核 ABI、镜像 manifest、模块数量及整套资产摘要，并只在资产校验完成后发布对应源码的 Release。旧版本 APK 路径需保留，不能覆盖仍有设备使用的源。

不要对整机运行 `apk upgrade`、`apk upgrade --available` 或 `--prune`。内核与 NSS 模块绑定特定 ABI，通用 ImageBuilder/在线升级器也不会重建本项目的内核和 rootfs 定制。安装单个额外软件前，确认来源、架构和版本；不要从通用 OpenWrt feed 安装不匹配的 `kmod-*`。

## 6. 常见问题

| 现象 | 处理方向 |
|---|---|
| 升级时提示布局标记缺失 | 旧镜像不含布局元数据。先核对 GPT 与 U-Boot，再使用匹配布局的新版 factory 镜像完成过渡。 |
| 升级时提示 HLOS/rootfs 容量不足 | 设备分区表与固件布局不匹配，停止升级；不要强制刷写。 |
| Wi-Fi 只看到一个频段 | ath11k 可能尚未注册另一 radio；检查日志、`iw dev` 和待处理标记，待热插拔重试。 |
| `apk` 报 kernel ABI 冲突 | 软件源与当前镜像不匹配。不要强行安装 kmod；恢复到对应版本的软件源或刷入匹配固件。 |
| honk 无法启动 | 确认使用 12M 镜像、BTF/BPF 支持存在、配置已完成，并检查是否有其他代理争用流量接管。 |
| SQM 不走 NSS 快速路径 | 检查 manifest 是否包含 `sqm-scripts-nss` 和所需 qdisc 模块；不要直接启用通用软件 SQM。 |

## 7. 文档与变更

- [同型号配置对比与默认值建议](config-comparison.md)
- [设备硬件和分区记录](device-partitions.md)
- [插件清单](plugin-catalog.md)
- 根目录 [README](../README.md) 与 [English overview](../README-en.md)

修改设备脚本、布局、包清单或工作流时同步更新对应文档。文档提交不运行固件构建；按仓库规则，具体 CI 检查以 GitHub Actions 实际结果为准。
