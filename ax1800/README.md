# LibWrt X AX1800

京东云亚瑟 AX1800 Pro（IPQ6000 / `ipq6018-jdcloud_re-ss-01`）的自编固件。
底座是 [LiBwrt/LibWrt](https://github.com/LiBwrt/LibWrt) `25.12-nss`（apk 包管理），本仓库是它的 fork，
所有定制都放在 `ax1800/` 下，不动上游源码。

---

## 文件

| 路径 | 内容 |
|---|---|
| `ax1800/device-partitions.md` | **设备与分区事实底稿**：eMMC 28 项分区、设备号换算、6M/12M 边界、GPT 修复、`p27` 数据盘、刷机顺序、备份 MD5 与恢复 |
| `ax1800/plugin-catalog.md` | 可编译插件清单：用途、依赖、注意事项 |
| `ax1800/config/device.config` | 机型、版本串、中文默认设置、主题 |
| `ax1800/config/packages.config` | 选中的软件包（honk / OpenClash / Tailscale / 网络 / 存储 / 工具 / 中文） |
| `ax1800/config/packages-store.config` | iStore（`luci-app-store`）及其依赖 |
| `ax1800/config/kernel-dae.config` | **honk / dae 内核能力**（BTF / XDP / kprobe / ftrace / bpf）+ **1GB 内存画像与 NSS 性能优化** |
| `ax1800/config/repos.config` | 运行时 apk 源与 feed 开关 |
| `ax1800/config/apk-repo.config` | 自建 apk 源的构建开关（`SIGNED_PACKAGES`） |
| `ax1800/config/feeds.lock.json` | feed 钉子：全部 feed 锁到已同步的已知良好提交（删掉本文件即恢复浮动更新） |
| `ax1800/patches/honk-prebuilt.Makefile` | 官方预编译 `honk-core`（`aarch64-unknown-linux-musl-full`，含 SHA256 校验）OpenWrt 打包规则 |
| `ax1800/files/etc/uci-defaults/99-ax1800` | 首启配置：IPv6、NAT1、Tailscale 接口与防火墙、双频合一 WiFi、时区、主题 |
| `ax1800/files/etc/uci-defaults/zz-ax1800` | 在 `default-settings-chn` 之后重放 IPv6 / 中文语言 / usteer 菜单汉化 |
| `ax1800/scripts/set-kernel-size.sh` | 内核分区 6144k → 12288k（12M 表必须） |
| `ax1800/scripts/local-build.sh` | **本地一键构建**（WSL2）：feeds → config → 编译 → 校验 → apk 源打包 |
| `ax1800/scripts/publish.sh` | **发布脚本**（Windows 侧）：推 apk-repo + 单条目 Release |
| `.github/workflows/build.yml` | GitHub Actions 构建流程（账单恢复后可用） |

---

## 这台机器

| 项 | 值 |
|---|---|
| 机型 | 京东云亚瑟 AX1800 Pro，`ipq6018-jdcloud_re-ss-01` |
| SoC | IPQ6000（qualcommax / ipq60xx），ath11k + NSS 硬件加速 |
| 运存 | **1 GiB（硬改）**，`free` 显示 ~878 MiB 正常（Q6 保留区 85 MiB） |
| eMMC | 30,212,096 扇区 = 14.41 GiB，扇区 512 B |
| 分区表 | GPT，**12M 布局**：`0:HLOS` 12 MiB、rootfs 2 GiB、`p27` 数据盘 11.42 GiB |
| U-Boot | chenxin527 版；网页只有 `/firmware.html`、`/ptable.html`、`/backup.html` 等 |

分区与刷机细节见 [ax1800/device-partitions.md](device-partitions.md)。

---

## 构建

### 本地构建（WSL2，当前主用）

前置：WSL2 + Ubuntu 22.04，编译依赖装齐（清单见 `build.yml` 的 apt 步骤），源码放 **ext4**（不要放 `/mnt/c`）。
建议 16 核 / 20G 内存 / 60G 磁盘。apk 签名私钥放树根 `private-key.pem`（gitignored，绝不入库）。

```sh
git clone --depth 1 -b 25.12-nss https://github.com/huidegit/LibWrt-X-AX1800.git ~/LibWrt
cd ~/LibWrt
sh ax1800/scripts/local-build.sh 12288        # 12M 表（honk 必须）；原厂 6M 表传 6144
```

脚本一条龙：feeds（**全 feed 按 `feeds.lock.json` 钉到已知良好提交**）→ 拉取 `daeuniverse/openwrt-packages` 并套用 `honk-prebuilt.Makefile` → 合并配置片段 → `set-kernel-size.sh` → CRLF 守卫 → 密码注入（默认 `root`）→ `make download` → `make IGNORE_ERRORS=m` → FIT/manifest 校验 → **镜像内容自检**（解包 sysupgrade 验证 `honk-core`、`tailscaled`、首启脚本与源地址）→ **差分打包自建 apk 源**到 `bin/apk-repo-out/`。

编完后在 Windows 侧一条命令发布（**单条目 Release 模式**：tag 固定 `ax1800-local`，每次构建更新同一条目，资产 `--clobber` 覆盖）：

```sh
sh ax1800/scripts/publish.sh
```

### GitHub Actions（备用）

恢复后 Actions → **Build AX1800 12M** → Run workflow（`kernel_size` 默认 `12288`）。`sync-upstream.yml` 的每日自动同步与构建派发默认暂停，恢复方法见该文件注释。

---

## 首启做了什么

`ax1800/files/etc/uci-defaults/99-ax1800` 在第一次开机时执行一次：

| 项 | 设置 |
|---|---|
| **root 密码** | **`root`（默认）——刷完第一件事改掉**：`passwd root` |
| 主机名 / 时区 | `OpenWrt` / `Asia/Shanghai`，NTP 走阿里云 + cn.pool |
| IPv6 | LAN `ip6assign=60` + RA/DHCPv6 server（`ra_flags` 按 list 逐条 `add_list`）；`wan6=dhcpv6` |
| WAN | **默认 DHCP**（以后拨号见下） |
| 全锥 NAT | `firewall.@defaults[0].fullcone=1`（NAT1），`fullcone6=0` |
| **Tailscale** | 自动建 `network.tailscale`（`proto=none`, `device=tailscale0`）与 `firewall.tailscale` 区域，放行 `tailscale <-> lan`、`tailscale -> wan`，并 `enable` 开机自启 |
| WiFi | 双频合一，SSID `CLI`，加密 `sae-mixed`（WPA2-PSK + WPA3-SAE 混合），密码 `12345678` |
| 无线参数 | 2.4G `HE20`、5G `HE80`（非 DFS 信道 149/153/157/161）、`channel=auto`、`country=CN`、11k/11v 开、11r 关、PMF 可选 |
| 自检 | 首启自检 radio 数量 ≥ 2 + 值里无引号，不过就不写标记、下次开机重试 |
| 卸载 | `flow_offloading` 保持关闭（代理要接管流量；硬件加速由 NSS 负责） |
| 主题 | argon 3.x（`/luci-static/argon`） |

### 以后改拨号

```sh
uci set network.wan.proto='pppoe'
uci set network.wan.username='宽带账号'
uci set network.wan.password='宽带密码'
uci set network.wan.ipv6='1'
uci commit network && /etc/init.d/network restart
```

---

## honk（eBPF 透明代理）

- **打包方式**：从官方 [daeuniverse/openwrt-packages](https://github.com/daeuniverse/openwrt-packages) 拉取 `honk`、`luci-app-honk`、`luci-lib-daeuniverse`、`vmlinux-btf-builtin`，并用 `ax1800/patches/honk-prebuilt.Makefile` 替换源码编译步骤，直接打入官方 Release 校验过的静态 `honk-core-v0.1.0-beta.7-aarch64-unknown-linux-musl-full.tar.gz`（免装 Rust nightly 与 `bpf-linker`）。
- **内核支撑**：`kernel-dae.config` 已开启 `DEBUG_INFO_BTF`、`XDP_SOCKETS`、`KPROBES`、`BPF_EVENTS`、`FUNCTION_TRACER`、`DYNAMIC_FTRACE`，`packages.config` 已显式 `=y` 选中 `kmod-veth`、`kmod-sched-core`、`kmod-sched-bpf`、`kmod-nft-queue`、`kmod-nfnetlink-queue`、`v2ray-geoip`、`v2ray-geosite`。
- **使用方式**：`honk` 默认开机不自启。刷完机在 LuCI 的 **honk** 页面配置 `/etc/honk/config.dae`（可开启内嵌 doona 面板或 Clash API）后再启用服务。注意不要与 `OpenClash` 同时接管流量。

---

## Tailscale（替代 WireGuard）

- 仅内置 ImmortalWrt 官方 `tailscale`（CLI + procd 服务，无第三方 LuCI 依赖），首启脚本已自动完成 `tailscale0` 接口与防火墙放行。
- 刷机后在 SSH 或自带的 `ttyd` 网页终端执行一次授权即可：
  ```sh
  /etc/init.d/tailscale start
  tailscale up --advertise-routes=192.168.1.0/24 --accept-routes --accept-dns=false
  ```
- 后续设备管理、子网路由审批、Exit Node 开关全在 [Tailscale 官方后台](https://login.tailscale.com/admin/machines)完成。具备公网 IPv6 时会自动点对点直连，纯 IPv4 外部环境自动打洞/DERP 兜底。

---

## 1GB 内存与 NSS 性能优化（kernel-dae.config）

本设备是 1 GiB 硬改机，配置里叠了一组 ZqinKing 亚瑟档案同款的优化：

| 配置 | 作用 |
|---|---|
| `IPQ_MEM_PROFILE_256` | SoC 内存画像 256M 档：内核缓冲更保守，可用内存更多 |
| `ATH11K_MEM_PROFILE_512M` | ath11k WiFi 驱动小内存方案 |
| `NSS_MEM_PROFILE_HIGH` | NSS NAT 表项高配（1GB 内存撑得住） |
| `NSS_FIRMWARE_VERSION_11_4` | 钉 NSS 固件 11.4（与 `laipeng668/nss-packages` 匹配） |
| `KERNEL_SKB_RECYCLER(+MULTI_CPU)` | SKB 回收器：QSDK 的 NAT 多核性能利器 |
| `NSS_DRV_WIFI_MESH_ENABLE` + `ATH11K_NSS_MESH_SUPPORT` + `MAC80211_MESH` | NSS Mesh 卸载 |
| `kmod-qca-mcs` | NSS 组播卸载 |

---

## 软件源与自建 apk-repo

固件是 **apk**（`CONFIG_USE_APK=y`）。内置 `openwrt-25.12.pem`、`immortalwrt-25.12.pem` 与自建源公钥 `public-key.pem`。

| 源 | 内容 |
|---|---|
| `00-ax1800.list` | **自建 apk-repo**（写死 `huidegit/LibWrt-X-AX1800`，kmods 全量 + 差分私有包，含 `honk` / `luci-app-honk` / NSS 固件） |
| `distfeeds.list` | immortalwrt 25.12-SNAPSHOT 的 base/luci/packages/routing/telephony |
| `compat.list` | iStore 官方 compat 源 |

- `CONFIG_ALL_KMODS=y` → 全量 kmod 以 `=m` 编出并发布至 `apk-repo`，供按需安装
- **在线只装用户空间包**；`kmod-*` 一律从自建源装（内核哈希对得上）

---

## 已知坑

- **root 默认密码 `root`**，WiFi 默认密码 `12345678`，刷完立即修改
- **6M / 12M 固件不能互刷**，`sysupgrade` 不检查分区边界；`honk` 依赖内核 BTF，必须用 12M 构建
- **别装 `owut` / `luci-app-attendedsysupgrade`**：会丢失全部 NSS 与自定义内核模块
- **sqm-scripts-nss 生态缺口**：如构建触发 SQM 断言，按脚本提示处理；修复前勿在 LuCI 启用软件 SQM（会把流量拉出 NSS 快路径）
- **default-settings-chn 会覆盖首启配置**：已通过字典序最后的 `zz-ax1800` 重放 IPv6 / 中文语言 / usteer 菜单汉化
