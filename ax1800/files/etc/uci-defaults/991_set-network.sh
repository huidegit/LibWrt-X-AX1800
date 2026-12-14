#!/bin/sh
# 99-ax1800 已处理首启网络。覆盖 qualcommax 的同名脚本，防止它在存在
# ULA 前缀时删除该前缀、改写 RA/DHCPv6 并将用户的 LAN 前缀重置为 /64。
exit 0
