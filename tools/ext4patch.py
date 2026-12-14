#!/usr/bin/env python3
"""Patch one file inside an ext4 image and flash only the sectors that hold it.

Rewriting a 12 GB rootfs to change a 5 KB `grub.cfg` is 40 minutes of qdl time.
This tool locates the file's data blocks inside the image, writes the new
content into a copy of those same blocks and emits a rawprogram that writes just
those sectors -- a few KB over firehose instead of the whole partition.

Requirements: the new content must not be larger than the file already is (the
inode size is left untouched), and the file must live in extent-mapped data
blocks (normal for anything written by a modern mkfs).

    python tools/ext4patch.py rootfs.img /boot/grub/grub.cfg new-grub.cfg \
        --part-start-lba 132096 --out-dir <flatbuild>
    qdl -s ufs prog_firehose_ddr.elf rawprogram_patch.xml
"""

import argparse
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def load_ext4ls():
    spec = importlib.util.spec_from_file_location("ext4ls", os.path.join(HERE, "ext4ls.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("image")
    ap.add_argument("path", help="absolute path inside the filesystem")
    ap.add_argument("content", help="file with the replacement content")
    ap.add_argument("--part-start-lba", type=int, required=True,
                    help="LBA of the partition inside the target disk (in target sectors)")
    ap.add_argument("--sector", type=int, default=4096)
    ap.add_argument("--out-dir", default=".")
    ap.add_argument("--name", default="ext4patch")
    args = ap.parse_args()

    ext4ls = load_ext4ls()
    fs = ext4ls.Ext4(args.image)
    if fs.block_size != args.sector:
        sys.stderr.write("warning: fs block size %d != target sector %d, block/LBA mapping may differ\n"
                         % (fs.block_size, args.sector))

    inode = fs.walk(args.path)
    if (inode["mode"] & 0o170000) != 0o100000:
        raise SystemExit("%s is not a regular file" % args.path)
    if not inode["flags"] & ext4ls.EXT4_EXTENTS_FL:
        raise SystemExit("%s is not extent-mapped" % args.path)

    payload = open(args.content, "rb").read()
    if len(payload) > inode["size"]:
        raise SystemExit("replacement is %d bytes but %s is only %d bytes;"
                         " shrinking a file needs metadata edits, not a data write"
                         % (len(payload), args.path, inode["size"]))
    payload += b"\n" + b"#" * (inode["size"] - len(payload) - 1)

    extents = []
    fs._extent_map(inode["blocks"], extents)
    extents.sort()

    blob = bytearray()
    first_block = None
    written = 0
    for _logical, length, start in extents:
        if first_block is None:
            first_block = start
        for i in range(length):
            chunk = payload[written:written + args.sector]
            written += len(chunk)
            blob += chunk + b"\0" * (args.sector - len(chunk))
        # only contiguous runs can be written as one firehose entry
        if start + length - 1 - first_block + 1 != len(blob) // args.sector:
            raise SystemExit("file is not stored contiguously; extend this tool to emit one "
                             "entry per extent")

    sectors = len(blob) // args.sector
    blob_path = os.path.join(args.out_dir, args.name + ".bin")
    with open(blob_path, "wb") as fh:
        fh.write(blob)

    start_lba = args.part_start_lba + first_block
    xml_path = os.path.join(args.out_dir, "rawprogram_" + args.name + ".xml")
    with open(xml_path, "w", newline="\n") as fh:
        fh.write('<?xml version="1.0" ?>\n<data>\n')
        fh.write('  <program start_sector="%d" size_in_KB="%.1f" physical_partition_number="0" '
                 'partofsingleimage="false" file_sector_offset="0" num_partition_sectors="%d" '
                 'readbackverify="false" filename="%s" sparse="false" start_byte_hex="0x%x" '
                 'SECTOR_SIZE_IN_BYTES="%d" label="%s"/>\n'
                 % (start_lba, sectors * args.sector / 1024.0, sectors,
                    os.path.basename(blob_path), start_lba * args.sector, args.sector, args.name))
        fh.write('</data>\n')

    print("%s: %d bytes over %d contiguous blocks at fs block %d"
          % (args.path, inode["size"], sectors, first_block))
    print("  flash %s (%d B) at LBA %d via %s"
          % (os.path.basename(blob_path), len(blob), start_lba, os.path.basename(xml_path)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
