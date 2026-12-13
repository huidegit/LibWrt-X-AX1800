#!/bin/sh
# 本地一键构建（WSL2 / Ubuntu 22.04，对应 .github/workflows/build.yml 的全部步骤）
#
# 用法：在源码树根目录执行
#   sh ax1800/scripts/local-build.sh [6144|12288]      # 默认 12288
#
# 前置：
#   - 编译依赖已装齐（见 build.yml 的 apt 列表）
#   - apk 签名私钥放在树根 private-key.pem（或用环境变量 APK_SIGNING_KEY_FILE 指路）；
#     没有则现场生成——旧固件将不信任新源，能重刷就没关系
#
# 产物：
#   bin/targets/qualcommax/ipq60xx/*factory.bin / *sysupgrade.bin / *.manifest / sha256sums
#   bin/ax1800-release/   本轮镜像、软件源、说明和完整性清单
#
# 编完后的推送/发布在 Windows 侧做（见脚本结尾打印的命令）。
set -eu

# WSL 默认把 Windows 的 PATH 追加进来（含带空格的 'Program Files\...' 条目），
# rust 安装步骤的 find -execdir 检测到非纯路径会直接拒绝执行。构建期间只用 Linux 原生路径。
export PATH='/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin'

[ -f ax1800/scripts/prepare-build.sh ] || { echo '请在源码树根目录执行' >&2; exit 1; }
# 同一目录的下一轮构建一开始即撤销上次成功标记，异常退出也不能误发布。
exec 9>.ax1800-build.lock
flock -n 9 || { echo '该目录已有构建进行中' >&2; exit 1; }
rm -f .build-exit .build-ready
trap 'echo $? > .build-exit' EXIT
KS="${1:-12288}"
case "$KS" in
	6144|12288) ;;
	*) echo "[x] 内核分区只支持 6144 或 12288（当前 '$KS'）" >&2; exit 1 ;;
esac
# honk 需要内核 BTF，只有 12M 分区装得下；6144 模式整体剔除 honk 系列及对应断言
if [ "$KS" = "12288" ]; then
	HONK_PKGS="honk luci-app-honk vmlinux-btf-builtin"
else
	HONK_PKGS=""
fi
export TZ=Asia/Shanghai
# 本地以 root 运行（WSL 默认），GNU tar 的 configure 会拒绝 root 并要求显式放行；
# CI 是非 root 用户所以从没触发过这条
export FORCE_UNSAFE_CONFIGURE=1

step() { echo; echo "========== [$(date +%H:%M:%S)] $* =========="; }

# ---------- 0. 预检 ----------
# 最佳努力：仅检查当前登录 Windows 用户目录下的 watch-build.bat（避免跨 Users/* 通配符误执行他人脚本）
win_user=$(/mnt/c/Windows/System32/cmd.exe /c "echo %USERNAME%" 2>/dev/null | tr -d '\r\n' || true)
if [ -n "$win_user" ] && [ -f "/mnt/c/Users/$win_user/Music/LibWrt-X-AX1800/watch-build.bat" ]; then
	if bw=$(wslpath -w "/mnt/c/Users/$win_user/Music/LibWrt-X-AX1800/watch-build.bat" 2>/dev/null); then
		(/mnt/c/Windows/System32/cmd.exe /c start "" "$bw" >/dev/null 2>&1 &)
	fi
fi

step "0. 预检"
[ -f Makefile ] && [ -d target/linux ] || { echo "[x] 请在源码树根目录执行" >&2; exit 1; }
case "$PWD" in /mnt/*) echo "[x] 不要在 /mnt/*（Windows 盘）里编译——权限和性能都不行，源码放 WSL ext4" >&2; exit 1 ;; esac
for t in gcc make gawk flex bison rsync unzip curl git python3 openssl perl tar unsquashfs; do
	command -v "$t" >/dev/null || { echo "[x] 缺少工具 $t" >&2; exit 1; }
done
avail=$(df --output=avail -BG . | tail -1 | tr -dc '0-9')
echo "[i] 可用空间 ${avail}G，nproc=$(nproc)"
[ "$avail" -ge 25 ] || { echo "[x] 磁盘不足 25G" >&2; exit 1; }
# 重跑保险：清掉上次可能残留的生成物
rm -f .config feeds.conf
rm -rf files

# ---------- 1. feeds ----------
step "1. 更新 feeds（上游 + 官方 iStore 源 + daeuniverse/honk）"
cp feeds.conf.default feeds.conf
# 上次构建的 sed（剥 PKG_MIRROR_HASH / 改 rust Makefile）会让 git pull 拒绝合并 → 更新前先丢弃 feed 工作区改动。
for d in feeds/*/; do
	[ -d "$d/.git" ] && git -C "$d" checkout -f -- . >/dev/null 2>&1 || true
done
./scripts/feeds update -a \
	|| echo "[w] feeds update 有失败项（通常是上次锁定 SHA 造成的 detached HEAD），继续用 feeds.lock 钉子"

# feeds.lock：把所有 feed 钉到已知良好提交（构建完全可复现）。
# 删除 ax1800/config/feeds.lock.json 即恢复浮动更新。
# 注意：
#   1) scripts/feeds 的 init 路径不支持 ;<sha> 直拼，所以这里 update 后手动 checkout；
#   2) GitHub 只允许按 40 位完整 SHA fetch，短 SHA 会让钉子静默失效（旧版就是这样）；
#   3) checkout 后必须重建 feeds 索引，否则 install 用的还是 update 时 HEAD 的包列表。
if [ -f ax1800/config/feeds.lock.json ]; then
	echo "[i] 应用 feeds.lock 钉子"
	for name in $(python3 -c "import json;print(' '.join(k for k in json.load(open('ax1800/config/feeds.lock.json')) if not k.startswith('_')))"); do
		sha=$(python3 -c "import json;print(json.load(open('ax1800/config/feeds.lock.json'))['$name'])")
		[ ${#sha} -eq 40 ] || { echo "[x] feeds.lock 里 $name 不是 40 位完整 SHA（$sha）" >&2; exit 1; }
		[ -d "feeds/$name/.git" ] || continue
		git -C "feeds/$name" fetch -q --depth 1 origin "$sha" \
			&& git -C "feeds/$name" checkout -q "$sha" \
			|| { echo "[x] $name 钉到 $sha 失败（上游重写历史？更新 feeds.lock.json）" >&2; exit 1; }
		echo "  $name → $(git -C "feeds/$name" rev-parse --short HEAD)"
	done
	./scripts/feeds update -i -a
fi

./scripts/feeds install -a

# nss_packages 的 git 型包从 codelinaro（高通 QSDK 镜像）拉源码，上游会重写历史，
# feed 里锁定的 PKG_MIRROR_HASH 与本地重新生成的归档对不上（2026-11-08 实测
# qca-nss-drv Hash mismatch）。本地生成+本地使用，剥掉这些锁定哈希以信任当前源码。
for m in feeds/nss_packages/*/Makefile; do
	grep -q '^PKG_SOURCE_PROTO:=git' "$m" && sed -i '/^PKG_MIRROR_HASH:=/d' "$m"
done
echo "[+] nss_packages 的锁定哈希已剥离（git 型包）"

# rust 的 LLVM 预编译产物（ci-artifacts.rust-lang.org）有时效，过期即 404。
# 关闭 download-ci-llvm 改为源码编 LLVM，且 x.py 限 4 线程防并行链接打爆 20G 内存导致 WSL 崩溃。
sed -i 's/--set=llvm.download-ci-llvm=true/--set=llvm.download-ci-llvm=false/' \
	feeds/packages/lang/rust/Makefile
sed -i 's/x.py --ci false/x.py -j 4 --ci false/' feeds/packages/lang/rust/Makefile
grep -q 'download-ci-llvm=false' feeds/packages/lang/rust/Makefile \
	&& echo "[+] rust 改为本地编译 LLVM（-j 4）" \
	|| echo "[w] rust Makefile 补丁没打上（上游格式变了？）"

# Go 工具链保险（natserver 同款）：防 feeds 锁定期间个别 Go 包（如 tailscale）要求更高小版本被 GOTOOLCHAIN=local 拒编
GPM=feeds/packages/lang/golang/golang-package.mk
if [ -f "$GPM" ] && grep -q 'GOTOOLCHAIN=local' "$GPM"; then
	sed -i 's/GOTOOLCHAIN=local/GOTOOLCHAIN=auto/g' "$GPM"
	echo "[+] golang-package.mk: GOTOOLCHAIN -> auto"
fi

lock_sha() {
	[ -f ax1800/config/feeds.lock.json ] || { echo ""; return 0; }
	python3 -c "import json,sys;print(json.load(open('ax1800/config/feeds.lock.json')).get(sys.argv[1],''))" "$1"
}

ISTORE_SHA=$(lock_sha istore)
echo 'src-git istore https://github.com/linkease/istore.git' >> feeds.conf
./scripts/feeds update istore
if [ -n "$ISTORE_SHA" ]; then
	git -C feeds/istore fetch -q --depth 1 origin "$ISTORE_SHA"
	git -C feeds/istore checkout -q "$ISTORE_SHA"
	./scripts/feeds update -i istore
fi
./scripts/feeds install -p istore luci-app-store luci-lib-taskd taskd luci-lib-xterm
test -f feeds/istore/luci/luci-app-store/Makefile || { echo "[x] istore feed 内容不对（luci-app-store 缺失）" >&2; exit 1; }

# 主题用 jerrykuku 的 argon 3.x，pin 到固定 commit（master 浮动会打挂构建）
./scripts/feeds uninstall luci-theme-argon luci-app-argon-config || true
rm -rf package/luci-theme-argon package/luci-app-argon-config
git init -q package/luci-theme-argon
git -C package/luci-theme-argon remote add origin https://github.com/jerrykuku/luci-theme-argon.git
ARGON_SHA=$(lock_sha argon)
ARGON_REF="${ARGON_SHA:-HEAD}"
echo "[i] 拉取 argon（${ARGON_REF}）…"
# 代理偶发抖动会让 fetch 报 "could not read Username"（服务端瞬时 401）——重试 3 次
argon_ok=0
for i in 1 2 3; do
	if GIT_TERMINAL_PROMPT=0 git -C package/luci-theme-argon fetch -q --depth 1 \
		origin "$ARGON_REF"; then
		argon_ok=1
		break
	fi
	echo "[w] argon 拉取失败（第 $i 次），重试…"
	sleep 3
done
[ "$argon_ok" = 1 ] || { echo "[x] argon 拉取失败（3 次）" >&2; exit 1; }
git -C package/luci-theme-argon checkout -q FETCH_HEAD
test -f package/luci-theme-argon/Makefile || { echo "[x] argon Makefile 缺失" >&2; exit 1; }
grep -q 'PKG_VERSION:=3' package/luci-theme-argon/Makefile
echo "[+] argon 3.x 已就位（pinned）"

# honk + luci-app-honk + vmlinux-btf-builtin：来自官方 daeuniverse/openwrt-packages（pin 到固定 commit）
# 用 ax1800/patches/honk-prebuilt.Makefile 替换源码编译 Makefile，直接打包官方校验过的
# aarch64-unknown-linux-musl-full 预编译二进制，免装 Rust nightly / bpf-linker 工具链
rm -rf package/daeuniverse
git init -q package/daeuniverse
git -C package/daeuniverse remote add origin https://github.com/daeuniverse/openwrt-packages.git
DAE_SHA=$(lock_sha daeuniverse)
DAE_REF="${DAE_SHA:-main}"
echo "[i] 拉取 daeuniverse/openwrt-packages（${DAE_REF}）…"
dae_ok=0
for i in 1 2 3; do
	if GIT_TERMINAL_PROMPT=0 git -C package/daeuniverse fetch -q --depth 1 \
		origin "$DAE_REF"; then
		dae_ok=1
		break
	fi
	echo "[w] daeuniverse 拉取失败（第 $i 次），重试…"
	sleep 3
done
[ "$dae_ok" = 1 ] || { echo "[x] daeuniverse 拉取失败（3 次）" >&2; exit 1; }
git -C package/daeuniverse checkout -q FETCH_HEAD
# 只保留 honk 相关四个包，移除不需要的 dae / luci-app-dae / vmlinux-btf（外部 BTF 下载包）
rm -rf package/daeuniverse/dae package/daeuniverse/luci-app-dae package/daeuniverse/vmlinux-btf
cp -f ax1800/patches/honk-prebuilt.Makefile package/daeuniverse/honk/Makefile
test -f package/daeuniverse/honk/files/honk.init \
	&& test -f package/daeuniverse/luci-app-honk/Makefile \
	&& test -f package/daeuniverse/vmlinux-btf-builtin/Makefile \
	|| { echo "[x] daeuniverse honk 包不完整" >&2; exit 1; }
echo "[+] honk + luci-app-honk + vmlinux-btf-builtin 已就位（预编译二进制 + 官方包装）"

# ---------- 2. 生成 .config ----------
step "2. 生成 .config"
cat ax1800/config/device.config >> .config
cat ax1800/config/repos.config >> .config
cat ax1800/config/packages.config >> .config
cat ax1800/config/packages-store.config >> .config
cat ax1800/config/kernel-nss.config >> .config
if [ "$KS" != "6144" ]; then
	cat ax1800/config/kernel-dae.config >> .config
else
	echo "[w] 6144 模式：跳过 kernel-dae.config（BTF 内核装不进 6M 分区），并剔除 honk 系列"
	cat ax1800/config/no-honk-6144.config >> .config
fi
cat ax1800/config/apk-repo.config >> .config

sh ax1800/scripts/set-kernel-size.sh "$KS"

# 首启配置作为 rootfs 覆盖层；git 不保留可执行位，显式补上
mkdir -p files
cp -Rf ax1800/files/. files/
chmod +x files/etc/rc.local files/etc/uci-defaults/* files/usr/sbin/ax1800-status
test -f files/etc/uci-defaults/99-ax1800

# CRLF 守卫（natserver 同款）：Windows 来源的 \r 会把 init/uci-defaults 的
# shebang 变成 "#!/bin/sh /etc/rc.common\r"，内核 exec 直接失败、服务全灭。
find files -type f -print0 | xargs -0 -r sed -i 's/\r$//'
if grep -rlU "$(printf '\r')" files/etc 2>/dev/null; then
	echo "[x] files/etc 仍有文件含 CR，固件内脚本将无法执行" >&2
	exit 1
fi
echo "[+] CRLF 守卫通过（files/ 无残留 CR）"

sh ax1800/scripts/prepare-build.sh "$KS"

make defconfig
echo "===== 生效的关键项 ====="
grep -E '^CONFIG_(TARGET_qualcommax_ipq60xx_DEVICE_jdcloud_re-ss-01|PACKAGE_luci-theme-argon|PACKAGE_luci-app-store|PACKAGE_honk|PACKAGE_luci-app-honk|PACKAGE_tailscale|PACKAGE_luci-app-usteer|PACKAGE_kmod-nft-fullcone|KERNEL_DEBUG_INFO_BTF|KERNEL_XDP_SOCKETS|VERSION_REPO)' .config || true
grep -q '^CONFIG_PACKAGE_luci-theme-argon=y$' .config \
	|| { echo "[x] argon 3.x 没被选中" >&2; exit 1; }
for s in $HONK_PKGS tailscale luci-app-openclash luci-ssl \
         kmod-veth kmod-sched-bpf kmod-nft-queue kmod-nfnetlink-queue; do
	grep -q "^CONFIG_PACKAGE_$s=y$" .config \
		|| { echo "[x] $s 没被选中（honk / Tailscale / OpenClash 依赖它）" >&2; exit 1; }
done
if grep -q '^CONFIG_PACKAGE_dnsmasq=y$' .config; then
	echo "[x] dnsmasq 与 dnsmasq-full 同时被选中" >&2; exit 1
fi
grep -q '^CONFIG_PACKAGE_luci-app-store=y$' .config \
	|| { echo "[x] iStore 没被选中（查 feeds/istore 是否正常）" >&2; exit 1; }
nkm=$(grep -c '^CONFIG_PACKAGE_kmod-.*=m$' .config || true)
echo "ALL_KMODS 生效：$nkm 个 kmod 以 =m 参与编译"
[ "$nkm" -gt 800 ] || { echo "[x] ALL_KMODS 没生效（只看到 $nkm 个 kmod=m）" >&2; exit 1; }

# DEFAULT 包降级检查：target 默认包若被 ALL_KMODS 压成 =m（编出不装），
# 依赖它们的 =y 包会连带降级（BUG#2：sqm-scripts-nss 整链消失的真根因）。
# 有任何降级直接红构建——要么显式给该 kmod =y，要么从 target 默认里去掉。
grep -oP '^CONFIG_DEFAULT_\K[a-z0-9.-]+(?==y)' .config | sort > /tmp/def-y.txt
grep -oP '^CONFIG_PACKAGE_\K[a-z0-9.-]+(?==y)' .config | sort > /tmp/pkg-y.txt
# 严重性分层：kmod-* 降级 = 红构建（自编内核的 kmod 运行时装不上，必须根治）；
# 用户空间包降级 = 黄警告（可事后从官方源装，PROVIDES 变体关系也会触发名字比对）
demoted=$(comm -23 /tmp/def-y.txt /tmp/pkg-y.txt)
kd=$(echo "$demoted" | grep '^kmod-' | tr '\n' ' ')
usr=$(echo "$demoted" | grep -v '^kmod-' | tr '\n' ' ')
if [ -n "$kd" ]; then
	echo "[x] 以下 target 默认 KMOD 被降级（=m，NSS 子模块链断）：$kd" >&2
	echo "    修复：给对应 kmod 显式 =y（参照 kernel-dae.config 的 qdisc 案例）" >&2
	exit 1
fi
[ -n "$usr" ] && echo "[w] 用户空间默认包未以 =y 进固件（可运行时安装）：$usr"
echo "[+] DEFAULT 包降级检查通过（kmod 无降级）"

# ---------- 3. 注入 root 密码（SHA-512 哈希，不落明文）----------
step "3. 注入 root 密码哈希"
# 可用环境变量 ROOT_PASSWORD 指定；不给则默认 root（刷机后请自行修改）。
ROOT_PW="${ROOT_PASSWORD:-root}"
ROOT_HASH=$(printf '%s\n' "$ROOT_PW" | openssl passwd -6 -stdin)
case "$ROOT_HASH" in
	'$6$'*) ;;
	*) echo "[x] 生成密码哈希失败（openssl passwd -6）" >&2; exit 1 ;;
esac
	echo "$ROOT_HASH" | python3 -c "
import sys
h = sys.stdin.read().strip()
p = 'files/etc/uci-defaults/99-ax1800'
s = open(p, encoding='utf-8').read()
assert '__ROOT_HASH__' in s, 'missing placeholder'
open(p, 'w', encoding='utf-8').write(s.replace('__ROOT_HASH__', h))
"
if grep -q '__ROOT_HASH__' files/etc/uci-defaults/99-ax1800; then
	echo "[x] 密码哈希注入失败，占位符还在" >&2
	exit 1
fi
if [ "$ROOT_PW" = "root" ]; then
	echo "[w] root 密码 = root（默认值，刷机后请立即修改；可用 ROOT_PASSWORD=xxx 重新构建）"
else
	echo "[+] root 密码已按 ROOT_PASSWORD 注入（仅哈希进固件）"
fi
unset ROOT_PW

# ---------- 4. 签名密钥 ----------
step "4. apk 签名密钥"
KEY="${APK_SIGNING_KEY_FILE:-$PWD/private-key.pem}"
if [ ! -f "$KEY" ] && [ -n "${APK_SIGNING_KEY_FILE:-}" ]; then
	echo "[x] APK_SIGNING_KEY_FILE 指向的文件不存在：$KEY" >&2
	exit 1
fi
if [ ! -f "$KEY" ]; then
	echo "[w] 没找到 private-key.pem，本次构建现场生成密钥；旧固件将不信任新的 apk-repo"
	openssl ecparam -name prime256v1 -genkey -noout -out private-key.pem
	KEY="$PWD/private-key.pem"
fi
chmod 600 "$KEY"
[ "$KEY" = "$PWD/private-key.pem" ] || cp -f "$KEY" private-key.pem
openssl ec -in private-key.pem -pubout > public-key.pem
echo "[+] 使用私钥 private-key.pem（指纹 $(openssl ec -in private-key.pem -pubout 2>/dev/null | openssl sha256 | awk '{print $2}' | cut -c1-16)…）"

# ---------- 5. 预下载 ----------
step "5. 预下载依赖"
make download -j"$(nproc)" || make download -j1
# dl/ 里 <1KB 的是 404 残骸，*.tmp 是中断的半成品，都会导致 md5 校验失败
find dl -type f \( -size -1024c -o -name "*.tmp" \) -delete

# ---------- 6. 编译 ----------
step "6. 编译（IGNORE_ERRORS=m：=m 的冷门 kmod 编不过就跳过，=y 仍硬失败）"
make -j"$(nproc)" IGNORE_ERRORS=m || make -j1 IGNORE_ERRORS=m || make -j1 V=s IGNORE_ERRORS=m

step "7. 校验镜像、生成签名软件源与发布清单"
sh ax1800/scripts/finish-build.sh
step "构建完成"
echo "发布文件：$PWD/bin/ax1800-release/assets"
echo "在 Windows Git Bash 执行：sh ax1800/scripts/publish.sh"
