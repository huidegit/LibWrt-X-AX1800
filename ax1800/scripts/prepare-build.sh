#!/bin/sh
# 两种构建入口在生成镜像前调用一次。构建标识也决定固件内置的源路径。
set -eu
case "$1" in
	6144) layout=6M ;;
	12288) layout=12M ;;
	*) echo '内核分区只支持 6144 或 12288' >&2; exit 1 ;;
esac

source_sha=$(git rev-parse HEAD)
[ "$source_sha" = "${GITHUB_SHA:-$source_sha}" ] || { echo '工作树与触发提交不一致' >&2; exit 1; }
# 旧版文档用 --depth 1 克隆。只有补齐提交历史，merge-base 才能证明已合入的范围。
if [ "$(git rev-parse --is-shallow-repository)" = true ]; then
	git fetch --unshallow --filter=blob:none --no-tags origin 25.12-nss
fi
git fetch --filter=blob:none --no-tags https://github.com/LiBwrt/LibWrt.git refs/heads/25.12-nss
upstream=$(git merge-base "$source_sha" FETCH_HEAD)
if [ -n "${GITHUB_RUN_ID:-}" ]; then
	build="ci-${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}"
else
	build="local-$(date +%H%M%S)-$(openssl rand -hex 4)"
fi
tag="ax1800-${layout}-$(date +%Y%m%d)-$build"
repo="https://raw.githubusercontent.com/huidegit/LibWrt-X-AX1800/apk-repo/builds/$tag"
mkdir -p bin files/etc/apk/repositories.d
printf '%s\n' "$repo/target/packages.adb" "$repo/kmods/packages.adb" > files/etc/apk/repositories.d/00-ax1800.list
if [ "${AX1800_VERIFY_ONLY:-0}" = 1 ]; then
	# 验证构建没有线上源，保留构建标识但不要让 apk update 访问不存在的地址。
	sed -i 's/^/# /' files/etc/apk/repositories.d/00-ax1800.list
fi
printf '%s\n' "$source_sha" "$upstream" "$1" "$tag" > bin/ax1800-build
echo "[+] $tag：源码 $source_sha，已合入上游 $upstream"

# 两个入口使用同一份生效配置。Kconfig 会自动丢弃当前平台不可用的选项。
make defconfig
for symbol in IPQ_MEM_PROFILE_256 ATH11K_MEM_PROFILE_512M NSS_MEM_PROFILE_MEDIUM \
              NSS_FIRMWARE_VERSION_11_4 ATH11K_NSS_MESH_SUPPORT; do
	grep -Fx "CONFIG_$symbol=y" .config || { echo "[x] defconfig 后 $symbol 未生效" >&2; exit 1; }
done
