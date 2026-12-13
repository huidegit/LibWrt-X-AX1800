#!/bin/sh
# Windows Git Bash 默认从 WSL 读取；Linux / CI 可显式传入构建目录。
set -eu
root=${1:-//wsl.localhost/Ubuntu-22.04/root/LibWrt}
script=$(dirname "$0")/publish.py
case "$(uname -s)" in
	MINGW*|MSYS*|CYGWIN*)
		exec python -B -X utf8 "$(cygpath -w "$script")" "$(cygpath -w "$root")" ;;
	*) exec python3 -B "$script" "$root" ;;
esac
