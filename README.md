# LibWrt X AX1800

> 面向 **京东云亚瑟 AX1800 Pro**（IPQ6000 / `ipq6018-jdcloud_re-ss-01`，1 GiB 硬改运存 + 12M 分区）的 **LibWrt 25.12-nss** 定制固件仓库。
>
> 底座为 [LiBwrt/LibWrt](https://github.com/LiBwrt/LibWrt) `25.12-nss`（Linux 6.12 + **apk** 包管理 + 满血 NSS 硬件加速）。所有定制集中在 `ax1800/` 下，上游源码保持原样并通过 merge 同步。

**快速导航**：[硬件规格](#硬件与分区规格) · [核心组件](#核心特性与内置组件) · [开箱上手](#开箱默认值与首次上手) · [刷前校验](#刷写与刷前校验) · [构建发布](#构建与发布) · [自建源](#自建-apk-源apk-repo) · [已知坑](#已知坑速查)

---

## 硬件与分区规格

| 项目 | 规格 |
|---|---|
| **目标机型** | 京东云亚瑟 AX1800 Pro（`ipq6018-jdcloud_re-ss-01`） |
| **处理器 / 加速** | Qualcomm IPQ6000（`qualcommax/ipq60xx`），ath11k 无线 + NSS 硬件卸载 |
| **运存（RAM）** | **1 GiB（硬改）**，`free` 显示 ~878 MiB 为正常（Q6 保留区 85 MiB） |
| **存储（eMMC）** | 14.41 GiB（30,212,096 扇区，512 B/扇区） |
| **分区表** | GPT **12M 布局**：`0:HLOS` 12 MiB / `rootfs` 2 GiB / `p27` 数据盘 11.42 GiB |
| **U-Boot** | chenxin527 版（Web 入口 `/firmware.html`、`/ptable.html`、`/backup.html`） |

> 动分区或救砖前请先阅读完整分区底稿：**[ax1800/device-partitions.md](ax1800/device-partitions.md)**。

---

## 核心特性与内置组件

| 分类 | 内置组件与说明 |
|---|---|
| **NSS 硬件加速** | `kmod-qca-nss-drv*` / `-ecm` / `kmod-qca-mcs`、PPPoE/L2TP/GRE/VLAN/Mesh/组播卸载、`SKB_RECYCLER` 多核回收器、1GB 内存画像调优 |
| **透明代理** | **[honk](https://github.com/daeuniverse/honk)**（`honk` + `luci-app-honk` + `vmlinux-btf-builtin`，内置官方静态 musl 预编译版，含 Clash API / 原生 API / 内嵌 doona 面板与完整 BTF/ftrace/NFQUEUE 内核支持）；同时保留 **OpenClash**（二者请勿同时启用） |
| **远程组网** | 官方 **Tailscale**（`tailscale` + `ca-bundle`），首启自动配好 `tailscale0` 接口与防火墙，WAN `ifup` 自动启用 UDP GRO 转发优化，公网 IPv6 环境自动点对点直连 |
| **网络增强** | 全锥 NAT1（`firewall4` + `kmod-nft-fullcone`）、`usteer` 双频漫游引导、`ddns`（阿里云 / Cloudflare / DNSPod）、`sqm-scripts-nss`、UPnP、WOL、无线连接历史 |
| **存储与共享** | `samba4`、`diskman`、`automount`、USB 3.0 驱动、`ext4` / `vfat` / `exfat` / `ntfs3` / `btrfs`、中文字符集 `cp936/utf8` |
| **系统与界面** | `argon 3.x` 主题、`luci-ssl`（支持 HTTPS 访问）、`iStore`（`luci-app-store`）、`ttyd` 网页终端、`commands`、`autoreboot`、`zram-swap`、`lsblk`、常用 LuCI 中文包 |

完整插件清单与互斥说明见 **[ax1800/plugin-catalog.md](ax1800/plugin-catalog.md)**。

---

## 开箱默认值与首次上手

| 配置项 | 默认值 |
|---|---|
| **管理地址** | `192.168.1.1` |
| **管理员账号 / 密码** | `root` / `root`（构建时仅注入 SHA-512 哈希写入 `/etc/shadow`，`/rom` 无明文残留；**刷完第一件事请修改**） |
| **Wi-Fi** | 双频合一，SSID `CLI`，`sae-mixed`（WPA2+WPA3），密码 `12345678` |
| **无线参数** | 2.4G `HE20`、5G `HE80`（非 DFS 信道 149/153/157/161）、`country=CN`、11k/11v 开、11r 关 |
| **网络 / IPv6** | WAN 默认 DHCP；LAN 已开启 IPv6（`ip6assign=60` + RA + Stateful DHCPv6） |
| **Tailscale / honk** | `tailscale0` 接口与防火墙已就绪且服务开机自启；`honk` 默认不自启，配置完成后手动启用 |

> [!WARNING]
> 默认密码（`root`/`root`、Wi-Fi `12345678`）仅用于首次初始化，刷机后请第一时间修改。

### 1. 修改密码

```sh
passwd root
```

### 2. 改为 PPPoE 宽带拨号（光猫桥接时）

```sh
uci set network.wan.proto='pppoe'
uci set network.wan.username='宽带账号'
uci set network.wan.password='宽带密码'
uci set network.wan.ipv6='1'
uci commit network && /etc/init.d/network restart
```

### 3. 启用 Tailscale（公网 IPv6 直连）

首启脚本已自动建好 `tailscale0` 接口与防火墙规则（`tailscale <-> lan`、`tailscale -> wan`），在 SSH 或 `ttyd` 终端执行一次授权即可：

```sh
/etc/init.d/tailscale start
tailscale up --advertise-routes=192.168.1.0/24 --accept-routes --accept-dns=false
```

打开终端输出的登录链接完成绑定，随后在 [Tailscale 控制台](https://login.tailscale.com/admin/machines) 审批子网路由。

---

## 刷写与刷前校验

> [!CAUTION]
> - **6M 与 12M 固件绝对不能互刷**，`sysupgrade` 不检查分区边界，刷错必砖；`honk` 需要内核内置 BTF，必须使用 **12M 模式（`12288`）**。
> - **禁止使用 `sysupgrade -F` 强刷**，请务必先通过下方校验。

先选择文件名中与设备分区表相符的 `6M` 或 `12M`。把镜像、`verify-firmware.py` 和 `sha256sums` 下载到同一目录。

1. **校验文件哈希**（确认镜像本身显示 `OK`）：
   ```sh
   sha256sum -c sha256sums --ignore-missing
   ```
2. **校验 `fwtool` 元数据 CRC**（防止传输截断或损坏）：
   ```sh
   python3 verify-firmware.py *-squashfs-*.bin
   ```
   输出 `CRC … 匹配` 后再刷写：
   - **首次 / U-Boot 刷机**：在 U-Boot `/firmware.html` 刷入 `*factory.bin`
   - **本固件内升级**：LuCI 系统升级或命令行 `sysupgrade *sysupgrade.bin`

---

## 构建与发布

```text
WSL2（本地主用）  ax1800/scripts/local-build.sh 12288
                  ├─ feeds.lock（40 位完整 SHA）锁定 + 二次构建清理 + GOTOOLCHAIN=auto
                  ├─ Rust 本地编译 LLVM（-j 4 防 OOM）+ daeuniverse/honk 预编译集成
                  ├─ SHA-512 密码哈希注入（/rom 零明文）
                  ├─ 编译 + FIT 边界 + fwtool CRC + honk/SKB 内核断言 + unsquashfs 自检
                  └─ 上传校验快照与模块完整性报告（不发布）
        │
        ▼
GitHub 手动发布    仅勾选 Release 后才更新 APK 源并公开版本
```

- **本地一键构建（WSL2 / Ubuntu 22.04）**：`sh ax1800/scripts/local-build.sh 12288`
- **发布脚本（Windows Git Bash）**：`sh ax1800/scripts/publish.sh`
- **GitHub Actions**：`25.12-nss` 分支的提交只做验证；Actions → **Build AX1800** 可选 6M、12M 或 `both`。正式发布另勾 `publish`，并要求配置持久的 `APK_SIGNING_KEY`；纯文档不触发编译。
- **实机诊断**：SSH 执行 `ax1800-status` 查看内核分区、温度、内存、NSS、ECM 连接、UDP GRO 与 Wi-Fi 速率。
- **升级保护**：新版会比较固件布局、设备 `0:HLOS` 容量及升级包内核/rootfs 大小。旧版固件缺少布局标记，sysupgrade 会提示需先刷入匹配 GPT 的新版 factory 固件。
- 详细步骤、依赖清单与排错说明见 **[ax1800/README.md](ax1800/README.md)**。

---

## 自建 apk 源（`apk-repo`）

自编 NSS 内核的 `kmod-*` 与本机内核哈希绑定，且 `honk`、`luci-app-honk`、NSS 固件等私有包在官方源中不存在。构建脚本会自动将这些包汇总并用 `apk mkndx` + `apk adbsign` 签名，按每次构建的唯一标签追加到 `apk-repo/builds/<tag>/`，固件内置 `/etc/apk/repositories.d/00-ax1800.list`：

- `https://raw.githubusercontent.com/huidegit/LibWrt-X-AX1800/apk-repo/builds/<tag>/target/packages.adb`
- `https://raw.githubusercontent.com/huidegit/LibWrt-X-AX1800/apk-repo/builds/<tag>/kmods/packages.adb`

旧固件仍用原有 `target/`、`kmods/`。发布新版本时保留这些目录和历次构建，避免旧设备丢失匹配内核 ABI 的包。

> 签名私钥 `private-key.pem`（本地放源码树根，已 `.gitignore`；CI 放 Secret `APK_SIGNING_KEY`）需跨构建复用。未发布验证构建会使用临时密钥，更换正式私钥后旧固件需重刷才能信任新源。

---

## 目录结构

```text
.
├── .github/workflows/
│   ├── build.yml                    # GitHub Actions 构建、校验与发布流程
│   └── sync-upstream.yml            # 上游同步流程（默认暂停，见文件注释）
├── .upstream-state                  # 上次成功发布的上游 LibWrt SHA 基线
├── README.md                        # 本文件
└── ax1800/
    ├── README.md                    # 详细构建、首启、honk 与 Tailscale 手册
    ├── device-partitions.md         # eMMC 28 分区表与救砖事实底稿
    ├── plugin-catalog.md            # 可编译插件清单与互斥说明
    ├── config/                      # 机型 / 软件包 / iStore / kernel-nss / kernel-dae / 6144 覆盖 / feeds.lock.json
    ├── files/                       # rootfs 覆盖层（99-ax1800 / zz-ax1800 / rc.local / hotplug UDP GRO / distfeeds）
    ├── patches/
    │   └── honk-prebuilt.Makefile   # 官方静态预编译 honk-core（SHA256 校验）打包规则
    └── scripts/
        ├── local-build.sh           # WSL2 本地一键构建与全套自检
        ├── prepare-build.sh         # 锁定源码、上游基线、布局和本轮源地址
        ├── check-images.py          # 校验两种镜像的内核、rootfs 和源地址
        ├── finish-build.sh          # 核对软件包与签名，生成发布快照
        ├── package-release.py       # 校验 ABI，生成资产、清单和说明
        ├── release.py               # 快照结构和完整性校验
        ├── publish.py               # 验证草稿、追加 APK 源并记录发布基线
        ├── publish.sh               # Git Bash / CI 发布分版本软件源与 Release
        ├── set-kernel-size.sh       # 12M/6M 内核分区尺寸改写
        └── verify-firmware.py       # 刷前 fwtool 元数据 CRC 与 SHA256 校验脚本
```

---

## 已知坑速查

- **严禁整机 `apk upgrade` / `--prune` / `--available`**：自编内核哈希与官方源不同，整机升级会导致无线和 NSS 模块全部失配；安装单包请只用 `apk add <包名>`。
- **严禁安装 `owut` / `luci-app-attendedsysupgrade`**：会丢失所有自定义配置与 NSS 内核模块。
- **代理互斥与卸载**：`honk` 与 `OpenClash` 不可同时启用；运行代理时保持 `flow_offloading=0`。
- **`mirrors.vsean.net` 死源**：`default-settings-chn` 首启会篡改源地址，已通过 `99-ax1800` + `rc.local` 双重钉回 `downloads.immortalwrt.org`。
- **`sqm-scripts-nss` 生态缺口**：若上游缺少 `kmod-qca-nss-drv-qdisc` 导致回退到软件 SQM，请勿在 LuCI 开启 SQM（会把流量拉出 NSS 快路径）。

---

## 许可

上游 LibWrt / OpenWrt 采用 GPL-2.0，`honk` 采用 GPL-3.0-only，本仓库遵循对应组件许可协议。
