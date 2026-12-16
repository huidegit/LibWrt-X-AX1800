# LibWrt X AX1800

这是基于 [LiBwrt/LibWrt `25.12-nss`](https://github.com/LiBwrt/LibWrt/tree/25.12-nss) 维护的京东云亚瑟 AX1800 Pro 定制固件工程。目标设备为 `jdcloud,re-ss-01`，平台为 `qualcommax/ipq60xx`。设备适配、构建、镜像检查和发布逻辑集中在 `ax1800/`。

## 设备与固件布局

| 项目 | 说明 |
|---|---|
| SoC | Qualcomm IPQ6000 / IPQ6018 系列，4 核 Cortex-A53 |
| 内存 | 此适配针对 1 GiB 硬件改版；不同硬件版请先核对 CDT 与内存容量 |
| 无线 | ath11k 双频，启用 NSS 相关支持 |
| 软件包管理 | APK；内核模块必须匹配固件的 kernel ABI |
| 6M 固件 | 6144 KiB 内核分区；不包含 honk |
| 12M 固件 | 12288 KiB 内核分区；包含 honk 所需的 BTF/BPF 配置 |

**6M 和 12M 固件不可互刷。** 刷写前必须确认设备 GPT、U-Boot 和固件布局相互匹配。新固件的升级检查会核对固件标记、`0:HLOS`/`rootfs` 容量及 sysupgrade 包内容；它不能替代首次刷机前的硬件确认。完整分区资料见[设备与分区记录](ax1800/device-partitions.md)。

## 主要功能

- NSS 网络加速、ath11k 无线及设备专用软件包。
- OpenClash；12M 布局额外包含 honk。两类透明代理不要同时接管流量。
- 双频无线首启配置、延迟 radio 重试，并保留已有的自定义无线设置。
- 默认主机名 `OpenWrt`、默认 Wi-Fi 名称 `CLI`，每台设备独立生成 32 位随机无线密码，并在保留配置升级时继续使用。
- 内置 WireGuard（`luci-proto-wireguard`、`wireguard-tools`、`kmod-wireguard`），可在 LuCI「网络 → 接口」直接配置。
- 内置 iStore、原生软件包管理（`luci-app-package-manager`）与轻量网页文件管理器（`luci-app-filemanager`）。
- 固件元数据、镜像内容、内核 ABI 和 APK 模块索引校验。
- `ax1800-status` 只读设备诊断命令，以及带实时状态行的极简 `OpenWrt` 终端登录画面。

## 本地构建

在 WSL2 Ubuntu 22.04 的源码树根目录运行。首次构建需要稳定网络、足够内存和磁盘空间；建议给构建环境预留约 60 GiB 磁盘。

```bash
git clone --filter=blob:none --single-branch -b 25.12-nss \
  https://github.com/huidegit/LibWrt-X-AX1800.git LibWrt-X-AX1800
cd LibWrt-X-AX1800

IFS= read -rsp '请输入固件初始 root 密码 ' ROOT_PASSWORD
printf '\n'
export ROOT_PASSWORD
sh ax1800/scripts/local-build.sh 12288  # 12M，包含 honk
# 或：sh ax1800/scripts/local-build.sh 6144  # 6M，不含 honk
unset ROOT_PASSWORD
```

脚本会锁定 feeds 提交、生成本轮构建标记、编译两种镜像所需内容并检查镜像。私有 APK 签名密钥应放在仓库根目录 `private-key.pem`，或通过 `APK_SIGNING_KEY_FILE` 指定；缺少密钥时本地脚本会生成临时密钥，后续设备更新将无法信任使用其他密钥签名的软件源。构建必须设置非空、单行的 `ROOT_PASSWORD`；脚本只把 SHA-512 crypt 哈希注入固件，不保存或打印明文。同一镜像的设备共用初始 root 密码；请为发布设置专用密码，并在首次登录后修改。GitHub Actions 构建需配置同名 Secret。

本地构建产物位于 `bin/ax1800-release/`。GitHub Actions 默认分支推送构建通过后会自动发布 Release 和 APK 源；本地构建用于生成并检查产物。正式发布行为见[构建、刷写与运维手册](ax1800/README.md)。

## GitHub Actions

- Pull request：运行快速检查，不编译固件。
- `25.12-nss` 上的适配代码变更：默认运行 12M 构建，校验通过后自动发布 Release 与 APK 源。
- 手动运行 **Build AX1800**：可选择 `6144`、`12288` 或并行验证 `both`；单一布局可勾选 `publish`。正式发布要求配置稳定、长期复用的 `APK_SIGNING_KEY` Secret。
- 纯 Markdown 文档修改不会触发固件构建。

上游同步工作流仅支持手动触发；定时同步仍关闭。进入默认分支的适配代码变更会按上述规则自动触发构建与发布。

## 刷写前检查

1. 对照设备现有 GPT 与 U-Boot 选择相同布局的固件。
2. 将 Release 中的镜像、`sha256sums` 和 `verify-firmware.py` 放在同一目录。
3. 检查文件摘要和固件元数据：

   ```sh
   sha256sum -c sha256sums --ignore-missing
   python3 verify-firmware.py <factory或sysupgrade镜像>
   ```

4. 首次刷机或切换 6M/12M 布局时，按设备档案中的 U-Boot 流程操作；只有同布局的常规升级才使用 sysupgrade。

校验失败时不要刷写，也不要使用 `sysupgrade -F`。更详细的无线、WireGuard、honk、APK 和排障说明见[运维手册](ax1800/README.md)。

## 文档

- [构建、刷写与运维手册](ax1800/README.md)
- [设备硬件与分区记录](ax1800/device-partitions.md)
- [同型号配置对比与默认值建议](ax1800/config-comparison.md)
- [插件清单与资源注意事项](ax1800/plugin-catalog.md)
- [English overview](README-en.md)

## 许可与上游

本项目基于 LibWrt 与 OpenWrt 生态构建。上游及各 feeds、插件遵循各自的许可证；使用或再发布前请查看相应源码与许可证文件。
