# /lib/upgrade/*.sh 按文件名加载，当前 ipq60xx 的 platform_check_image 为空。
# 仅本机型覆盖该空函数。validate_firmware_image 对 74 标记为不可强制写入。
[ "$(board_name)" = 'jdcloud,re-ss-01' ] || return 0

ax1800_part_sectors() {
	local part sectors
	part=$(find_mmc_part "$1") || return 1
	[ -n "$part" ] || return 1
	read -r sectors < "/sys/class/block/${part##*/}/size" || return 1
	case "$sectors" in ''|*[!0-9]*|0) return 1 ;; esac
	echo "$sectors"
}

ax1800_check_upgrade() {
	local meta layout hlos root listing
	meta=$(fwtool -q -i - "$1") || { echo 'AX1800 固件元数据或 CRC 无效'; return 1; }
	layout=$(jsonfilter -s "$meta" -e '@.ax1800_kernel_kib')
	case "$layout" in
		6144|12288) ;;
		*) echo '缺少有效的 6M/12M 布局标记，请选用带分区标记的 AX1800 升级包'; return 1 ;;
	esac
	hlos=$(ax1800_part_sectors '0:HLOS') && root=$(ax1800_part_sectors rootfs) || {
		echo '无法读取 0:HLOS 或 rootfs 分区容量，已停止升级'; return 1
	}
	if [ "$hlos" != "$((layout * 2))" ]; then
		echo "0:HLOS 实际为 $((hlos / 2)) KiB，固件需要 $layout KiB，已停止升级"
		return 1
	fi
	# 使用与 emmc_upgrade_tar 相同的 tar 解析器，不解包到内存盘。
	listing=$(tar -tvf "$1" 2>/dev/null) || { echo '请使用 sysupgrade.bin 升级包'; return 1; }
	printf '%s\n' "$listing" | awk -v kmax="$hlos" -v rmax="$root" '
		BEGIN { dir="sysupgrade-jdcloud_re-ss-01/" }
		NF < 3 { bad=1; next }
		NF >= 6 { name=$NF; size=$(NF-3) }
		NF == 3 { name=$NF; size=$2 }
		NF > 3 && NF < 6 { bad=1; next }
		name == dir && $1 ~ /^d/ { dirs++; next }
		$1 !~ /^-/ || size !~ /^[0-9]+$/ || size == 0 { bad=1; next }
		name == dir "CONTROL" { control++; next }
		name == dir "kernel" { kernels++; ksize=size; next }
		name == dir "root" { roots++; rsize=size; next }
		{ bad=1 }
		END {
			if (bad || dirs!=1 || control!=1 || kernels!=1 || roots!=1) {
				print "AX1800 升级包结构不符，请选择本机型的 sysupgrade.bin"; exit 1
			}
			if (ksize > kmax*512) { print "内核超过 0:HLOS 容量"; exit 1 }
			if (rsize > rmax*512) { print "根文件系统超过 rootfs 容量"; exit 1 }
		}'
}

platform_check_image() {
	ax1800_check_upgrade "$1" || return 74
}
