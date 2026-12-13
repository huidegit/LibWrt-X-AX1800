# AX1800 可编译插件清单（LibWrt 25.12-nss 底座）

✓ = 当前固件已内置
✗ = 官方源里**没有**，需额外引入仓库/feed 才能编
⚠️ = 能编，但有已知代价（内存/冲突/定制丢失），装之前先看备注

包名都是 `CONFIG_PACKAGE_<包名>=y`；LuCI 应用的中文界面另配 `luci-i18n-<应用>-zh-cn`。

---

## 1. 代理 / 分流

| 包 | 干什么用的 | 备注 |
|---|---|---|
| `honk` + `luci-app-honk` | Rust 编写的 eBPF 透明代理引擎（内嵌 doona 面板 + Clash API） | ✓ 来自 `daeuniverse/openwrt-packages`（通过 `honk-prebuilt.Makefile` 打包官方静态 musl 二进制）；需 12M 分区 + BTF 内核；与 OpenClash **不要同时启用** |
| `luci-app-openclash` | Clash/Meta 内核代理，订阅管理、规则分流、TUN/TPROXY 接管 | ✓ 依赖重：`dnsmasq-full`、`ruby`+`ruby-yaml`、`kmod-tun`、`kmod-nft-tproxy` |
| `luci-app-homeproxy` | sing-box 内核代理，配置简洁，immortalwrt 主推 | 比 openclash 省内存；与 honk / openclash **不要同时启用** |
| `luci-app-v2raya` | v2rayA 的 Web 前端，管 v2ray/xray 节点 | 与上述代理方案互斥 |
| `luci-app-dae` / `daed` | dae 及其可视化面板（eBPF 透明代理） | 与 `honk` 挂接同一批网卡 hook，**不可同时运行** |
| `luci-app-store` | iStore 第三方应用商店，一键装插件 | ✓ 来自官方 `linkease/istore` 源；依赖 `luci-lib-taskd`、`taskd`、`xz-utils` |
| `luci-app-filebrowser-go` | Go 版网页文件管理器（替代 quickfile） | 轻量，无 rust 依赖 |
| `luci-app-alist` / `openlist` | 网盘聚合挂载成本地目录 | 占内存，1G 机器谨慎 |

## 2. 网络

| 包 | 干什么用的 | 备注 |
|---|---|---|
| `luci-app-ddns` | DDNS 框架，配服务商脚本用 | ✓ 已带 `ddns-scripts-aliyun` / `-cloudflare` / `-dnspod-v3` |
| `luci-app-ddns-go` | jeessy/ddns-go，多服务商 DDNS 守护 | 比 ddns-scripts 省心 |
| `luci-app-upnp` | UPnP / NAT-PMP 自动端口映射（miniupnpd） | ✓ BT/游戏用 |
| `luci-app-sqm` + `sqm-scripts-nss` | 智能队列（cake），治缓冲膨胀、压延迟 | ✓ 走 NSS 硬件加速；开代理时要关 flow offloading |
| `luci-app-usteer` | 802.11k/v 漫游引导，双频合一真正“会挑频段” | ✓ 解决智能插座赖在 2.4G 的问题 |
| `luci-app-mwan3` | 多 WAN 负载均衡与故障切换 | 单线不用 |
| `luci-app-pbr` | 策略路由：按域名/IP 指定出口 | 与代理类冲突要留意 |
| `luci-app-wol` | 网络唤醒（WOL） | ✓ |
| `luci-app-wifihistory` | 无线连接历史与信号记录 | ✓ |
| `luci-app-wifischedule` | 定时开关 WiFi | 省电/夜间关网 |
| `luci-app-adblock-fast` | DNS 层广告过滤（基于 dnsmasq 列表） | 轻量，推荐 |
| `luci-app-adguardhome` | AdGuard Home：独立 DNS 服务器 + 过滤 + 统计 | 占 50–100 MB 内存 |
| `luci-app-smartdns` | DNS 分流/缓存（国内直连、国外走代理） | 按需 |
| `luci-app-https-dns-proxy` | DoH 转发（Cloudflare/Google） | 与 adblock 可叠加 |
| `luci-app-nlbwmon` | 按 IP 统计流量 | 低开销 |
| `luci-app-vnstat2` | 接口流量统计与图表 | 低开销 |
| `luci-app-netdata` | 实时系统监控面板 | 占内存，可临时装 |
| `luci-app-msd_lite` / `luci-app-udpxy` | 组播转 HTTP（IPTV 单播化） | 家里有 IPTV 才要，二选一 |
| `luci-app-banip` / `crowdsec` | 入侵检测与自动封禁 | 规则库占空间 |
| `luci-app-acme` | Let's Encrypt 证书自动续期 | 要开 80/443 或 DNS 验证 |

## 3. 存储 / 文件共享 / 下载

| 包 | 干什么用的 | 备注 |
|---|---|---|
| `luci-app-samba4` | SMB/CIFS 共享（用户态全功能） | ✓ 依赖 samba4 全套，约 20 MB |
| `ksmbd-server` + `luci-app-ksmbd` | 内核态 SMB 服务，更快更省内存 | 只支持 SMB3，老设备兼容性略差 |
| `luci-app-diskman` | 磁盘分区、格式化、挂载管理 | ✓ |
| `luci-app-qbittorrent` / `transmission` / `aria2` | 下载器 | 按内存余量选 |
| `luci-app-rclone` | 云盘同步/挂载 | 配置在命令行 |
| `luci-app-syncthing` | P2P 文件同步 | 占内存 |
| `luci-app-minidlna` | DLNA 媒体服务器 | 需扫描媒体库 |
| `hd-idle` / `luci-app-hd-idle` | 硬盘空闲休眠 | 移动硬盘用户推荐 |
| `smartmontools` | 硬盘 SMART 健康检查 | ✓ |
| `kmod-usb-storage` / `-extras` / `-uas`、`kmod-fs-{vfat,exfat,ntfs3,btrfs}`、`kmod-nls-*` | USB 与文件系统驱动 | ✓ **不选这些插 U 盘毫无反应**，必须带 |

## 4. 远程 / VPN / 组网

| 包 | 干什么用的 | 备注 |
|---|---|---|
| `tailscale` + `ca-bundle` | 官方 Tailscale 零配置组网（公网 IPv6 自动点对点直连，纯 IPv4 自动打洞/DERP 兜底） | ✓ 首启脚本已自动配好 `tailscale0` 接口与防火墙，首次 SSH/ttyd 执行 `tailscale up` 授权，日常在官方后台管理 |
| `luci-proto-wireguard` + `wireguard-tools` + `kmod-wireguard` | WireGuard VPN（内核态） | 已移除，按需可从官方源补装 |
| `luci-app-openvpn` | OpenVPN 客户端/服务端 | 兼容性最好，速度一般 |
| `luci-app-zerotier` | ZeroTier 组网 | 轻量 |
| `luci-app-frpc` / `frps` | 内网穿透（frp） | 公网服务器配合 |
| `luci-app-cloudflared` | Cloudflare Tunnel 穿透 | 需要有域名托管在 CF |
| `luci-app-sshtunnel` | SSH 隧道 | 轻量 |

## 5. 系统 / 运维

| 包 | 干什么用的 | 备注 |
|---|---|---|
| `luci-app-ttyd` | 网页终端 | ✓ |
| `luci-app-commands` | 自定义命令按钮 | ✓ |
| `luci-app-cpufreq` | CPU 调频策略 | ✓ |
| `luci-app-autoreboot` | 定时重启 | ✓ |
| `luci-app-statistics` | collectd 性能图表（CPU/网络/温度） | 需选 `collectd-mod-*`，占空间 |
| `luci-app-watchcat` | 看门狗，断网自动重启网络 | 别与 autoreboot 叠加 |
| `luci-app-package-manager` | 官方“软件包”页 | 用 iStore 时可选保留作后备 |
| `luci-app-dockerman` | Docker 管理 | ⚠️ 1 GiB 运存跑不动，不建议 |
| `luci-app-usb-printer` / `p910nd` | USB 打印机共享 | 按需 |
| `luci-app-nut` | UPS 断电保护 | 按需 |
| **`luci-app-attendedsysupgrade` / `owut`** | 在线升级 | ⚠️ **别装**：ASU 用官方 ImageBuilder 重建，源码级定制全丢，且缺 NSS 内核模块会直接失败 |

## 6. 中文语言包

每个选中的应用配 `luci-i18n-<应用>-zh-cn`；主体界面至少要有：

```
luci-i18n-base-zh-cn      luci-i18n-firewall-zh-cn
luci-i18n-commands-zh-cn
```

注意 `luci-i18n-*` 是 HIDDEN 符号，直接往 `.config` 里写 `=y` 只有在对应 app 已被选中时才会生效。
