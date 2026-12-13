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
| `ax1800/files/etc/uci-defaults/99-ax1800` | 首启配置：时区、源钉扎、root 密码哈希写入 `/etc/shadow`、LAN/WAN/IPv6、NAT1、主题 |
| `ax1800/files/etc/uci-defaults/99-ax1800-tailscale` | 按版本补充 Tailscale 网络、区域与转发 |
| `ax1800/files/etc/uci-defaults/99-ax1800-wifi` | 仅全新安装初始化无线，热插拔补频段并在本次启动内退避重试 |
| `ax1800/files/usr/libexec/ax1800-wifi` | 幂等双频初始化；尊重用户自定义配置，锁定并发首启 |
| `ax1800/files/lib/upgrade/zz-ax1800.sh` | 升级前核对固件布局、eMMC 分区及 sysupgrade 文件边界 |
| `ax1800/files/usr/sbin/ax1800-status` | 只读查看设备运行、NSS/ECM、温度、内存、Wi-Fi 和 UDP GRO 状态 |
| `ax1800/files/etc/uci-defaults/zz-ax1800` | 排在 `99-default-settings-chinese` 之后重放 IPv6 / 中文语言 / `usteer` 菜单汉化 |
| `ax1800/files/etc/hotplug.d/iface/99-ax1800-udpgro` | WAN/WAN6 `ifup` 时自动开启网卡 UDP GRO 转发（提升 `Tailscale` 直连吞吐） |
| `ax1800/files/etc/rc.local` | 开机包源自愈（防 `mirrors.vsean.net` 回归） |
| `ax1800/files/etc/apk/repositories.d/distfeeds.list` | 静态 `distfeeds` 覆盖，剔除上游死链 |
| `ax1800/scripts/local-build.sh` | **WSL2 本地一键构建**：feeds 清理与锁定 → 配置 → 编译 → 多重校验 → 差分签名 `apk-repo` |
| `ax1800/scripts/publish.sh` | **Git Bash / CI 发布**：核对快照、上传草稿、追加本轮软件源、公开 Release |
| `ax1800/scripts/set-kernel-size.sh` | 精确改写 `jdcloud_re-ss-01` 的 `KERNEL_SIZE`（6144k / 12288k） |
| `ax1800/scripts/verify-firmware.py` | **刷前完整性校验**：校验 `fwtool` 元数据 trailer CRC-32 与可选 SHA256 |
| `ax1800/scripts/kernel_checks.py` | 绑定实际内核配置、manifest 与 kmod 软件源，报告缺失可选模块 |
| `ax1800/scripts/quick-check.sh` | PR 快速检查工作流、shell、镜像校验及升级边界 |

---

## 2. 构建与发布流程

### 2.1 本地构建（WSL2 / Ubuntu 22.04，推荐主用）

- **环境要求**：源码放在 WSL `ext4` 分区（切勿放 `/mnt/c`）；建议 16 核 / 20G 内存 / 60G 磁盘；编译依赖见 `.github/workflows/build.yml` 的 `apt` 列表；签名私钥 `private-key.pem` 放源码树根（已 `.gitignore`）。

```sh
git clone --filter=blob:none --single-branch -b 25.12-nss https://github.com/huidegit/LibWrt-X-AX1800.git ~/LibWrt
cd ~/LibWrt
sh ax1800/scripts/local-build.sh 12288        # 12M 表（honk 必须）；原厂 6M 表传 6144
```

**脚本内置防坑机制**：
1. **40 位完整 SHA 锁定与二次构建防撞**：更新 feeds 前清理上次 `sed` 残留，按 `feeds.lock.json` 40 位完整 SHA 精确 fetch/checkout 后执行 `feeds update -i` 重建索引（本地与 GitHub Actions 完全同源）。
2. **Rust / Go 工具链防雷**：Rust 关闭 `download-ci-llvm` 并设 `x.py -j 4` 防 OOM；Go 自动将 `GOTOOLCHAIN=local` 改为 `auto` 防小版本拒编。
3. **SHA-512 密码哈希注入**：用 `openssl passwd -6` 在构建期生成哈希注入 `99-ax1800`，只读 `/rom` 与公开固件中不留任何明文密码（可通过 `ROOT_PASSWORD=xxx` 自定义）。
4. **镜像检查**：两种镜像均须通过 `fwtool -i /dev/null <镜像>`、CRC、布局标记、机型和源码修订号校验。按实际布局比较 FIT、SquashFS 与升级包中的内核和根文件系统。检查镜像内的脚本与源地址，6M 禁止包含 honk 组件，12M 要求 honk 及对应内核能力。
5. **构建与发布分离**：`bin/ax1800-release/` 下的 `assets/` 为最终文件，`apk/` 为对应的软件源。`build.json` 绑定提交、布局、内核 ABI、标签和每个文件的 SHA-256。`local-build.sh` 启动时撤销旧成功标记；只有本轮成功、快照完整才可发布。
6. **升级前布局保护**：factory/sysupgrade 元数据包含 6M 或 12M 标记。路由器读取 GPT 中的 `0:HLOS` 和 `rootfs` 容量，再用 `tar` 核对真实内核及根文件系统大小；布局不符、缺少标记、旧版固件或文件超限时拒绝升级。旧设备须先从 U-Boot `/firmware.html` 刷入与现有 GPT 匹配的新 factory 固件。这只能保护后续升级，不能代替刷机前确认 GPT 和 U-Boot。
7. **模块完整性**：以 `.vermagic` 精确选择内核配置；12M 缺少 honk 所需 BTF/BPF 时停止发布；镜像必需模块、内核 ABI、索引版本须一致。缺少的可选 kmod 数量及明细写入 `assets/kmods.json`。

### 2.2 发布（Windows Git Bash）

```sh
sh ax1800/scripts/publish.sh
```

Windows 侧需有 Python 3、Git 和已登录的新版 GitHub CLI（支持返回资产 `digest`）。默认从 `//wsl.localhost/Ubuntu-22.04/root/LibWrt` 读取；也可传入其他构建根目录。对于 WSL 的 `/root` 路径，脚本使用 `wsl.exe` 以该发行版的 root 用户读取构建快照，不需要更改目录权限。先将构建所用提交推送到本仓库。

发布时先复制到临时目录并校验全部文件，随后上传带 `6M` 或 `12M` 的独立草稿，核对 GitHub 返回的每个 SHA-256。所有资产就绪后才将该轮软件源追加到 `apk-repo`，再将草稿公开，标签指向实际构建的提交。上传中断可对同一快照重新执行脚本，已公开版本不会被覆盖。

### 2.3 GitHub Actions（备用）

PR 只跑快速检查，纯文档改动不触发编译。合入 `25.12-nss` 后默认构建验证 12M 版本，但不创建 Release、不推送 APK 源；固件与匹配 APK 源作为 `verify` artifact 保留。Actions → **Build AX1800** 可选 `6144`、`12288` 或 `both` 并行验收。只有从默认分支选择单一布局并勾选 `publish` 后，独立发布任务才获得写权限。正式发布必须配置稳定的 `APK_SIGNING_KEY` Secret；未发布验证构建使用临时密钥，不能作为正式可更新固件。

Actions 缓存的 `prefix: '.'` 指向源码根目录；两个布局共用 host/target toolchain 缓存，不缓存布局相关镜像和 target 软件包。SSH 执行 `ax1800-status` 可查看 `/sys/kernel/debug/ecm` 加速连接数、NSS、内存、温度和无线客户端速率；查看 ECM 计数前需确认 debugfs 已挂载。

构建机有 `staging_dir/host/bin/fwtool` 后，可在仓库根目录执行 `python3 -B -m unittest discover -s ax1800/tests`。也可用 `FWTOOL` 指定工具路径。用例使用临时镜像和模拟的 GitHub 响应，不会实际发布。

构建开始时使用源码提交与 `LiBwrt/LibWrt:25.12-nss` 的 `merge-base` 固定实际合入的上游提交。旧浅克隆会先补齐提交历史。手动同步按 Git 历史判断是否需要合并；只有成功发布了默认分支包含的提交后才推进 `.upstream-state`，并检查并发更新。定时同步与合并后自动构建仍暂停。

---

## 3. 首启配置与日常使用

### 3.1 首启脚本执行顺序

1. `99-ax1800`：首次设置主机名、时区、源、密码、LAN/WAN/IPv6、NAT、主题和 `usteer`。写入 `.ax1800-inited` 后不因无线设备迟到而重复执行。
2. `99-ax1800-tailscale`：独立检查 `.ax1800-tailscale-v1`，保留旧版配置升级也会执行。补充缺失的接口、区域和转发，保留已配置的值与匿名规则。已归入其他自定义区域的接口沿用原策略。
3. `99-ax1800-wifi`：全新安装时为 2.4G、5G 配置双频合一与非 DFS 信道；每个 radio 单独记录进度。缺少对应的 AP 时下次启动再补，已完成的 SSID 与信道保持不变。
4. `99-default-settings-chinese`（上游包）运行后，`zz-ax1800` 仅在全新安装时重放 IPv6 和中文语言设置，并处理 `usteer` 菜单汉化。

### 3.2 honk（eBPF 透明代理）

- **集成方式**：拉取官方 [daeuniverse/openwrt-packages](https://github.com/daeuniverse/openwrt-packages) 的 `honk`、`luci-app-honk`、`luci-lib-daeuniverse`、`vmlinux-btf-builtin`，并用 `ax1800/patches/honk-prebuilt.Makefile` 打包官方静态 `honk-core-v0.1.0-beta.7-aarch64-unknown-linux-musl-full.tar.gz`（免装 Rust nightly 与 `bpf-linker`）。
- **内核与模块依赖**：`kernel-dae.config` 已启用 `DEBUG_INFO_BTF`、`XDP_SOCKETS`、`KPROBES`、`BPF_EVENTS`、`FUNCTION_TRACER`、`DYNAMIC_FTRACE`；`packages.config` 已显式 `=y` 锁定 `kmod-veth`、`kmod-sched-core`、`kmod-sched-bpf`、`kmod-nft-queue`、`kmod-nfnetlink-queue`、`v2ray-geoip`、`v2ray-geosite`。
- **启用方法**：默认开机不自启。刷机后在 LuCI **honk** 页面编辑 `/etc/honk/config.dae`（可开启内嵌 doona 面板或 Clash API）再勾选启用。切勿与 `OpenClash` 同时启用。

### 3.3 Tailscale（替代 WireGuard）

- 仅内置 ImmortalWrt 官方 `tailscale`（零第三方 LuCI 依赖），`99-ax1800-tailscale` 已自动配好 `tailscale0` 接口与防火墙。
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
python3 verify-firmware.py *-squashfs-sysupgrade.bin
```

将同一版本的镜像、校验脚本和清单放在同一目录，确认镜像本身显示 `OK`。`verify-firmware.py` 从文件末尾校验 `FWx0` 块、CRC-32、JSON、机型、平台和布局标记；支持结尾的签名块（仅检查结构与 CRC，不做公钥验签）。可用 `--expect <sha256>` 加验指定摘要，或用 `--json` 逐文件输出。只有其他无元数据格式才用 `--sha-only --expect <sha256>`。校验不通过的镜像必须重新下载，严禁 `sysupgrade -F`。新版 sysupgrade 会同时核对 GPT 实际容量和内核/rootfs 边界。旧版固件没有布局标记，会被安全拒绝；先在 U-Boot 用与已确认 GPT 匹配的新版 factory 固件升级，再使用 sysupgrade。

### 5.2 运行时软件源

固件固定使用 `apk-repo/builds/<本次标签>/{target,kmods}/packages.adb`。发布前校验索引签名，并核对所有 kmod 依赖和固件 manifest 的完整内核 ABI。保留历史目录和旧版根路径，仍有设备使用的版本不能清理。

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
| [EmptyGhost/LibWrt-JDC-RE-SS-01-CI](https://github.com/EmptyGhost/LibWrt-JDC-RE-SS-01-CI) | `HiGarfield/cachewrtbuild` 缓存 |
| [cookorz1/ax1800pro-cookwrt](https://github.com/cookorz1/ax1800pro-cookwrt) | `feeds.lock.json` 可复现构建思路 |
| [ZqinKing/wrt_release](https://github.com/ZqinKing/wrt_release) | 1GB 内存画像三件套、SKB 回收器、NSS Mesh/组播卸载 |
| [daeuniverse/openwrt-packages](https://github.com/daeuniverse/openwrt-packages) | `honk` / `luci-app-honk` / `vmlinux-btf-builtin` 官方 OpenWrt 包装 |
