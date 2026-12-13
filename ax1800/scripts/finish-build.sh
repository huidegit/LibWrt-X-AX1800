#!/bin/sh
# CI 与本地共用。所有检查完成后才生成可发布的快照。
set -eu
T=bin/targets/qualcommax/ipq60xx
KS=$(sed -n '3p' bin/ax1800-build)
HONK='honk luci-app-honk vmlinux-btf-builtin'
case "$KS" in
	12288) HONK_PKGS=$HONK ;;
	6144) HONK_PKGS='' ;;
	*) echo '[x] 未知布局' >&2; exit 1 ;;
esac
python3 ax1800/scripts/check-images.py

# ---------- 内核配置自检：SKB 回收器是否真的编进内核 ----------
KC=$(ls build_dir/target-*/linux-*/linux-*/.config 2>/dev/null | head -1)
if [ -n "$KC" ]; then
	if grep -q '^CONFIG_SKB_RECYCLER=y' "$KC"; then
		echo "[+] 内核 SKB_RECYCLER=y（$(basename "$(dirname "$KC")")）"
	else
		echo "[w] 内核 SKB_RECYCLER 未启用（$KC）——性能优化项，非致命" >&2
	fi
else
	echo "[w] 没找到内核 .config，跳过 SKB 检查"
fi

# ---------- 内核配置自检：honk 硬性要求（12288 模式）----------
# 在编译期拦住「刷进去才发现 honk 起不来」的内核。
if [ -n "$KC" ] && [ -n "$HONK_PKGS" ]; then
	miss=""
	for k in DEBUG_INFO_BTF BPF_SYSCALL BPF_JIT CGROUP_BPF NET_NS; do
		grep -q "^CONFIG_$k=y" "$KC" || miss="$miss $k"
	done
	[ -z "$miss" ] || { echo "[x] 内核缺 honk 必需项：$miss" >&2; exit 1; }
	for k in NET_CLS_ACT NET_XGRESS; do
		grep -q "^CONFIG_$k=y" "$KC" \
			|| echo "[w] 内核 CONFIG_$k 未 =y，honk 的 TC/TCX 挂载可能失败" >&2
	done
	echo "[+] 内核满足 honk 要求（BTF / BPF / CGROUP_BPF / NET_NS）"
fi

set -- "$T"/*jdcloud_re-ss-01.manifest
[ "$#" -eq 1 ] && [ -s "$1" ] || { echo '[x] 包清单缺失或不唯一' >&2; exit 1; }
man=$1
if [ "$KS" = 6144 ]; then
	for p in $HONK; do
		if grep -q "^$p " "$man"; then
			echo "[x] 6M 固件不应包含 $p" >&2
			exit 1
		fi
	done
fi
for p in luci-theme-argon luci-app-store luci-app-openclash luci-app-usteer \
         $HONK_PKGS tailscale luci-ssl \
         luci-app-autoreboot luci-app-samba4 luci-app-diskman \
         kmod-nft-fullcone kmod-veth kmod-sched-bpf kmod-nft-queue kmod-nfnetlink-queue \
         kmod-usb-storage kmod-fs-ntfs3 \
         kmod-qca-nss-drv kmod-qca-nss-ecm ipq-wifi-jdcloud_re-ss-01 kmod-ath11k; do
	grep -q "^$p " "$man" || { echo "[x] 固件里没有 $p" >&2; exit 1; }
done
echo "[+] 关键包与 ${KS}k 布局一致"

# ---------- SQM 断言（真机 2026-11-08 发现的静默降级）----------
# 普通版 sqm-scripts 在装而 NSS 版 sqm-scripts-nss 不在 = nss_packages/sqm_scripts_nss
# feed 缺 kmod-qca-nss-drv-qdisc（生态结构性缺口，sqm-scripts-nss 被降级成 =m 不安装），
# NSS 硬件 SQM 不可用。默认红构建逼人工确认；ALLOW_SQM_MISSING=1 显式放行。
if grep -q "^sqm-scripts " "$man" && ! grep -q "^sqm-scripts-nss " "$man"; then
	if [ "${ALLOW_SQM_MISSING:-0}" != "1" ]; then
		echo "[x] 固件装了普通 sqm-scripts 但没有 sqm-scripts-nss" >&2
		echo "    根因：laipeng668 feed 缺 kmod-qca-nss-drv-qdisc（qdisc kmod 生态缺口）" >&2
		echo "    软件版 SQM 会把流量拉出 NSS 快路径。如接受此代价：ALLOW_SQM_MISSING=1 重跑" >&2
		exit 1
	fi
	echo "[w] SQM NSS 版缺失，已按 ALLOW_SQM_MISSING=1 放行（软件 SQM 会脱离 NSS 快路径）"
fi

# 只从本次编译结果打包；不从另一个构建目录复用索引。
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
[ -d "$T/packages" ] || { echo "[x] $T/packages 不存在；$T 下实际有：$(ls -1 "$T" 2>/dev/null | tr '\n' ' ')" >&2; exit 1; }

OUT="$PWD/bin/ax1800-release/apk"
rm -rf "$PWD/bin/ax1800-release"
mkdir -p "$OUT/target" "$OUT/kmods"
# 增量构建目录可能含有多个 kernel 版本，只取实际装进镜像的那个。
abi=$(awk '$1 == "kernel" {print $3}' "$man")
[ -n "$abi" ] || { echo '[x] manifest 缺少 kernel ABI' >&2; exit 1; }
cp "$T/packages/kernel-$abi.apk" "$OUT/target/"
for f in "$T"/packages/kmod-*.apk;  do [ -e "$f" ] && cp -f "$f" "$OUT/kmods/";  done
nk=$(find "$OUT/kmods" -maxdepth 1 -name '*.apk' | wc -l)
echo "kmods: $nk 个，kernel: $abi"
[ "$nk" -gt 100 ] || { echo "[x] kmods 只有 $nk 个，明显不对" >&2; exit 1; }

APK="$PWD/staging_dir/host/bin/apk"
[ -x "$APK" ] || { echo "[x] 找不到 staging_dir/host/bin/apk" >&2; exit 1; }
KEY=$PWD/private-key.pem
[ -f "$KEY" ] || { echo "[x] private-key.pem 不存在" >&2; exit 1; }
cp -f public-key.pem "$OUT/"
echo "[+] 公钥已随源一起发布"

# ---- 额外包：镜像里装了、但官方/iStore 源都没有的自编包 ----
OFF=https://downloads.immortalwrt.org/releases/25.12-SNAPSHOT
APKG=aarch64_cortex-a53
mkdir -p "$WORK/known-idx"
i=0
for u in "$OFF/packages/$APKG/base" "$OFF/packages/$APKG/luci" \
         "$OFF/packages/$APKG/packages" "$OFF/packages/$APKG/routing" \
         "$OFF/packages/$APKG/telephony" \
         "$OFF/targets/qualcommax/ipq60xx/packages" \
         https://istore.istoreos.com/repo-apk/all/nas_luci \
         https://istore.istoreos.com/repo-apk/all/store \
         https://istore.istoreos.com/repo-apk/all/meta \
         https://istore.istoreos.com/repo-apk/all/compat \
         https://istore.istoreos.com/repo-apk/aarch64_generic/nas; do
	i=$((i+1))
	curl -fsSL --retry 3 --max-time 90 "$u/packages.adb" -o "$WORK/known-idx/$i.adb" \
		|| echo "[w] 索引没下到：$u"
done
: > "$WORK/known-names"
for f in "$WORK/known-idx"/*.adb; do
	[ -e "$f" ] || continue
	"$APK" --allow-untrusted adbdump --format json "$f" 2>/dev/null \
		| grep -o '"name": *"[^"]*"' | sed 's/.*"\([^"]*\)"$/\1/' >> "$WORK/known-names" || true
done
sort -u -o "$WORK/known-names" "$WORK/known-names"
kn=$(wc -l < "$WORK/known-names")
echo "官方/iStore 已知包名 $kn 个"
[ "$kn" -gt 5000 ] || { echo "[x] 已知包名只有 $kn 个，索引没下全" >&2; exit 1; }

ne=0
while read -r n separator version; do
	case "$n" in kmod-*|kernel*) continue ;; esac
	if grep -qxF "$n" "$WORK/known-names"; then continue; fi
	[ "$separator" = '-' ] && [ -n "$version" ] || { echo "[x] manifest 行无效：$n" >&2; exit 1; }
	for f in bin/packages/"$APKG"/*/"$n-$version.apk" "$T/packages/$n-$version.apk"; do
		[ -e "$f" ] || continue
		cp -f "$f" "$OUT/target/"
		echo "  + 额外包 $n $version"
		ne=$((ne+1))
		break
	done
done < "$man"
echo "额外包 $ne 个"
[ "$ne" -ge 1 ] || echo "[w] 没找到额外包，nss-firmware 那几个应该在里面"

for d in target kmods; do
	( cd "$OUT/$d"
	  n=$(find . -maxdepth 1 -name '*.apk' | wc -l)
	  [ "$n" -gt 0 ] || { echo "[x] $d 目录没有 .apk" >&2; exit 1; }
	  "$APK" mkndx --root . --keys-dir . --allow-untrusted --output packages.adb ./*.apk
	  before=$(stat -c%s packages.adb)
	  # apk 3.0.5 的 mkndx 没有 --sign；签名要 adbsign 写进 packages.adb 本身
	  "$APK" --sign-key "$KEY" --keys-dir "$OUT" --allow-untrusted adbsign --reset-signatures packages.adb
	  after=$(stat -c%s packages.adb)
	  [ "$after" -gt "$before" ] || { echo "[x] $d 的索引没签上（$before -> $after 字节）" >&2; exit 1; }
	  echo "[+] $d: $n 个包，$(du -sh . | cut -f1)，索引 $after 字节"
	)
done

# 用固件对应的公钥重读两份已签名索引，逐个比对 kmod 依赖的内核 ABI。
for d in target kmods; do
	"$APK" --keys-dir "$OUT" verify "$OUT/$d/packages.adb"
	"$APK" --keys-dir "$OUT" adbdump --format json "$OUT/$d/packages.adb" > "$WORK/$d.json"
done
python3 -B ax1800/scripts/package-release.py "$WORK" "$man"
