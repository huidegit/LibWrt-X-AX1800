[中文说明](README.md) | **English**

# LibWrt X AX1800

This repository maintains a device-specific firmware build for the JDCloud AX1800 Pro (`jdcloud,re-ss-01`, `qualcommax/ipq60xx`). It is based on [LiBwrt/LibWrt `25.12-nss`](https://github.com/LiBwrt/LibWrt/tree/25.12-nss). Device configuration, build scripts, image validation, and release tooling live under `ax1800/`.

## Device and layouts

- Qualcomm IPQ6000/IPQ6018 family, four Cortex-A53 cores, ath11k dual-band Wi-Fi, and NSS support.
- This profile targets the 1 GiB hardware revision. Confirm the board revision and memory configuration before flashing a different unit.
- **6 MiB and 12 MiB kernel layouts are not interchangeable.** The 6M image omits honk; the 12M image includes the BTF/BPF support it needs.
- The upgrade hook checks the image layout marker, the device's `0:HLOS` and `rootfs` partition sizes, and the sysupgrade archive contents. It cannot identify every bootloader or GPT mismatch during an initial flash.

## Build

Build from the source-tree root in WSL2 Ubuntu 22.04:

```sh
git clone --filter=blob:none --single-branch -b 25.12-nss \
  https://github.com/huidegit/LibWrt-X-AX1800.git LibWrt-X-AX1800
cd LibWrt-X-AX1800
sh ax1800/scripts/local-build.sh 12288  # 12M, includes honk
# Use 6144 for the 6M layout; honk is omitted there.
```

The script locks feed revisions and validates the generated factory and sysupgrade images. Local artifacts are written to `bin/ax1800-release/`; local builds do not publish a release. A persistent APK signing key is required if devices must keep trusting the same private package repository across releases. Configure `ROOT_PASSWORD` before building; without it, the image uses the project default `root` password, which must be changed immediately after first login.

See the [Chinese build and operations manual](ax1800/README.md) for environment details, upgrades, package sources, and troubleshooting. Hardware layout records are in [device-partitions.md](ax1800/device-partitions.md), and package guidance is in [plugin-catalog.md](ax1800/plugin-catalog.md).

## CI and releases

Pull requests run the quick check. Relevant changes pushed to `25.12-nss` run the default 12M verification build; they do not publish firmware. A maintainer can manually select `6144`, `12288`, or `both` in **Build AX1800**. A formal release requires a single layout, the explicit `publish` option, and a stable `APK_SIGNING_KEY` repository secret. Markdown-only changes do not start a firmware build. Upstream synchronization is manual; scheduled synchronization remains disabled.

## Flashing

Before flashing, confirm the device partition layout and bootloader, verify the checksum manifest, and run `verify-firmware.py` on the image. Use a factory image for initial installation or a controlled layout change; use sysupgrade only for a matching layout. Never bypass a failed check with `sysupgrade -F`.

Upstream code and individual packages retain their own licenses. Review the relevant license files before redistributing a build.
