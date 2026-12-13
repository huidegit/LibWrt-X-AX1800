#!/usr/bin/env python3
"""刷前校验 AX1800 Pro 的 fwtool 元数据、CRC 和可选的 SHA-256。"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import zlib

TRAILER = struct.Struct(">4sIB3sI")
SIGNATURE, INFO = 0, 1


def metadata(data, result):
    # 从 EOF 逆向读取 [元数据][可选签名]。长度含尾部，CRC 覆盖此前的所有字节。
    end = len(data)
    while True:
        off = end - TRAILER.size
        if off < 0:
            raise ValueError("缺少完整 FWx0 尾部")
        magic, stored, kind, padding, length = TRAILER.unpack_from(data, off)
        if magic != b"FWx0" or padding != bytes(3):
            raise ValueError("FWx0 尾部无效，文件可能截断或含多余数据")
        start = end - length
        if start <= 0 or start >= off:
            raise ValueError("fwtool 块长度异常或镜像正文为空")
        calculated = ~zlib.crc32(memoryview(data)[:off]) & 0xFFFFFFFF
        result.update(trailer_offset=off, trailer_type=kind, trailer_len=length,
                      crc_stored=f"0x{stored:08x}", crc_calc=f"0x{calculated:08x}",
                      crc_ok=stored == calculated)
        if stored != calculated:
            raise ValueError("CRC 不匹配")
        if kind == SIGNATURE and end == len(data) and off - start <= 1024:
            # 只检查签名块的边界和 CRC，不做公钥验签。
            end = start
            continue
        if kind != INFO or not 8 < off - start <= 8 + 30 * 1024:
            raise ValueError("fwtool 块类型、顺序或长度异常")
        if data[start:start + 8] != bytes(8):
            raise ValueError("不支持的元数据头")
        meta = json.loads(data[start + 8:off].decode("utf-8"))
        if not isinstance(meta, dict) or not isinstance(meta.get("version"), dict):
            raise ValueError("元数据缺少版本信息")
        devices = meta.get("new_supported_devices", meta.get("supported_devices"))
        version = meta["version"]
        if not isinstance(devices, list) or "jdcloud,re-ss-01" not in devices:
            raise ValueError("元数据不支持 jdcloud,re-ss-01")
        if version.get("board") != "jdcloud_re-ss-01" or version.get("target") != "qualcommax/ipq60xx":
            raise ValueError("元数据的主板或目标平台不匹配")
        if 'ax1800_kernel_kib' in meta and meta['ax1800_kernel_kib'] not in (6144, 12288):
            raise ValueError('未知的 AX1800 分区布局')
        result.update(metadata=meta, payload_size=start)
        return


def verify(path, expect=None, sha_only=False):
    result = {"file": str(path), "ok": False}
    try:
        data = Path(path).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        result.update(size=len(data), sha256=digest)
        if not data:
            raise ValueError("文件为空")
        if expect:
            result["sha256_match"] = digest == expect.lower()
        if not sha_only:
            metadata(data, result)
        if (sha_only or expect) and not result.get("sha256_match"):
            raise ValueError("SHA-256 与期望值不一致")
        result["ok"] = True
    except (OSError, ValueError, RecursionError) as exc:
        result["error"] = str(exc)
    return result


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+")
    parser.add_argument("--json", action="store_true", help="每个文件输出一行 JSON")
    parser.add_argument("--expect", metavar="SHA256", help="期望的 64 位十六进制摘要")
    parser.add_argument("--sha-only", action="store_true", help="仅用于其他格式，须提供 --expect")
    args = parser.parse_args()
    if args.expect is not None and not re.fullmatch(r"[0-9a-fA-F]{64}", args.expect):
        parser.error("--expect 需要 64 位十六进制 SHA-256")
    if args.sha_only and not args.expect:
        parser.error("--sha-only 必须配合 --expect")
    failed = False
    for path in args.files:
        result = verify(path, args.expect, args.sha_only)
        failed |= not result["ok"]
        if args.json:
            print(json.dumps(result, ensure_ascii=False))
            continue
        print(f"[{'OK' if result['ok'] else 'FAIL'}] {path}")
        if "sha256" in result:
            print(f"   {result['size']:,} 字节  SHA-256 {result['sha256']}")
        if "metadata" in result:
            version = result["metadata"]["version"]
            print(f"   {version['target']} / {version['board']} / {version.get('revision', '')}")
            layout = result['metadata'].get('ax1800_kernel_kib')
            print(f'   需要 {layout // 1024} MiB 内核分区' if layout else '   旧镜像无布局标记，无法确认分区兼容性')
            print(f"   CRC {result['crc_calc']} 匹配")
        if not result["ok"]:
            print(f"   {result['error']}，请勿刷写。")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
