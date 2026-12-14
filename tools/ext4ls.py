#!/usr/bin/env python3
"""Read-only ext2/3/4 inspector that runs where no ext4 driver exists (Windows).

Built for inspecting distro images we flash onto boards: we need to know what a
rootfs actually contains (`/boot` file names, `grub.cfg`, `fstab`, sizes) before
writing a boot chain for it, and the flashing host usually has no ext4 mount.

Supports the parts that matter for that job:
  * 1K/2K/4K blocks, 32/64-bit group descriptors, 128..1024-byte inodes
  * extent trees (depth 0..5) and classic indirect blocks
  * linear directories (htree directories are still listed linearly, which works)
  * inline symlinks; regular file reads

    python ext4ls.py IMAGE ls /boot
    python ext4ls.py IMAGE cat /boot/grub/grub.cfg
    python ext4ls.py IMAGE ls -l /boot
"""

import argparse
import struct
import sys

EXT4_EXTENTS_FL = 0x80000
EXT4_INLINE_DATA_FL = 0x10000000
S_IFMT = 0o170000
S_IFDIR = 0o040000
S_IFREG = 0o100000
S_IFLNK = 0o120000


class Ext4:
    def __init__(self, path):
        self.fh = open(path, "rb")
        self.fh.seek(1024)
        sb = self.fh.read(1024)
        if len(sb) < 1024 or struct.unpack_from("<H", sb, 56)[0] != 0xEF53:
            raise SystemExit("not an ext4 filesystem (bad magic at offset 1024)")
        self.inodes_count = struct.unpack_from("<I", sb, 0)[0]
        (self.blocks_count,) = struct.unpack_from("<I", sb, 4)
        self.first_data_block = struct.unpack_from("<I", sb, 20)[0]
        (log_block_size,) = struct.unpack_from("<I", sb, 24)
        self.block_size = 1024 << log_block_size
        self.blocks_per_group = struct.unpack_from("<I", sb, 32)[0]
        self.inodes_per_group = struct.unpack_from("<I", sb, 40)[0]
        (rev,) = struct.unpack_from("<I", sb, 76)
        self.inode_size = struct.unpack_from("<H", sb, 88)[0] if rev else 128
        self.feature_incompat = struct.unpack_from("<I", sb, 96)[0]
        if self.feature_incompat & 0x80:  # 64BIT
            self.desc_size = max(32, struct.unpack_from("<H", sb, 254)[0])
        else:
            self.desc_size = 32
        self.volume_label = sb[120:136].split(b"\0")[0].decode("utf-8", "replace")
        raw_uuid = sb[104:120]
        self.uuid = ("%02x%02x%02x%02x-%02x%02x-%02x%02x-%02x%02x-%02x%02x%02x%02x%02x%02x"
                     % tuple(raw_uuid))
        self._desc_block = self.first_data_block + 1

    # -- raw access -------------------------------------------------------
    def read(self, offset, length):
        self.fh.seek(offset)
        return self.fh.read(length)

    def block(self, index):
        data = self.read(index * self.block_size, self.block_size)
        if len(data) != self.block_size:
            raise SystemExit("short read at block %d" % index)
        return data

    def group_desc(self, group):
        off = self._desc_block * self.block_size + group * self.desc_size
        raw = self.read(off, self.desc_size)
        inode_table = struct.unpack_from("<I", raw, 8)[0]
        if self.desc_size >= 64:
            inode_table |= struct.unpack_from("<I", raw, 0x28)[0] << 32
        return inode_table

    def inode(self, number):
        group, index = divmod(number - 1, self.inodes_per_group)
        table = self.group_desc(group)
        off = table * self.block_size + index * self.inode_size
        raw = self.read(off, self.inode_size)
        if len(raw) < 128:
            raise SystemExit("cannot read inode %d" % number)
        mode = struct.unpack_from("<H", raw, 0)[0]
        size = struct.unpack_from("<I", raw, 4)[0]
        flags = struct.unpack_from("<I", raw, 32)[0]
        size_high = struct.unpack_from("<I", raw, 108)[0] if self.inode_size > 108 else 0
        size |= size_high << 32
        return {
            "number": number,
            "mode": mode,
            "size": size,
            "flags": flags,
            "blocks": raw[40:100],
            "symlink": raw[40:40 + min(size, 60)] if not (mode & S_IFMT) == 0 else b"",
        }

    # -- data ------------------------------------------------------------
    def _extent_map(self, node, out, depth_limit=6):
        magic, entries, _max, depth = struct.unpack_from("<HHHH", node, 0)
        if magic != 0xF30A or depth > depth_limit:
            return
        for i in range(entries):
            off = 12 + i * 12
            ee_block, ee_len, start_hi, start_lo = struct.unpack_from("<IHHI", node, off)
            start = (start_hi << 32) | start_lo
            if depth == 0:
                out.append((ee_block, ee_len, start))
            else:
                child = self.block(start)
                self._extent_map(child, out)

    def data(self, inode):
        size = inode["size"]
        if inode["flags"] & EXT4_INLINE_DATA_FL:
            return inode["blocks"][:size]
        # Fast symlink: the target lives in i_block, no blocks are allocated.
        if (inode["mode"] & S_IFMT) == S_IFLNK and size <= 60 \
                and not (inode["flags"] & EXT4_EXTENTS_FL):
            return inode["blocks"][:size]
        chunks = []
        if inode["flags"] & EXT4_EXTENTS_FL:
            extents = []
            self._extent_map(inode["blocks"], extents)
            extents.sort()
            for _logical, length, start in extents:
                chunks.append(self.read(start * self.block_size, length * self.block_size))
        else:
            pointers = struct.unpack_from("<15I", inode["blocks"], 0)
            per_block = self.block_size // 4

            def walk(pointer, level):
                if pointer == 0:
                    return
                if level == 0:
                    chunks.append(self.block(pointer))
                    return
                table = self.block(pointer)
                for j in range(per_block):
                    walk(struct.unpack_from("<I", table, j * 4)[0], level - 1)

            for p in pointers[:12]:
                if p:
                    chunks.append(self.block(p))
            for level, p in enumerate(pointers[12:], start=1):
                walk(p, level)
        return b"".join(chunks)[:size]

    def listdir(self, inode):
        payload = self.data(inode)
        offset = 0
        out = []
        while offset + 8 <= len(payload):
            child, rec_len, name_len, file_type = struct.unpack_from("<IHBB", payload, offset)
            if rec_len < 8:
                break
            if child and name_len:
                name = payload[offset + 8:offset + 8 + name_len].decode("utf-8", "replace")
                out.append((name, child, file_type))
            offset += rec_len
        return out

    def walk(self, path):
        """Resolve an absolute path to an inode, following symlinks."""
        current = self.inode(2)
        for part in [p for p in path.split("/") if p and p != "."]:
            if not (current["mode"] & S_IFMT) == S_IFDIR:
                raise SystemExit("not a directory on the way to %r" % path)
            for name, child, _type in self.listdir(current):
                if name == part:
                    current = self.inode(child)
                    break
            else:
                raise SystemExit("no such path: %s" % path)
            if (current["mode"] & S_IFMT) == S_IFLNK and not (current["flags"] & EXT4_INLINE_DATA_FL):
                target = self.data(current).decode("utf-8", "replace")
                if target.startswith("/"):
                    current = self.walk(target)
        return current


def describe(entry):
    if (entry["mode"] & S_IFMT) == S_IFDIR:
        return "dir"
    if (entry["mode"] & S_IFMT) == S_IFLNK:
        return "link"
    return "file"


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("image")
    ap.add_argument("command", choices=["ls", "cat", "stat", "uuid", "blocks"])
    ap.add_argument("path", nargs="?", default="/")
    ap.add_argument("-l", "--long", action="store_true")
    args = ap.parse_args()

    fs = Ext4(args.image)
    if args.command == "uuid":
        print("%s  (%s, %d-byte blocks, %d inodes)"
              % (fs.uuid, fs.volume_label or "no label", fs.block_size, fs.inodes_count))
        return 0

    inode = fs.walk(args.path)
    kind = describe(inode)
    if args.command == "stat":
        print("%s: %s, %d bytes, mode %o, flags 0x%x"
              % (args.path, kind, inode["size"], inode["mode"], inode["flags"]))
        return 0
    if args.command == "cat":
        if kind == "dir":
            raise SystemExit("%s is a directory" % args.path)
        sys.stdout.write(fs.data(inode).decode("utf-8", "replace"))
        return 0
    if args.command == "blocks":
        if kind != "file":
            raise SystemExit("%s is not a regular file" % args.path)
        extents = []
        if inode["flags"] & EXT4_EXTENTS_FL:
            fs._extent_map(inode["blocks"], extents)
        extents.sort()
        total = 0
        for logical, length, start in extents:
            print("logical %8d .. %8d -> physical %8d .. %8d"
                  % (logical, logical + length - 1, start, start + length - 1))
            total += length
        print("%d bytes in %d blocks of %d" % (inode["size"], total, fs.block_size))
        return 0

    if kind != "dir":
        print("%s" % kind)
        return 0
    rows = []
    for name, child, file_type in fs.listdir(inode):
        entry = fs.inode(child)
        rows.append((name, describe(entry), entry["size"]))
    for name, kind, size in sorted(rows, key=lambda r: r[0]):
        if args.long:
            print("%-6s %12d  %s" % (kind, size, name))
        else:
            print("%s%s" % (name, "/" if kind == "dir" else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
