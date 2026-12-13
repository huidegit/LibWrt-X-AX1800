# LibWrt X AX1800 工程与运维手册

> 本文档为 **京东云亚瑟 AX1800 Pro**（IPQ6000 / `ipq6018-jdcloud_re-ss-01`）定制构建的完整工程说明，涵盖文件索引、构建发布、首启配置、`honk`、`Tailscale`、NSS 调优、刷前校验与排错记录。

---

## 1. 文件索引

| 路径 | 用途 |
|---|---|
| `ax1800/device-partitions.md` | **设备与分区事实底稿**：eMMC 28 项分区、设备号换算、6M/12M 边界、GPT 修复、`p27` 数据盘与恢复 |
| `ax1800/plugin-catalog.md` | 可编译插件选型表（已内置 / 可选 / 互斥与内存代价） |
| `ax1800/config/device.config` | 机型、版本串、中文默认设置、`argon` 主题、`kmod-tcp-bbr` |
| `ax1800/config/packages.config` | 选中的软件包（`honk` / `OpenClash` / `Tailscale` / `luci-ssl` / `lsblk` / NSS 子模块 / 存储 / 工具 / 中文） |
| `ax1800/config/packages-store.config` | 官方 `linkease/istore` 及其依赖（含 `xz-utils`） |
| `ax1800/config/kernel-nss.config` | 与分区大小无关的 1GB 内存画像 + `SKB_RECYCLER` + NSS Mesh/组播/qdisc 优化（6144 与 12288 均加载） |
| `ax1800/config/kernel-dae.config` | 仅 12M 模式加载的 `honk`/`dae` 内核能力（BTF / XDP / kprobe / ftrace / cgroup BPF / netns） |
| `ax1800/config/no-honk-6144.config` | 6M（6144）模式专用覆盖：自动剔除无 BTF 时无法运行的 `honk` 系列 |
| `ax1800/config/repos.config` | 运行时 `apk` 源与 feed 开关 |
| `ax1800/config/apk-repo.config` | 自建 `apk` 源签名开关（`CONFIG_SIGNED_PACKAGES=y`） |
| `ax1800/config/feeds.lock.json` | 全部 10 个外部源的 **40 位完整 SHA** 钉子（本地与 CI 共用单一事实源；删除该文件即恢复浮动更新） |
| `ax1800/patches/honk-prebuilt.Makefile` | 官方预编译 `honk-core`（`aarch64-unknown-linux-musl-full`，含 SHA256 校验）打包规则 |
| `ax1800/files/etc/uci-defaults/99-ax1800` | 首启配置：时区、源钉扎、root 密码哈希写入 `/etc/shadow`、LAN/WAN/IPv6、NAT1、`Tailscale` 接口与防火墙、Wi-Fi、主题 |
| `ax1800/files/etc/uci-defaults/zz-ax1800` | 排在 `99-default-settings-chinese` 之后重放 IPv6 / 中文语言 / `usteer` 菜单汉化 |
| `ax1800/files/etc/hotplug.d/iface/99-ax1800-udpgro` | WAN/WAN6 `ifup` 时自动开启网卡 UDP GRO 转发（提升 `Tailscale` 直连吞吐） |
| `ax1800/files/etc/rc.local` | 开机包源自愈（防 `mirrors.vsean.net` 回归） |
| `ax1800/files/etc/apk/repositories.d/distfeeds.list` | 静态 `distfeeds` 覆盖，剔除上游死链 |
| `ax1800/scripts/local-build.sh` | **WSL2 本地一键构建**：feeds 清理与锁定 → 配置 → 编译 → 多重校验 → 差分签名 `apk-repo` |
| `ax1800/scripts/publish.sh` | **Windows 侧发布**：推送 `apk-repo` 分支 + 单条目 Release（`ax1800-local`） |
| `ax1800/scripts/set-kernel-size.sh` | 精确改写 `jdcloud_re-ss-01` 的 `KERNEL_SIZE`（6144k / 12288k） |
| `ax1800/scripts/verify-firmware.py` | **刷前完整性校验**：校验 `fwtool` 元数据 trailer CRC-32 与可选 SHA256 |

---

## 2. 构建与发布流程

### 2.1 本地构建（WSL2 / Ubuntu 22.04，推荐主用）

- **环境要求**：源码放在 WSL `ext4` 分区（切勿放 `/mnt/c`）；建议 16 核 / 20G 内存 / 60G 磁盘；编译依赖见 `.github/workflows/build.yml` 的 `apt` 列表；签名私钥 `private-key.pem` 放源码树根（已 `.gitignore`）。

```sh
git clone --depth 1 -b 25.12-nss https://github.com/huidegit/LibWrt-X-AX1800.git ~/LibWrt
cd ~/LibWrt
sh ax1800/scripts/local-build.sh 12288        # 12M 表（honk 必须）；原厂 6M 表传 6144
```

**脚本内置防坑机制**：
1. **40 位完整 SHA 锁定与二次构建防撞**：更新 feeds 前清理上次 `sed` 残留，按 `feeds.lock.json` 40 位完整 SHA 精确 fetch/checkout 后执行 `feeds update -i` 重建索引（本地与 GitHub Actions 完全同源）。
2. **Rust / Go 工具链防雷**：Rust 关闭 `download-ci-llvm` 并设 `x.py -j 4` 防 OOM；Go 自动将 `GOTOOLCHAIN=local` 改为 `auto` 防小版本拒编。
3. **SHA-512 密码哈希注入**：用 `openssl passwd -6` 在构建期生成哈希注入 `99-ax1800`，只读 `/rom` 与公开固件中不留任何明文密码（可通过 `ROOT_PASSWORD=xxx` 自定义）。
4. **五重产物校验**：FIT/SquashFS 边界校验 → `fwtool -i` 元数据 CRC 校验 → 内核 `CONFIG_SKB_RECYCLER=y` 校验 → 内核 `honk` 硬依赖（`DEBUG_INFO_BTF` / `BPF_SYSCALL` / `BPF_JIT` / `CGROUP_BPF` / `NET_NS`）编译期断言 → `unsquashfs` 解包清单与源地址校验。

### 2.2 发布（Windows Git Bash）

```sh
sh ax1800/scripts/publish.sh
```

固定更新单条目 Release（tag `ax1800-local`，资产 `--clobber` 覆盖）并强制推送单提交孤儿分支 `apk-repo`。

### 2.3 GitHub Actions（备用）

Actions → **Build AX1800 12M** → Run workflow（默认 `kernel_size=12288`）。Release 会自动附带 `verify-firmware.py` 与刷前校验说明。

---

## 3. 首启配置与日常使用

### 3.1 首启脚本执行顺序

1. `99-ax1800`：设置主机名/时区、钉扎 `apk_mirror`、设置 `root` 密码、配置 LAN/WAN/IPv6、开启全锥 NAT1、自动创建 `network.tailscale` 与 `firewall.tailscale`（放行 `tailscale <-> lan`、`tailscale -> wan`）、配置双频合一 Wi-Fi（`CLI` / `12345678` / `sae-mixed` / 非 DFS 5G 信道）、启用 `usteer` 与 `tailscale` 自启，并执行双 radio 与引号自检。
2. `99-default-settings-chinese`（上游包）：此时 `apk_mirror` 已被钉扎，但会重置部分 `dhcp.lan` 与 `luci.main.lang`。
3. `zz-ax1800`：在最后重放 IPv6（RA + Stateful DHCPv6）、`zh-cn` 语言与 `usteer` 菜单汉化，并清理 LuCI 缓存。

### 3.2 honk（eBPF 透明代理）

- **集成方式**：拉取官方 [daeuniverse/openwrt-packages](https://github.com/daeuniverse/openwrt-packages) 的 `honk`、`luci-app-honk`、`luci-lib-daeuniverse`、`vmlinux-btf-builtin`，并用 `ax1800/patches/honk-prebuilt.Makefile` 打包官方静态 `honk-core-v0.1.0-beta.7-aarch64-unknown-linux-musl-full.tar.gz`（免装 Rust nightly 与 `bpf-linker`）。
- **内核与模块依赖**：`kernel-dae.config` 已启用 `DEBUG_INFO_BTF`、`XDP_SOCKETS`、`KPROBES`、`BPF_EVENTS`、`FUNCTION_TRACER`、`DYNAMIC_FTRACE`；`packages.config` 已显式 `=y` 锁定 `kmod-veth`、`kmod-sched-core`、`kmod-sched-bpf`、`kmod-nft-queue`、`kmod-nfnetlink-queue`、`v2ray-geoip`、`v2ray-geosite`。
- **启用方法**：默认开机不自启。刷机后在 LuCI **honk** 页面编辑 `/etc/honk/config.dae`（可开启内嵌 doona 面板或 Clash API）再勾选启用。切勿与 `OpenClash` 同时启用。

### 3.3 Tailscale（替代 WireGuard）

- 仅内置 ImmortalWrt 官方 `tailscale`（零第三方 LuCI 依赖），`99-ax1800` 已自动配好 `tailscale0` 接口与防火墙。
- 刷机后在 SSH 或 `ttyd` 网页终端执行一次授权：
  ```sh
  /etc/init.d/tailscale start
  tailscale up --advertise-routes=192.168.1.0/24 --accept-routes --accept-dns=false
  ```
- 后续子网路由审批、Exit Node、ACL 与状态查看全部在 [Tailscale 官方后台](https://login.tailscale.com/admin/machines)完成。

---

## 4. 1GB 内存与 NSS 性能优化

| 配置项 | 作用与说明 |
|---|---|
| `CONFIG_IPQ_MEM_PROFILE_256=y` | SoC 内存画像 256M 档，内核缓冲更保守，留出更多可用内存 |
| `CONFIG_ATH11K_MEM_PROFILE_512M=y` | `ath11k` 无线驱动小内存方案 |
| `CONFIG_NSS_MEM_PROFILE_HIGH=y` | NSS NAT 表项高配（1GB 硬改机适用） |
| `CONFIG_NSS_FIRMWARE_VERSION_11_4=y` | 锁定 NSS 固件 11.4（与 `laipeng668/nss-packages` 匹配） |
| `CONFIG_KERNEL_SKB_RECYCLER=y` + `_MULTI_CPU=y` | QSDK 多核 SKB 回收器（显式开启，避免 256 画像默认覆盖为 `n`） |
| `CONFIG_NSS_DRV_WIFI_MESH_ENABLE=y` + `ATH11K_NSS_MESH_SUPPORT=y` | NSS Wi-Fi Mesh 硬件卸载 |
| `CONFIG_PACKAGE_kmod-qca-mcs=y` | NSS 组播卸载 |

---

## 5. 刷前校验与 `apk-repo` 说明

### 5.1 刷前校验（防坏镜像变砖）

```sh
sha256sum -c sha256sums --ignore-missing
python3 ax1800/scripts/verify-firmware.py libwrt-qualcommax-ipq60xx-jdcloud_re-ss-01-squashfs-sysupgrade.bin
```

`verify-firmware.py` 使用纯 Python 标准库校验 `FWx0` trailer 的 CRC-32 与 JSON 元数据，Windows/Linux 均可直接运行。校验不通过的镜像必须重新下载，严禁 `sysupgrade -F`。

### 5.2 运行时软件源

| 文件 | 源内容 |
|---|---|
| `/etc/apk/repositories.d/00-ax1800.list` | 自建 `apk-repo`（全部自编 `kmod-*`、`kernel-*` 以及 `honk` / `luci-app-honk` / NSS 固件等私有包） |
| `/etc/apk/repositories.d/distfeeds.list` | ImmortalWrt `25.12-SNAPSHOT` 的 `base` / `luci` / `packages` / `routing` / `telephony` |
| `/etc/apk/repositories.d/compat.list` | iStore 官方 `compat` 源 |

---

## 6. 已知坑与排错备忘

- **默认密码**：`root`/`root` 与 Wi-Fi `12345678`，刷完立即修改。
- **分区边界**：6M 与 12M 固件不可互刷；`honk` 需要内置 BTF，必须 12M 构建。
- **`apk` 使用禁忌**：禁止整机 `apk upgrade`、`--prune`、`--available`；禁止安装 `owut` / `luci-app-attendedsysupgrade`。
- **SQM 生态缺口**：若构建触发 `sqm-scripts-nss` 断言，请勿在 LuCI 启用软件 SQM（会脱离 NSS 快路径）。
- **WSL2 环境**：脚本已自动设置 `FORCE_UNSAFE_CONFIGURE=1` 并清洗 Windows `PATH`（防 rust `find -execdir` 拒执）；WSL 的 `/tmp` 关机即清空，持久构建目录请放 `/root`。

---

## 7. 借鉴来源

| 项目 | 借鉴内容 |
|---|---|
| [natserver/istoreos](https://github.com/natserver/istoreos) / [NatserverWrt](https://github.com/natserver/NatserverWrt) | `unsquashfs` 镜像内容自检、CRLF 守卫、上游版本去重 |
| [EmptyGhost/LibWrt-JDC-RE-SS-01-CI](https://github.com/EmptyGhost/LibWrt-JDC-RE-SS-01-CI) | 单条目 Release 模式、`HiGarfield/cachewrtbuild` 缓存 |
| [cookorz1/ax1800pro-cookwrt](https://github.com/cookorz1/ax1800pro-cookwrt) | `feeds.lock.json` 可复现构建思路 |
| [ZqinKing/wrt_release](https://github.com/ZqinKing/wrt_release) | 1GB 内存画像三件套、SKB 回收器、NSS Mesh/组播卸载 |
| [daeuniverse/openwrt-packages](https://github.com/daeuniverse/openwrt-packages) | `honk` / `luci-app-honk` / `vmlinux-btf-builtin` 官方 OpenWrt 包装 |
