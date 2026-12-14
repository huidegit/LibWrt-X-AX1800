# AX1800 插件清单

本文按仓库配置区分“固件内置”和“可选安装”。它不是线上软件仓库的实时目录：安装前仍须确认包在目标 feed 中存在、架构匹配，并与当前固件版本及内核 ABI 兼容。

状态标记：

- **✓ 6M/12M**：仓库默认选入两种布局。
- **◆ 12M**：仅 12M 布局选入；6M 覆盖配置会剔除该组件。
- **○ 可选**：没有在本仓库默认配置中锁定，须按需确认 feed 与依赖。
- **⚠ 注意**：存在资源、兼容或互斥要求。

## 1. 代理与分流

| 状态 | 软件包 | 说明 |
|---|---|---|
| ✓ 6M/12M | `luci-app-openclash` | 默认镜像内置。支持规则代理及 TUN/TPROXY 接管，使用前阅读其资源与流量路径要求。 |
| ◆ 12M | `honk`、`luci-app-honk`、`vmlinux-btf-builtin` | 12M 镜像内置；依赖 BTF/BPF 内核能力。honk 默认不自动启动。 |
| ○ | `luci-app-homeproxy`、`luci-app-v2raya` | 可作为替代代理方案；先确认当前 feeds/固件版本提供相应包。 |
| ⚠ | `luci-app-dae`、`daed` 及其他透明代理 | 多个代理可能竞争路由、策略规则和 eBPF hook；一次只运行一个主要流量接管方案。 |

不要同时运行 honk 与 OpenClash，也不要把不同代理的示例规则直接叠加。启用代理后要验证 DNS、IPv4/IPv6、局域网访问及硬件转发路径。

## 2. 无线与网络

| 状态 | 软件包 | 用途与提示 |
|---|---|---|
| ✓ 6M/12M | `luci-app-usteer` | 802.11k/v 漫游和频段引导；效果取决于客户端支持与现场配置。 |
| ✓ 6M/12M | `iw-full` | 无线接口和客户端状态诊断。 |
| ✓ 6M/12M | `luci-app-ddns` 及 Aliyun、Cloudflare、DNSPod 脚本 | 动态域名配置；发布商凭据应限制权限并妥善保管。 |
| ✓ 6M/12M | `luci-app-sqm`、`sqm-scripts-nss` | NSS 相关队列管理配置。缺少 NSS qdisc 模块或脚本时不要改用通用软件 SQM，避免流量离开 NSS 快速路径。 |
| ✓ 6M/12M | `luci-app-upnp`、`luci-app-wol`、`luci-app-wifihistory` | 端口映射、网络唤醒和无线连接历史。仅在需要时开启端口映射服务。 |
| ✓ 6M/12M | `kmod-nft-fullcone`、`nftables` | 防火墙及全锥 NAT 相关组件。 |
| ○ | `luci-app-adblock-fast`、`luci-app-adguardhome`、`luci-app-smartdns`、`https-dns-proxy` | DNS 过滤或转发；检查与代理的 DNS 接管是否冲突，并观察内存占用。 |
| ○ | `luci-app-mwan3`、`luci-app-pbr`、`luci-app-acme` | 多 WAN、策略路由或证书管理；按需添加并检查相应路由/防火墙规则。 |

## 3. 存储与文件共享

| 状态 | 软件包 | 用途与提示 |
|---|---|---|
| ✓ 6M/12M | `luci-app-samba4` | 用户态 SMB 文件共享。 |
| ✓ 6M/12M | `luci-app-diskman`、`smartmontools` | 外接存储管理与 SMART 信息。 |
| ✓ 6M/12M | `automount`、`block-mount` | 自动挂载及文件系统挂载支持。 |
| ✓ 6M/12M | `kmod-usb-storage*`、`kmod-fs-*`、`kmod-nls-*` | USB 存储与所选文件系统的内核支持；可用文件系统以当前构建配置和 manifest 为准。 |
| ○ | `ksmbd-server`、`luci-app-ksmbd` | 内核态 SMB 方案；安装前确认与 Samba 配置不会重复提供同一服务。 |
| ○ | `transmission`、`aria2`、`qbittorrent`、`rclone`、`minidlna`、`nfs` | 下载、同步和媒体服务；1 GiB 设备应按负载与内存余量选择。 |

## 4. 远程接入与组网

| 状态 | 软件包 | 用途与提示 |
|---|---|---|
| ✓ 6M/12M | `tailscale`、`ca-bundle` | 内置 Tailscale 客户端；首启配置准备 `tailscale0` 网络接口。服务默认关闭，也不会默认添加 LAN/WAN 转发规则；登录授权、子网路由和防火墙转发按需配置。 |
| ○ | `luci-proto-wireguard`、`wireguard-tools`、`kmod-wireguard` | 需要独立 WireGuard 配置时，先确认模块 ABI 与固件匹配。 |
| ○ | `luci-app-zerotier`、`luci-app-openvpn`、`frpc`、`cloudflared` | 其他 VPN 或内网接入方式；只开放必要的管理入口。 |

## 5. 系统与维护

| 状态 | 软件包 | 用途与提示 |
|---|---|---|
| ✓ 6M/12M | `luci-app-store`、`luci-lib-taskd`、`taskd`、`luci-lib-xterm` | iStore 界面及任务组件，由单独锁定的官方 iStore feed 构建。 |
| ✓ 6M/12M | `luci-ssl`、`luci-theme-argon`、中文 LuCI 语言包 | HTTPS 管理、主题与语言界面。证书警告需按实际证书配置处理。 |
| ✓ 6M/12M | `luci-app-ttyd`、`luci-app-commands` | 网页终端和自定义命令。不要暴露到不可信 WAN。 |
| ✓ 6M/12M | `luci-app-autoreboot`、`zram-swap`、`htop`、`nano` | 维护、压缩交换和常用命令行工具。 |
| ○ | `luci-app-statistics`、`luci-app-watchcat`、`luci-app-package-manager` | 监控、链路恢复及图形化包管理；避免与现有自动重启策略冲突。 |
| ⚠ | `luci-app-dockerman` | 1 GiB 内存设备运行容器时资源可能紧张；须预留足够内存和持久存储。 |
| ⚠ | `owut`、`luci-app-attendedsysupgrade` | 这类在线重构工具不会自动复刻本仓库的设备补丁、NSS 内核和 APK 源配置；不要用它生成的通用镜像替换本项目固件。 |

## 6. 安装前检查

1. 先确认运行固件的布局和完整版本标签。
2. 对 `kmod-*` 核对软件源的 `kernel` 依赖与当前内核 ABI；不要混装其他构建的模块。
3. 避免整机执行 `apk upgrade` 或 `apk upgrade --prune`。使用本项目为设备准备的源，并单独管理变更。
4. 透明代理、SQM、UPnP 等网络功能启用后，检查实际防火墙、DNS、NSS 快速路径及外网暴露面。
5. 安装失败或 ABI 不匹配时停止操作，不要尝试强制覆盖内核模块。
