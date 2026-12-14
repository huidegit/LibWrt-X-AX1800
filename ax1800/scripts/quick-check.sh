#!/bin/sh
# 独立于交叉工具链，PR 和本地都可从仓库根目录运行。
set -eu
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
for script in ax1800/scripts/*.sh ax1800/files/etc/uci-defaults/* ax1800/files/etc/rc.local \
              ax1800/files/etc/hotplug.d/*/* ax1800/files/lib/upgrade/*.sh ax1800/files/usr/libexec/* ax1800/files/usr/sbin/*; do
	sh -n "$script"
done

python3 -B ax1800/scripts/prepare-defaults.py --check

if [ -z "${FWTOOL:-}" ]; then
	rule=package/system/fwtool/Makefile
	date=$(sed -n 's/^PKG_SOURCE_DATE:=//p' "$rule")
	sha=$(sed -n 's/^PKG_SOURCE_VERSION:=//p' "$rule" | cut -c1-8)
	digest=$(sed -n 's/^PKG_MIRROR_HASH:=//p' "$rule")
	archive_date=$(printf '%s' "$date" | tr '-' '.')
archive="fwtool-$archive_date~$sha.tar.zst"
	dl_dir=${DL_DIR:-dl}
	if [ -f "$dl_dir/$archive" ]; then
		cp "$dl_dir/$archive" "$work/src.tar.zst"
	else
		curl -fsSL --retry 3 --max-time 60 "https://sources.openwrt.org/$archive" -o "$work/src.tar.zst"
	fi
	echo "$digest  $work/src.tar.zst" | sha256sum -c -
	tar -C "$work" --strip-components=1 -xf "$work/src.tar.zst"
	cc -O2 -o "$work/fwtool" "$work/fwtool.c"
	export FWTOOL="$work/fwtool"
fi
python3 -B -m unittest discover -s ax1800/tests
