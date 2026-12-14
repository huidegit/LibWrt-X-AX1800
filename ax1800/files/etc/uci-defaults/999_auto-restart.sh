#!/bin/sh
# 覆盖 qualcommax 的提前重启。boot 已在全部 uci-defaults 完成后调用 reload_config，
# network、odhcpd 和 rpcd 随后由各自的启动脚本按顺序启动。
exit 0
