# AX1800 Pro 同型号配置对比与默认值建议

本项目面向京东云亚瑟 `jdcloud,re-ss-01`（`qualcommax/ipq60xx`）。NSS 使用 `MEDIUM`，保留 11.4 和 NSS Mesh 配置；SQM 按需开启，ZRAM 默认 256 MiB、LZO。这些选择依据驱动限制和功能需求，并非来自同一台设备上的性能对比。

## 同型号配置对照

下表固定到各仓库的提交 SHA 和配置文件行号。配置片段可能省略上游默认项，所以这里只比较能从链接原文确认的选项。

| 仓库与提交 | RE-SS-01 配置 | 对本项目的参考 |
|---|---|---|
| [cyhongfor/jdcloud-ax1800pro-openwrt · `28f3f79`](https://github.com/cyhongfor/jdcloud-ax1800pro-openwrt/blob/28f3f79fc45d80be6d725c1b0b23f59b5d340a84/configs/jdcloud_re-ss-01.config#L12-L17) | [NSS 11.4 和 MEDIUM](https://github.com/cyhongfor/jdcloud-ax1800pro-openwrt/blob/28f3f79fc45d80be6d725c1b0b23f59b5d340a84/configs/jdcloud_re-ss-01.config#L31-L40)；[ath11k 512M 和 NSS Mesh](https://github.com/cyhongfor/jdcloud-ax1800pro-openwrt/blob/28f3f79fc45d80be6d725c1b0b23f59b5d340a84/configs/jdcloud_re-ss-01.config#L81-L86) | 同样启用 NSS 无线 Mesh 路径。该配置注释以 512 MB 机型为参考，并提醒先核对硬件。 |
| [jerome3389-a11y/jdcloud-ipq6018-nss · `f979631`](https://github.com/jerome3389-a11y/jdcloud-ipq6018-nss/blob/f97963141509d6d5fa33b032e4bb89c504617d4d/configs/re-ss-01.config#L11-L24) | [NSS 12.5，MEDIUM 沿用上游默认](https://github.com/jerome3389-a11y/jdcloud-ipq6018-nss/blob/f97963141509d6d5fa33b032e4bb89c504617d4d/configs/re-ss-01.config#L26-L35)；[ZRAM 默认使用 LZ4](https://github.com/jerome3389-a11y/jdcloud-ipq6018-nss/blob/f97963141509d6d5fa33b032e4bb89c504617d4d/configs/re-ss-01.config#L86-L91)；[包含 NSS SQM 且默认关闭 SQM](https://github.com/jerome3389-a11y/jdcloud-ipq6018-nss/blob/f97963141509d6d5fa33b032e4bb89c504617d4d/configs/re-ss-01.config#L182-L190) | SQM 按需启用的做法可供参考。该仓库的 [README](https://github.com/jerome3389-a11y/jdcloud-ipq6018-nss/blob/f97963141509d6d5fa33b032e4bb89c504617d4d/README.md#L9-L17) 标明其版本只做过构建验证，不能据此推断真机效果。 |
| [alphameow/openwrt-jdc-re-ss-01 · `d3657bb`](https://github.com/alphameow/openwrt-jdc-re-ss-01/blob/d3657bb058584aca4f305a9d63466633e4756832/openwrt-v25.12.6-jdcloud-re-ss-01.config#L73-L78) | 配置中未选择 [zram-swap](https://github.com/alphameow/openwrt-jdc-re-ss-01/blob/d3657bb058584aca4f305a9d63466633e4756832/openwrt-v25.12.6-jdcloud-re-ss-01.config#L1760)、[kmod-zram](https://github.com/alphameow/openwrt-jdc-re-ss-01/blob/d3657bb058584aca4f305a9d63466633e4756832/openwrt-v25.12.6-jdcloud-re-ss-01.config#L2993) 和 [luci-app-sqm](https://github.com/alphameow/openwrt-jdc-re-ss-01/blob/d3657bb058584aca4f305a9d63466633e4756832/openwrt-v25.12.6-jdcloud-re-ss-01.config#L5077) | 精简配置可作为软件包取舍的参照。单看包清单无法判断在本项目实际服务负载下是否适合移除 ZRAM。 |

## 本项目的档位与选择理由

设备档案记录了一台 **1 GiB 硬改样机**，但这不意味着所有内存相关选项都应设为 1 GiB。IPQ 保留内存画像、ath11k 无线画像和 NSS 画像分别受不同 Kconfig 约束。[本项目选项](config/kernel-nss.config)与锁定上游源码的含义如下：

| 选项 | 本项目设置 | 依据 |
|---|---|---|
| IPQ SoC 保留内存 | `IPQ_MEM_PROFILE_256` | [LibWrt Kconfig](https://github.com/LiBwrt/LibWrt/blob/66866639e6e5a549563960afb176366c8ecd474f/config/Config-ipq.in#L6-L26) 将其用于设备树保留内存配置，选项数值不能当作整机 DRAM 容量。 |
| ath11k NSS 内存画像 | `ATH11K_MEM_PROFILE_512M` | [上游 ath.mk](https://github.com/LiBwrt/LibWrt/blob/66866639e6e5a549563960afb176366c8ecd474f/package/kernel/mac80211/ath.mk#L400-L423) 中，`ATH11K_NSS_SUPPORT` 会选择 `512M` 档；Mesh 支持还依赖该 NSS 支持。 |
| NSS 驱动内存画像 | `NSS_MEM_PROFILE_MEDIUM` | 锁定版本的 [`qca-nss-drv/Config.in`](https://github.com/laipeng668/nss-packages/blob/f9cb6823d1f182990a3bf508af0999ce3f241305/qca-nss-drv/Config.in#L6-L28) 只对 IPQ807x 开放 `HIGH`；IPQ60xx 默认 `MEDIUM`。因此，1 GiB 硬改样机也不能直接按总内存改选 `HIGH`。 |
| NSS 固件和 Mesh | 11.4，开启 NSS Mesh 相关支持 | 锁定版本的 [NSS 固件选项](https://github.com/laipeng668/nss-packages/blob/f9cb6823d1f182990a3bf508af0999ce3f241305/firmware/nss-firmware/Makefile#L74-L97) 明确 11.4 支持 802.11s Mesh，而 12.1、12.2 和 12.5 不支持。上游 ath11k Mesh 选项会选择 11.4，见[对应 Kconfig](https://github.com/LiBwrt/LibWrt/blob/66866639e6e5a549563960afb176366c8ecd474f/package/kernel/mac80211/ath.mk#L409-L414)。 |

设备实际可用内存仍取决于硬件改版和 CDT。刷写前核对设备身份和布局；运行后记录 `/proc/meminfo`、`MemAvailable`、内存压力及 NSS/无线日志。未经对应硬件验证，不要把某台样机的设备树或画像直接套到其他 RE-SS-01。

## 运行时默认值与后续建议

下表中的首启数值和服务开关以 [`config/defaults.json`](config/defaults.json) 为准；构建表单可以覆盖主机名、LAN 地址和 SSID 前缀。随机无线凭据的生成与报告方式见 [`ax1800-wifi`](files/usr/libexec/ax1800-wifi)。

| 类别 | 当前默认值 | 建议 |
|---|---|---|
| 网络 | 主机名 `OpenWrt`，LAN `192.168.1.1`，WAN DHCP，IPv6 开启，DHCP 租期 24 小时，DNS 缓存 8000 项 | 接入现有网络前核对 LAN 地址，避免和主路由网段冲突。IPv6 可用性由上游运营商和前缀委派决定。 |
| ZRAM 与日志 | 256 MiB、LZO；系统日志 256 KiB | 先记录内存压力、压缩交换量、CPU 时间和 OOM 日志，再评估容量或算法。公开配置采用不同方案，但没有同机负载数据支持替换。 |
| SQM 和卸载 | SQM 默认关闭（`defaults.json`）；首启的软件 flow offloading 关闭（见 [`99-ax1800`](files/etc/uci-defaults/99-ax1800)） | 如需流量整形，先确认本固件的 NSS qdisc 与相关模块齐全，再分别测延迟、吞吐和 CPU；不要用单项测速推断所有网络负载。 |
| Wi-Fi | 双频共享默认 SSID `CLI` 与逐机生成的 32 位随机密钥；2.4 GHz 使用 HE20、5 GHz 使用 HE80；信道为候选列表 | 首次使用应通过有线或其他已授权管理方式读取 `/root/ax1800-wifi.txt` 获取设备无线密码。信道可用性受法规域、校准数据、无线环境及客户端影响。 |
| 服务 | OpenClash、honk、Samba、UPnP、SQM 默认关闭；WireGuard 按需在「网络 → 接口」添加 | 仅在完成服务配置并确认其流量路径或安全边界后启用；同类型透明代理不要在未验证规则时并行启动。 |
| 管理界面 | HTTPS 重定向开启 | 先核对设备地址及证书，再从管理设备接受自签证书警告。 |

建议在同一台设备、同一链路和相同负载下，每次只更改一个变量；至少记录吞吐、延迟、CPU、温度、可用内存、无线断连和内核/OOM 日志。没有实测前，默认值建议是可复核的配置选择，不代表性能保证。
