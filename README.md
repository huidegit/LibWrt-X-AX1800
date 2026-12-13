# LibWrt X AX1800

京东云亚瑟 AX1800 Pro（IPQ6000 / `ipq6018-jdcloud_re-ss-01`）的自编固件仓库。

底座是 [LiBwrt/LibWrt](https://github.com/LiBwrt/LibWrt) `25.12-nss`（**apk** 包管理，内核 6.12），
本仓库是它的 fork：上游源码原样保留，所有定制集中在 `ax1800/` 下，同步上游用 merge 而不是强推。

> 上游 README（NSS 功能矩阵、设备支持范围）见 [LiBwrt/LibWrt](https://github.com/LiBwrt/LibWrt)。
> 本仓库关心的只有这一台机器。

---

## 这台机器

| 项 | 值 |
|---|---|
| 机型 | 京东云亚瑟 AX1800 Pro，`ipq6018-jdcloud_re-ss-01` |
| SoC | IPQ6000（qualcommax / ipq60xx），ath11k 无线 + NSS 硬件加速 |
| 运存 | **1 GiB（硬改）**，`free` 显示 ~878 MiB 正常（Q6 保留区 85 MiB） |
| eMMC | 30,212,096 扇区 = 14.41 GiB，扇区 512 B |
| 分区表 | GPT，**12M 布局**：`0:HLOS` 12 MiB、rootfs 2 GiB、`p27` 数据盘 11.42 GiB |
| U-Boot | chenxin527 版；网页只有 `/firmware.html`、`/ptable.html`、`/backup.html` 等 |

完整分区表、设备号换算（`mmcblk0pN` 的 N = 表里 `#` − 1）、偏移与刷机顺序：
**[ax1800/device-partitions.md](ax1800/device-partitions.md)** —— 动分区前必须先看。

---

## 固件里有什么

- **NSS 全套硬件加速**：`kmod-qca-nss-drv*` / `-ecm`，PPPoE、L2TP、GRE、VLAN、Mesh 与组播走 NSS 核心
- **代理**：
  - **[honk](https://github.com/daeuniverse/honk)**（`honk` + `luci-app-honk` + `vmlinux-btf-builtin`）：Rust 编写的 eBPF 透明代理引擎，内置官方静态预编译二进制（含 Clash API、原生 API 与内嵌 doona 面板）及完整内核 BTF/ftrace/NFQUEUE 依赖
  - **OpenClash**（含 `dnsmasq-full` / `ruby` / `kmod-tun` / `kmod-nft-tproxy`）；与 `honk` 请勿同时接管同一批流量
- **网络**：usteer（双频合一频段引导）、ddns + 阿里云/Cloudflare/DNSPod 脚本、sqm-scripts-nss、UPnP、WOL、无线连接历史
- **全锥 NAT1**：`firewall4` fullcone（LibWrt 自带补丁 + `kmod-nft-fullcone`）
- **存储**：Samba4、diskman、automount、USB 与 ext4/vfat/exfat/ntfs3/btrfs 驱动、nls（含 cp936）
- **远程**：官方 **Tailscale**（`tailscale` + `ca-bundle`），首启脚本自动建好 `tailscale0` 接口与防火墙区域，公网 IPv6 环境自动点对点直连
- **系统**：ttyd、commands、autoreboot、zram-swap、iStore（`luci-app-store`）、argon 3.x 主题
- **中文界面**：常用 LuCI 应用的中文语言包

插件全表（用途 / 依赖 / 注意事项）见 **[ax1800/plugin-catalog.md](ax1800/plugin-catalog.md)**。

## 开箱默认值

| 项 | 值 |
|---|---|
| 管理地址 | `192.168.1.1` |
| 账号 / 密码 | `root` / `root`（**固定值，刷完第一件事改掉**） |
| WiFi | 双频合一，SSID `CLI`，加密 `sae-mixed`（WPA2-PSK + WPA3-SAE 混合），密码 `12345678` |
| 无线参数 | 2.4G `HE20`（保 20MHz 又不丢 WiFi6）、5G `HE80`、`channel=auto`、`country=CN`、11k/11v 开、11r 关 |
| WAN | **DHCP**（拨号命令见下） |
| IPv6 | LAN 侧已开（`ip6assign=60` + RA/DHCPv6 server），`wan6=dhcpv6` |
| Tailscale | 已预配 `tailscale0` 接口与防火墙（`tailscale <-> lan`、`tailscale -> wan`），开机自启，首次只需执行 `tailscale up` |
| honk | 默认开机不自启，在 LuCI `honk` 页面配置节点/规则后开启 |
| 主题 | argon 3.x |

> ⚠️ 默认口令（`root`/`root`、WiFi `12345678`）只适合内网自用。固件会发布到公开 Release，
> 介意的话把仓库转私有，或刷机后立即修改密码。

### 改拨号

```sh
uci set network.wan.proto='pppoe'
uci set network.wan.username='宽带账号'
uci set network.wan.password='宽带密码'
uci set network.wan.ipv6='1'
uci commit network && /etc/init.d/network restart
```

### 启用 Tailscale（公网 IPv6 直连）

首启脚本已配置好 `tailscale0` 接口和防火墙规则，刷机后在 SSH 或 `ttyd` 网页终端执行一次即可：

```sh
/etc/init.d/tailscale start
tailscale up --advertise-routes=192.168.1.0/24 --accept-routes --accept-dns=false
```

打开终端输出的登录链接完成授权，之后在 Tailscale 官方控制台审批子网路由即可。

---

## 自动构建与发布

```
WSL2（当前主用）  local-build.sh   feeds(lock 钉子) → 配置 → 编译 → 校验 → 差分打包 apk 源
      ↓
Windows 侧        publish.sh       推 apk-repo 分支 + 单条目 Release（tag 固定 ax1800-local）
```

- **本地构建（WSL2）为主**：`sh ax1800/scripts/local-build.sh 12288`，一条龙到出镜像和
  apk-repo 打包（含 CRLF 守卫、镜像内容自检、feeds.lock 钉子）。
- **发布**：`sh ax1800/scripts/publish.sh`（Windows Git Bash）——推 apk-repo 分支 +
  创建/更新固定条目 `ax1800-local`（资产覆盖，不刷屏）。详见
  **[ax1800/README.md](ax1800/README.md#构建)**。
- **GitHub Actions（备用）**：恢复后手动触发 Actions → **Build AX1800 12M**（`kernel_size` 默认 `12288`）。
- `.upstream-state` 记录「已同步/已构建的上游 SHA」（当前基线 `66866639`）。
- Release 正文自动生成：上游变更日志、本次固件体积与包数、apk 源地址、刷写说明。

产物 `bin/targets/qualcommax/ipq60xx/*factory.bin`（U-Boot `/firmware.html`）与 `*sysupgrade.bin`。

---

## 软件源

固件是 **apk**（LibWrt 默认 `CONFIG_USE_APK=y`），内置 `openwrt-25.12.pem`、`immortalwrt-25.12.pem` 与自建源公钥。

| 源 | 包数（aarch64_cortex-a53） |
|---|---:|
| **immortalwrt 25.12-SNAPSHOT**（已选） | **10,157** |
| openwrt `releases/packages-25.12` | 8,596 |
| openwrt snapshots | 9,798 |
| `dl.openwrt.ai` | 只有 `.ipk`，apk 固件用不了 |

约束与解法：自编内核的 kmod 与 NSS/honk 私有包任何官方源都没有——
**解法见下节自建 apk 源**，`kmod-*` 从自建源装（内核哈希对得上），用户空间包走官方活源。

---

## 目录

```
ax1800/
  README.md              构建、首启、honk 与 Tailscale 详细说明
  device-partitions.md   设备与分区事实底稿
  plugin-catalog.md      插件清单（用途/依赖/注意事项）
  config/                配置片段（机型、包、iStore、honk/dae 内核+1GB 优化、软件源、自建源开关、feeds.lock）
  files/                 rootfs 覆盖层（首启脚本 / rc.local 源自愈 / 静态 distfeeds）
  patches/               honk-prebuilt.Makefile（官方预编译 honk-core 打包规则）
  scripts/               set-kernel-size.sh（12M 内核分区改写）
                         local-build.sh（本地一键构建，WSL2）
                         publish.sh（发布：推 apk-repo + 单条目 Release，Windows 侧）
.github/workflows/
  build.yml              构建 + 校验 + apk 源差分发布（Actions 备用）
  sync-upstream.yml      上游同步（已暂停，见文件内注释）
```

## 已知坑

- **6M / 12M 固件不能互刷**，`sysupgrade` 不检查分区边界；`honk` 需要内核内置 BTF，必须使用 12M 模式（`12288`）
- **别装 `owut` / `luci-app-attendedsysupgrade`**：ASU 用官方 ImageBuilder 重建，定制全丢
- `luci-i18n-*` 是 HIDDEN 符号，直接写 `.config` 会被 `defconfig` 静默丢弃
- 跑代理前别开软件卸载（`flow_offloading`），否则部分流量绕过 eBPF/TUN/TPROXY；`honk` 与 `OpenClash` 不要同时启用
- 路由器上没有 `od`、`timeout`、`partx`、`sgdisk`、`fdisk`；有 `parted`、`blkid`、`mkfs.ext4`
- busybox ash **不认 `$'...'`**
- **别 `apk upgrade` 整个系统**，也别执行 `apk upgrade --prune` / `--available`：自编 NSS 内核与官方源内核哈希不同，整机升级会破坏所有 `kmod-*`；装单个包请用 `apk add 包名`
- **包源被换成 `mirrors.vsean.net`（已处理）**：`99-ax1800` 与 `/etc/rc.local` 做了双保险钉回 `downloads.immortalwrt.org`

## 自建 apk 源（apk-repo 分支）

固件里自编 `kmod-*` 绑死本机内核哈希，公共源无法匹配。构建脚本会把全部 `kmod-*`、`kernel-*` 以及官方/iStore 源里没有的私有包（NSS 固件、`honk`、`luci-app-honk` 等）用 `apk mkndx` + `apk adbsign` 签名后推送到本仓库 `apk-repo` 分支，并在固件内写入 `/etc/apk/repositories.d/00-ax1800.list`：

- `https://raw.githubusercontent.com/huidegit/LibWrt-X-AX1800/apk-repo/target/packages.adb`
- `https://raw.githubusercontent.com/huidegit/LibWrt-X-AX1800/apk-repo/kmods/packages.adb`

私钥：`private-key.pem`（本地放源码树根，已 gitignore，绝不入库；CI 放 Secret `APK_SIGNING_KEY`）。私钥需跨构建复用，换新钥后旧固件将报 `UNTRUSTED signature`。

## 许可

上游 LibWrt / OpenWrt 均为 GPL-2.0，`honk` 为 GPL-3.0-only，本仓库遵循对应组件许可。
