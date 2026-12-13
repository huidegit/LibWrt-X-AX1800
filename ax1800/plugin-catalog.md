# AX1800 可编译插件清单（LibWrt 25.12-nss）

> **图例**：`✓` 当前固件已内置 · `○` 官方源可直接选装 · `✗` 需额外引入仓库/feed · `⚠️` 存在互斥、内存或定制丢失风险
>
> 配置写法统一为 `CONFIG_PACKAGE_<包名>=y`；对应中文包为 `luci-i18n-<应用>-zh-cn`（仅在主包选中时生效）。

---

## 1. 代理与分流

| 状态 | 包名 | 用途 | 备注 |
|:-:|---|---|---|
| ✓ | `honk` + `luci-app-honk` | Rust 编写的 eBPF 透明代理引擎（内嵌 doona 面板 + Clash API） | 来自 `daeuniverse/openwrt-packages`（通过 `honk-prebuilt.Makefile` 打包官方静态 musl 版）；需 12M 分区 + BTF 内核；**与 OpenClash / dae 互斥** |
| ✓ | `luci-app-openclash` | Clash/Meta 内核代理、规则分流、TUN/TPROXY 接管 | 依赖较重（`dnsmasq-full`、`ruby`、`kmod-tun`、`kmod-nft-tproxy`）；**勿与 honk 同时启用** |
| ✓ | `luci-app-store` | iStore 应用商店，可视化安装插件 | 来自官方 `linkease/istore`；依赖 `luci-lib-taskd`、`taskd`、`xz-utils` |
| ○ | `luci-app-homeproxy` | sing-box 内核代理，ImmortalWrt 主推 | 比 OpenClash 省内存；与其他透明代理互斥 |
| ○ | `luci-app-v2raya` | v2rayA Web 前端 | 与上述透明代理互斥 |
| ⚠️ | `luci-app-dae` / `daed` | dae 及其可视化面板 | 与 `honk` 挂接同一批 eBPF hook，**不可同时运行** |
| ○ | `luci-app-filebrowser-go` | Go 版网页文件管理器 | 轻量，无 Rust 依赖 |
| ⚠️ | `luci-app-alist` / `openlist` | 网盘聚合挂载 | 占内存，1 GiB 机型按需慎用 |

---

## 2. 网络与加速

| 状态 | 包名 | 用途 | 备注 |
|:-:|---|---|---|
| ✓ | `luci-app-usteer` | 802.11k/v 双频漫游与频段引导 | 改善终端粘滞 2.4G 问题 |
| ✓ | `luci-app-ddns` | 动态域名解析框架 | 已内置 `aliyun` / `cloudflare` / `dnspod-v3` 脚本 |
| ✓ | `luci-app-sqm` + `sqm-scripts-nss` | 智能队列管理（压延迟/抗缓冲膨胀） | 走 NSS 硬件加速；若缺 `kmod-qca-nss-drv-qdisc` 勿开软件 SQM |
| ✓ | `luci-app-upnp` | UPnP / NAT-PMP 自动端口映射 | 游戏/BT 场景 |
| ✓ | `luci-app-wol` / `luci-app-wifihistory` | 网络唤醒 / 无线连接历史 | 轻量实用 |
| ○ | `luci-app-ddns-go` | 多服务商 DDNS 守护进程 | Web 配置更直观 |
| ○ | `luci-app-adblock-fast` | 基于 dnsmasq 的轻量 DNS 广告过滤 | 低内存占用，推荐 |
| ○ | `luci-app-adguardhome` | 独立 DNS 服务器 + 过滤 + 统计 | 约占 50–100 MiB 内存 |
| ○ | `luci-app-smartdns` / `https-dns-proxy` | DNS 分流缓存 / DoH 转发 | 按需与代理配合 |
| ○ | `luci-app-nlbwmon` / `luci-app-vnstat2` | 按 IP / 接口统计流量 | 开销低 |
| ○ | `luci-app-msd_lite` / `luci-app-udpxy` | IPTV 组播转 HTTP 单播 | 二选一 |
| ○ | `luci-app-mwan3` / `luci-app-pbr` | 多线负载 / 策略路由 | 单线无需；与代理并用时注意规则冲突 |
| ○ | `luci-app-acme` | Let's Encrypt 证书自动续期 | 需 80/443 或 DNS API 验证 |

---

## 3. 存储与文件共享

| 状态 | 包名 | 用途 | 备注 |
|:-:|---|---|---|
| ✓ | `luci-app-samba4` | SMB/CIFS 文件共享（用户态全功能） | 兼容性好 |
| ✓ | `luci-app-diskman` + `smartmontools` | 磁盘分区、格式化、挂载与 SMART 检测 | 配合 `automount` / `block-mount` |
| ✓ | `kmod-usb-storage*` + `kmod-fs-*` + `kmod-nls-*` | USB 3.0 与 ext4/vfat/exfat/ntfs3/btrfs 驱动 | 外接 U 盘/移动硬盘必备 |
| ○ | `ksmbd-server` + `luci-app-ksmbd` | 内核态 SMB3 服务 | 更快更省内存，老客户端兼容性略弱 |
| ○ | `luci-app-aria2` / `transmission` / `qbittorrent` | 下载器 | 按内存余量选用 |
| ○ | `hd-idle` / `luci-app-hd-idle` | 外接硬盘空闲休眠 | 移动硬盘推荐 |
| ○ | `luci-app-rclone` / `minidlna` / `nfs` | 云盘同步 / DLNA 媒体 / NFS 共享 | 按需 |

---

## 4. 远程与组网

| 状态 | 包名 | 用途 | 备注 |
|:-:|---|---|---|
| ✓ | `tailscale` + `ca-bundle` | 官方 Tailscale 零配置组网 | 首启已自动配好 `tailscale0` 接口与防火墙；公网 IPv6 自动直连，纯 IPv4 自动打洞/DERP 兜底；首次 `tailscale up` 后全在官方控制台管理 |
| ○ | `luci-proto-wireguard` + `wireguard-tools` + `kmod-wireguard` | WireGuard 内核态 VPN | 已从默认包移除，需要时可从官方源补装 |
| ○ | `luci-app-zerotier` / `luci-app-openvpn` | 异地组网 / OpenVPN | 按需 |
| ○ | `luci-app-frpc` / `cloudflared` / `sshtunnel` | 内网穿透 | 按需 |

---

## 5. 系统与运维

| 状态 | 包名 | 用途 | 备注 |
|:-:|---|---|---|
| ✓ | `luci-app-ttyd` / `luci-app-commands` | 网页终端 / 自定义命令按钮 | 注意仅限内网访问，勿暴露至 WAN |
| ✓ | `luci-app-autoreboot` / `zram-swap` | 定时重启 / 内存压缩交换 | 日常维护 |
| ○ | `luci-app-statistics` / `luci-app-watchcat` | collectd 性能图表 / 断网看门狗 | `watchcat` 勿与 `autoreboot` 叠加 |
| ○ | `luci-app-package-manager` | 官方软件包管理页 | 使用 iStore 时可选作后备 |
| ⚠️ | `luci-app-dockerman` | Docker 管理 | 1 GiB 运存余量紧张，不推荐 |
| ⚠️ | **`luci-app-attendedsysupgrade` / `owut`** | 在线升级 | **禁止安装**：官方 ImageBuilder 会丢失全部源码定制与 NSS 内核模块 |
