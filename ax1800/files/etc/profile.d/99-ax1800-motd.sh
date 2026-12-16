# 交互式终端登录时在 /etc/banner 下方补充一行实时状态（不影响非交互会话）
[ -t 1 ] || return 0
(
	kver=$(uname -r 2>/dev/null)
	temp=""
	for z in /sys/class/thermal/thermal_zone*/temp; do
		[ -r "$z" ] || continue
		t=$(cat "$z" 2>/dev/null)
		case "$t" in ''|*[!0-9]*) continue ;; esac
		temp=$(awk -v v="$t" 'BEGIN{printf "%.0f°C", v/1000}')
		break
	done
	mem=$(awk '/^MemTotal:/{t=$2} /^MemAvailable:/{a=$2} END{if(t>0) printf "%d/%dM", (t-a)/1024, t/1024}' /proc/meminfo 2>/dev/null)
	nss="NSS"
	[ -d /sys/module/qca_nss_drv ] || nss="NO-NSS"
	info="AX1800 Pro · ${nss}${kver:+ · Linux $kver}${temp:+ · $temp}${mem:+ · $mem}"
	printf '\033[36m      |_|\033[0m  \033[90m%s\033[0m\n\n' "$info"
)
