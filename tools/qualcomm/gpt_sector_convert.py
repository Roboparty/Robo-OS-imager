#!/usr/bin/env python3
"""Convert a whole-disk GPT image between logical sector sizes (512 <-> 4096).

Why this exists: Qualcomm UFS storage on QCS6490 (Rubik Pi 3) presents 4096-byte
logical sectors. A distro/vendor image built for 512-byte sectors carries its GPT
at byte offset 512, so after `qdl -s ufs` the board's UEFI finds no partition
table -- it either stalls after "UEFI End" or aborts with
`alloc magic is broken ... Aborted.` Nothing logs a partition error, so the
symptom looks like a bad bootloader.

Only partition-table metadata is rewritten; every partition payload stays at the
same byte offset. The target layout must be a valid multiple, so 512 -> 4096
requires every partition start/end to be 4096-aligned (true for the images we
ship; the tool refuses otherwise instead of silently shifting data).

Usage:
    python gpt_sector_convert.py IMAGE.img --to 4096 [--out OUT.img]
    python gpt_sector_convert.py IMAGE.img --to 4096 --in-place --backup

Exit codes: 0 ok, 2 bad input / refused.
"""

import argparse
import os
import shutil
import struct
import sys
import zlib

GPT_SIG = b"EFI PART"
HDR_SIZE = 92  # minimum usable header size (spec allows more, all tools use 92)
ENT_SIZE = 128


def die(msg):
    sys.stderr.write("error: " + msg + "\n")
    sys.exit(2)


class Gpt:
    """A parsed GPT: header fields + partition entries."""

    def __init__(self, sector, header, entries):
        self.sector = sector
        (self.revision,) = struct.unpack_from("<I", header, 8)
        (self.entry_count, self.entry_size) = struct.unpack_from("<II", header, 80)
        (self.first_usable, self.last_usable) = struct.unpack_from("<QQ", header, 40)
        self.disk_guid = header[56:72]
        self.entries = entries

    @classmethod
    def read(cls, fh, sector):
        """Read the primary GPT that starts at logical LBA 1."""
        fh.seek(sector)
        header = fh.read(HDR_SIZE)
        if len(header) < HDR_SIZE or header[:8] != GPT_SIG:
            return None
        (entry_lba, entry_count, entry_size) = struct.unpack_from("<QII", header, 72)
        if entry_size < ENT_SIZE or entry_count == 0:
            return None
        fh.seek(entry_lba * sector)
        entries = bytearray(fh.read(entry_count * entry_size))
        if len(entries) != entry_count * entry_size:
            return None
        return cls(sector, header, entries)

    def used_entries(self):
        """Yield (index, first_lba, last_lba, name) for non-empty entries."""
        for i in range(self.entry_count):
            off = i * self.entry_size
            if self.entries[off:off + 16] == b"\0" * 16:
                continue
            first, last = struct.unpack_from("<QQ", self.entries, off + 32)
            name = self.entries[off + 56:off + 128].decode("utf-16-le", "replace").rstrip("\0")
            yield i, first, last, name


def convert(src_sector, dst_sector, fh, size):
    gpt = Gpt.read(fh, src_sector)
    if gpt is None:
        die("no GPT at logical LBA 1 (byte %d) of the source image" % src_sector)

    if dst_sector > src_sector:
        if dst_sector % src_sector:
            die("target sector size %d is not a multiple of %d" % (dst_sector, src_sector))
        ratio = dst_sector // src_sector
    elif src_sector > dst_sector:
        if src_sector % dst_sector:
            die("source sector size %d is not a multiple of %d" % (src_sector, dst_sector))
        ratio = src_sector // dst_sector
    else:
        die("source and target sector sizes are identical")

    last_lba = size // dst_sector - 1
    entries = bytearray(gpt.entries)
    changed = []

    for i, first, last, name in gpt.used_entries():
        if dst_sector > src_sector:
            if first % ratio or (last + 1) % ratio:
                die("partition %r (%d..%d) is not %d-byte aligned; refusing to convert"
                    % (name, first, last, dst_sector))
            nfirst = first // ratio
            nlast = (last + 1) // ratio - 1
        else:
            nfirst = first * ratio
            nlast = (last + 1) * ratio - 1
        off = i * gpt.entry_size + 32
        struct.pack_into("<QQ", entries, off, nfirst, nlast)
        changed.append((name, first, last, nfirst, nlast))

    entry_crc = zlib.crc32(bytes(entries)) & 0xFFFFFFFF

    def header(my_lba, alt_lba, entry_lba, first_usable, last_usable):
        h = bytearray(HDR_SIZE)
        h[0:8] = GPT_SIG
        struct.pack_into("<IIII", h, 8, gpt.revision or 0x00010000, HDR_SIZE, 0, 0)
        struct.pack_into("<QQQQ", h, 24, my_lba, alt_lba, first_usable, last_usable)
        h[56:72] = gpt.disk_guid
        struct.pack_into("<QIII", h, 72, entry_lba, gpt.entry_count, gpt.entry_size, entry_crc)
        struct.pack_into("<I", h, 16, zlib.crc32(bytes(h)) & 0xFFFFFFFF)
        return bytes(h)

    backup_entries_lba = last_lba - ((gpt.entry_count * gpt.entry_size + dst_sector - 1) // dst_sector)
    backup_hdr_lba = last_lba
    last_used = max((c[4] for c in changed), default=0)
    backup_room = backup_entries_lba > last_used
    first_usable = (2 + (gpt.entry_count * gpt.entry_size + dst_sector - 1) // dst_sector)
    last_usable = backup_entries_lba - 1 if backup_room else last_lba

    if not backup_room:
        sys.stderr.write(
            "warning: the last partition ends at LBA %d, leaving no room for a backup GPT "
            "on a %d-byte disk; writing the primary GPT only\n"
            % (last_used, (last_lba + 1) * dst_sector))

    return changed, header, entries, backup_hdr_lba, backup_entries_lba, backup_room, last_lba, first_usable, last_usable


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("image")
    ap.add_argument("--to", type=int, required=True, choices=[512, 4096],
                    help="target logical sector size")
    ap.add_argument("--out", help="write a copy instead of modifying the input")
    ap.add_argument("--in-place", action="store_true", help="modify the input image")
    ap.add_argument("--backup", action="store_true",
                    help="with --in-place, keep IMAGE.gpt-backup of the old table")
    args = ap.parse_args()

    if not args.out and not args.in_place:
        die("pass --out FILE or --in-place")
    if args.out and args.in_place:
        die("--out and --in-place are mutually exclusive")

    # Detect the source sector size from where the GPT actually lives.
    size = os.path.getsize(args.image)
    with open(args.image, "rb") as fh:
        src_sector = None
        for cand in (512, 4096):
            fh.seek(cand)
            if fh.read(8) == GPT_SIG:
                src_sector = cand
                break
        if src_sector is None:
            die("no GPT at offset 512 or 4096")
        if src_sector == args.to:
            die("image already uses %d-byte sectors" % src_sector)
        (changed, mk_header, entries, backup_hdr_lba, backup_entries_lba,
         backup_room, last_lba, first_usable, last_usable) = convert(
            src_sector, args.to, fh, size)

    target = args.out or args.image
    if args.out:
        if os.path.exists(args.out):
            die("refusing to overwrite " + args.out)
        shutil.copyfile(args.image, args.out)
    elif args.backup:
        bak = args.image + ".gpt-backup"
        if not os.path.exists(bak):
            with open(args.image, "rb") as fh, open(bak, "wb") as out:
                total = min(size, 64 * max(src_sector, args.to))
                out.write(fh.read(total))
        print("old table saved to " + bak)

    with open(target, "r+b") as fh:
        # Protective MBR: one 0xEE partition covering the disk.
        mbr = bytearray(512)
        mbr[446 + 4] = 0xEE
        struct.pack_into("<I", mbr, 446 + 8, 1)
        struct.pack_into("<I", mbr, 446 + 12, min(size // 512 - 1, 0xFFFFFFFF))
        mbr[510], mbr[511] = 0x55, 0xAA
        fh.seek(0)
        fh.write(mbr)
        # Clear whatever sat between the MBR and the new LBA 1 (old table bytes).
        fh.write(b"\0" * (args.to - 512))

        fh.seek(args.to)
        fh.write(mk_header(1, backup_hdr_lba if backup_room else 0, 2,
                           first_usable, last_usable))
        fh.seek(2 * args.to)
        fh.write(bytes(entries))

        if backup_room:
            fh.seek(backup_entries_lba * args.to)
            fh.write(bytes(entries))
            fh.seek(backup_hdr_lba * args.to)
            fh.write(mk_header(backup_hdr_lba, 1, backup_entries_lba,
                               first_usable, last_usable))
        fh.flush()

    print("%s: %d-byte -> %d-byte sectors, %d partitions" %
          (target, src_sector, args.to, len(changed)))
    for name, first, last, nfirst, nlast in changed:
        print("  %-16s %d..%d  ->  %d..%d" % (name, first, last, nfirst, nlast))
    return 0


if __name__ == "__main__":
    sys.exit(main())
