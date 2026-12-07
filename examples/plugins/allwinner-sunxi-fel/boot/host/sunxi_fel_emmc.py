#!/usr/bin/env python3
"""
sunxi_fel_emmc.py - fel_miniloader 主机端参考驱动 (调用 sunxi-fel CLI).

把整盘镜像分段写入 eMMC:
  1) write thunk -> 2) 每段: write 数据 -> write param -> exec -> read status

注意: 本工具是「参考实现」, exec 后 thunk 能否返回 FEL 取决于你们
sunxi-fel 版本的 FEL 返回地址。--fel-ret 传 0 表示一次性(写完即死循环,
主机无法读回 status, 仅适合单段且不校验)。

用法:
  python3 host/sunxi_fel_emmc.py image.img --thunk emmc-thunk.bin \
      --fel-ret 0x00000000 [--chunk-mb 256] [--verify] [--bus8]
"""
import argparse
import os
import struct
import subprocess
import sys

MAGIC       = 0x454D4D43          # "EMMC"
THUNK_ADDR  = 0x40000000
PARAM_ADDR  = 0x4007F000
DATA_ADDR   = 0x41000000
SECTOR      = 512

FLAG_VERIFY  = 1 << 0
FLAG_SINGLE  = 1 << 1
FLAG_BUS8    = 1 << 2
FLAG_BUS4    = 1 << 3
FLAG_BUS1    = 1 << 4

# struct emmc_xfer_param: 6* u32 + 2* u32 + 8* u32
PARAM_FMT = "<16I"
assert struct.calcsize(PARAM_FMT) == 64


def run(args):
    print("  $", " ".join(args))
    subprocess.run(args, check=True)


def fel(args):
    run(["sunxi-fel"] + args)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--thunk", default="emmc-thunk.bin")
    ap.add_argument("--fel-ret", type=lambda s: int(s, 0), default=0)
    ap.add_argument("--chunk-mb", type=int, default=256)
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--single", action="store_true")
    ap.add_argument("--bus8", action="store_true")
    ap.add_argument("--bus4", action="store_true")
    ap.add_argument("--bus1", action="store_true")
    args = ap.parse_args()

    if not os.path.exists(args.thunk):
        sys.exit(f"thunk not found: {args.thunk}")

    flags = 0
    if args.verify: flags |= FLAG_VERIFY
    if args.single: flags |= FLAG_SINGLE
    if args.bus8:   flags |= FLAG_BUS8
    if args.bus4:   flags |= FLAG_BUS4
    if args.bus1:   flags |= FLAG_BUS1

    image = open(args.image, "rb").read()
    total_sectors = (len(image) + SECTOR - 1) // SECTOR
    chunk_sectors = args.chunk_mb * 1024 * 1024 // SECTOR

    print(f"image: {args.image} ({len(image)} bytes, {total_sectors} sectors)")
    print(f"chunk: {args.chunk_mb} MB ({chunk_sectors} sectors), flags=0x{flags:x}")

    # 1) 加载 thunk
    print("[1] load thunk")
    fel(["write", hex(THUNK_ADDR), args.thunk])

    # 2) 分段写入
    lba = 0
    while lba < total_sectors:
        n = min(chunk_sectors, total_sectors - lba)
        off = lba * SECTOR
        # 补齐最后一段到扇区边界
        seg = image[off:off + n * SECTOR]
        if len(seg) < n * SECTOR:
            seg = seg + b"\x00" * (n * SECTOR - len(seg))

        print(f"[2] segment lba={lba} sectors={n}")
        with open("/tmp/_seg.bin", "wb") as f:
            f.write(seg)
        fel(["write", hex(DATA_ADDR), "/tmp/_seg.bin"])

        param = struct.pack(PARAM_FMT,
                            MAGIC, lba, n, DATA_ADDR, args.fel_ret, flags,
                            0, 0, *([0] * 8))
        with open("/tmp/_param.bin", "wb") as f:
            f.write(param)
        fel(["write", hex(PARAM_ADDR), "/tmp/_param.bin"])

        print("[3] exec thunk")
        fel(["exec", hex(THUNK_ADDR)])

        if args.fel_ret == 0:
            # 无返回: 只能单段一次性写完
            if total_sectors > chunk_sectors:
                sys.exit("ERROR: fel-ret=0 只支持单段(镜像 <= chunk); 否则需正确 fel-ret")
            print("fel-ret=0, thunk 已执行(无法读回 status)")
            return

        print("[4] read status")
        fel(["read", hex(PARAM_ADDR), "64", "/tmp/_status.bin"])
        st = open("/tmp/_status.bin", "rb").read()
        status, written = struct.unpack_from("<iI", st, 6 * 4)
        if status != 0:
            sys.exit(f"ERROR: thunk status={status}, written={written}")
        print(f"    ok: written={written}")
        lba += n

    print("done.")


if __name__ == "__main__":
    main()
