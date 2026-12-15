#!/usr/bin/env python3
"""Prepare a whole-disk Robo-OS image for flashing to Qualcomm UFS via qdl.

A distro/board image is usually a 512-byte-sector GPT image (built for SD/NVMe/
VM).  The QCS6490 Rubik Pi 3 UFS has 4096-byte logical sectors, so flashing the
image as-is loses the partition table (and the board's EDK2 aborts with
"alloc magic is broken").  On top of that the Armbian-style boot chain has two
quirks this firmware exposes:

  * GRUB executes /boot/grub/grub.cfg from the rootfs (4K ext4).  The stock
    config uses `save_env`/`recordfail` (writes ext4) and `devicetree` (installs
    an FDT through EFI_DT_FIXUP_PROTOCOL); both corrupt the EDK2 heap on this
    board.  A minimal read-only config is written instead.
  * /boot/efi is a 512-byte-sector FAT that Linux's vfat driver refuses to mount
    on a 4K-logical device ("logical sector size too small for device"); the
    line is removed from /etc/fstab so boot does not fall into emergency mode.

prepare() writes, next to the FlatBuild directory's own files (same directory so
qdl's relative filenames resolve):

    prep_gpt_primary0.bin   protective MBR + primary GPT (4096-byte sectors)
    prep_gpt_backup0.bin    backup GPT at the real end of the disk
    prep_efi.img            ESP payload (extracted from the image)
    prep_rootfs.img         rootfs payload (extracted, grub.cfg/fstab patched)
    prep_rawprogram0.xml    qdl rawprogram for the above

Everything is driven by the image's own partition table; payloads are copied
byte-for-byte out of the image (only the two text files inside the rootfs
payload are rewritten in place, keeping their block layout).
"""

import glob
import json
import os
import re
import struct
import zlib

GPT_SIG = b"EFI PART"
ENT_SIZE = 128

# Rubik Pi 3 / QCS6490 UFS LUN0: 239,812,608 x 512-byte sectors = 29,976,576 x 4096.
DEFAULT_DISK_SECTORS = 29976576

# Modules whose probe touches unclocked/dead peripherals on the vendor DTB and
# takes the SoC down (SError -> panic / PSHOLD reset) - see docs/FLASHING.md.
BLACKLIST = (
    "coresight,coresight_funnel,coresight_etb,coresight_tmc,coresight_replicator,"
    "coresight_stm,coresight_cpu_debug,coresight_tpiu,coresight_tpda,"
    "coresight_tpdm,coresight_etm4x,coresight_cti,coresight_dummy,"
    "coresight_trbe,coresight_catu,lpassaudiocc_sc7280,pinctrl_lpass_lpi,"
    "camcc_sc7280,disp_cc_sc7280,videocc_sc7280,gpucc_sc7280,qcom_q6v5_pas,"
    "msm,venus_core,video_codec"
)


# --------------------------------------------------------------------------
# GPT
# --------------------------------------------------------------------------
def read_gpt(fh, sector):
    fh.seek(sector)
    header = fh.read(92)
    if len(header) < 92 or header[:8] != GPT_SIG:
        return None
    (revision,) = struct.unpack_from("<I", header, 8)
    disk_guid = header[56:72]
    (entry_lba, count, size, _crc) = struct.unpack_from("<QIII", header, 72)
    if size < ENT_SIZE or count == 0:
        return None
    fh.seek(entry_lba * sector)
    entries = bytearray(fh.read(count * size))
    if len(entries) != count * size:
        return None
    return {"revision": revision, "disk_guid": disk_guid,
            "count": count, "size": size, "entries": entries}


def detect_sector(fh):
    for cand in (512, 4096):
        if read_gpt(fh, cand):
            return cand
    return None


def convert_partitions(gpt, src, dst, disk_sectors, log):
    """Return (new_entries, parts, last_lba) converting the partition table
    from src to dst sector size, trimming a sub-sector tail."""
    if dst % src:
        raise ValueError("target sector %d is not a multiple of image sector %d" % (dst, src))
    ratio = dst // src
    last_lba = disk_sectors - 1
    ent_sectors = (gpt["count"] * gpt["size"] + dst - 1) // dst
    first_usable = 2 + ent_sectors
    last_usable = last_lba - ent_sectors - 1
    entries = bytearray(gpt["entries"])
    parts = []
    for i in range(gpt["count"]):
        off = i * gpt["size"]
        if entries[off:off + 16] == b"\0" * 16:
            continue
        first, last = struct.unpack_from("<QQ", entries, off + 32)
        name = gpt["entries"][off + 56:off + 128].decode("utf-16-le", "replace").rstrip("\0")
        if first % ratio:
            raise ValueError("partition %s (%d..%d) is not %d-byte aligned" % (name, first, last, dst))
        if (last + 1) % ratio:
            if log:
                log("note: partition %s end rounded down (drops %d-byte tail)"
                    % (name, (last + 1) % ratio * src))
            last = (last + 1) // ratio * ratio - 1
        nfirst = first // ratio
        nlast = (last + 1) // ratio - 1
        if nfirst < first_usable or nlast > last_usable:
            raise ValueError("partition %s falls outside usable range" % name)
        struct.pack_into("<QQ", entries, off + 32, nfirst, nlast)
        parts.append({"name": name, "src_start": first * src,
                      "dst_lba": nfirst, "lba_count": nlast - nfirst + 1})
    return entries, parts, last_lba, first_usable, last_usable


def build_gpt_blobs(gpt, entries, sector, disk_sectors, last_lba, first_usable, last_usable):
    entry_crc = zlib.crc32(bytes(entries)) & 0xFFFFFFFF

    def header(my_lba, alt_lba, entry_lba):
        h = bytearray(92)
        h[0:8] = GPT_SIG
        struct.pack_into("<IIII", h, 8, gpt["revision"] or 0x00010000, 92, 0, 0)
        struct.pack_into("<QQQQ", h, 24, my_lba, alt_lba, first_usable, last_usable)
        h[56:72] = gpt["disk_guid"]
        struct.pack_into("<QIII", h, 72, entry_lba, gpt["count"], gpt["size"], entry_crc)
        struct.pack_into("<I", h, 16, zlib.crc32(bytes(h)) & 0xFFFFFFFF)
        return bytes(h)

    ent_sectors = (gpt["count"] * gpt["size"] + sector - 1) // sector
    primary = bytearray((2 + ent_sectors) * sector)
    primary[446 + 4] = 0xEE
    struct.pack_into("<I", primary, 446 + 8, 1)
    struct.pack_into("<I", primary, 446 + 12, min(disk_sectors * sector // 512 - 1, 0xFFFFFFFF))
    primary[510], primary[511] = 0x55, 0xAA
    primary[sector:sector + 92] = header(1, last_lba, 2)
    primary[2 * sector:2 * sector + len(entries)] = bytes(entries)

    backup = bytearray((ent_sectors + 1) * sector)
    backup[0:len(entries)] = bytes(entries)
    backup[ent_sectors * sector:ent_sectors * sector + 92] = header(
        last_lba, 1, last_lba - ent_sectors)
    return bytes(primary), bytes(backup)


# --------------------------------------------------------------------------
# Minimal read/write ext4 (enough for grub.cfg and fstab)
# --------------------------------------------------------------------------
class Ext4:
    S_IFMT = 0o170000
    S_IFDIR = 0o040000
    S_IFLNK = 0o120000

    def __init__(self, fh):
        self.fh = fh
        fh.seek(1024)
        sb = fh.read(1024)
        if len(sb) < 1024 or struct.unpack_from("<H", sb, 56)[0] != 0xEF53:
            raise ValueError("not an ext4 filesystem")
        self.inodes_count = struct.unpack_from("<I", sb, 0)[0]
        self.first_data_block = struct.unpack_from("<I", sb, 20)[0]
        self.block_size = 1024 << struct.unpack_from("<I", sb, 24)[0]
        self.inodes_per_group = struct.unpack_from("<I", sb, 40)[0]
        rev = struct.unpack_from("<I", sb, 76)[0]
        self.inode_size = struct.unpack_from("<H", sb, 88)[0] if rev else 128
        incompat = struct.unpack_from("<I", sb, 96)[0]
        self.desc_size = max(32, struct.unpack_from("<H", sb, 254)[0]) if incompat & 0x80 else 32
        raw = sb[104:120]
        self.uuid = ("%02x%02x%02x%02x-%02x%02x-%02x%02x-%02x%02x-%02x%02x%02x%02x%02x%02x"
                     % tuple(raw))
        self._desc_block = self.first_data_block + 1

    def read(self, off, n):
        self.fh.seek(off)
        return self.fh.read(n)

    def inode(self, number):
        group, index = divmod(number - 1, self.inodes_per_group)
        desc = self.read(self._desc_block * self.block_size + group * self.desc_size, self.desc_size)
        table = struct.unpack_from("<I", desc, 8)[0]
        if self.desc_size >= 64:
            table |= struct.unpack_from("<I", desc, 0x28)[0] << 32
        raw = self.read(table * self.block_size + index * self.inode_size, self.inode_size)
        if len(raw) < 128:
            raise ValueError("bad inode %d" % number)
        size = struct.unpack_from("<I", raw, 4)[0]
        if self.inode_size > 108:
            size |= struct.unpack_from("<I", raw, 108)[0] << 32
        return {"mode": struct.unpack_from("<H", raw, 0)[0], "size": size,
                "flags": struct.unpack_from("<I", raw, 32)[0], "blocks": raw[40:100]}

    def extents(self, inode):
        out = []

        def walk(node):
            magic, entries, _max, depth = struct.unpack_from("<HHHH", node, 0)
            if magic != 0xF30A or depth > 6:
                return
            for i in range(entries):
                ee_block, ee_len, hi, lo = struct.unpack_from("<IHHI", node, 12 + i * 12)
                start = (hi << 32) | lo
                if depth == 0:
                    out.append((ee_block, ee_len, start))
                else:
                    walk(self.read(start * self.block_size, self.block_size))

        walk(inode["blocks"])
        out.sort()
        return out

    def data(self, inode):
        size = inode["size"]
        chunks = []
        for _logical, length, start in self.extents(inode):
            chunks.append(self.read(start * self.block_size, length * self.block_size))
        return b"".join(chunks)[:size]

    def listdir(self, inode):
        payload = self.data(inode)
        off = 0
        out = []
        while off + 8 <= len(payload):
            child, rec_len, name_len, _ft = struct.unpack_from("<IHBB", payload, off)
            if rec_len < 8:
                break
            if child and name_len:
                out.append((payload[off + 8:off + 8 + name_len].decode("utf-8", "replace"), child))
            off += rec_len
        return out

    def walk(self, path):
        cur = self.inode(2)
        for part in [p for p in path.split("/") if p]:
            hit = None
            for name, child in self.listdir(cur):
                if name == part:
                    hit = child
                    break
            if hit is None:
                return None
            cur = self.inode(hit)
        return cur


def write_file_inplace(fh, fs, inode, content):
    """Replace an existing file's content without changing its inode size or
    block layout.  Caller guarantees len(content) <= inode['size']."""
    if len(content) > inode["size"]:
        raise ValueError("content larger than file")
    padded = content + b"\n" + b"#" * (inode["size"] - len(content) - 1)
    pos = 0
    for _logical, length, start in fs.extents(inode):
        for i in range(length):
            chunk = padded[pos:pos + fs.block_size]
            pos += len(chunk)
            fh.seek((start + i) * fs.block_size)
            fh.write(chunk + b"\0" * (fs.block_size - len(chunk)))


# --------------------------------------------------------------------------
# Rootfs boot-config fixes
# --------------------------------------------------------------------------
def minimal_grub_cfg(uuid, kernel, initrd):
    return (
        "insmod part_gpt\n"
        "insmod ext2\n"
        "insmod gzio\n"
        "search --no-floppy --fs-uuid --set=root %s\n"
        "echo \"grub: root=$root\"\n"
        "linux /boot/%s root=UUID=%s rw console=ttyMSM0,115200n8 earlycon ignore_loglevel "
        "pcie_pme=nomsi pcie_aspm=off systemd.mask=boot-efi.mount module_blacklist=%s\n"
        "initrd /boot/%s\n"
        "echo \"grub: booting\"\n"
        "boot\n" % (uuid, kernel, uuid, BLACKLIST, initrd)
    ).encode()


def patch_rootfs(rootfs_path, log):
    """Patch grub.cfg / fstab inside an extracted rootfs payload in place."""
    with open(rootfs_path, "r+b") as fh:
        try:
            fs = Ext4(fh)
        except ValueError as exc:
            log("rootfs: %s (skipping boot-config patch)" % exc)
            return {"patched": []}
        patched = []

        grub = fs.walk("/boot/grub/grub.cfg")
        if grub is not None:
            text = fs.data(grub)
            if b"devicetree" in text or b"save_env" in text or b"recordfail" in text:
                boot = fs.walk("/boot")
                names = [n for n, _ in fs.listdir(boot)] if boot is not None else []
                kernels = sorted(n for n in names if re.match(r"^vmlinuz-.+$", n) and n != "vmlinuz")
                initrds = sorted(n for n in names if re.match(r"^initrd\.img-.+$", n) and n != "initrd.img")
                if kernels:
                    initrd = ("initrd.img-" + kernels[0][len("vmlinuz-"):]) \
                        if ("initrd.img-" + kernels[0][len("vmlinuz-"):]) in names \
                        else (initrds[0] if initrds else "")
                    cfg = minimal_grub_cfg(fs.uuid, kernels[0], initrd)
                    if len(cfg) <= grub["size"]:
                        write_file_inplace(fh, fs, grub, cfg)
                        patched.append("grub.cfg")
                        log("rootfs: grub.cfg replaced with minimal read-only config (%s, %s)"
                            % (kernels[0], initrd))
                    else:
                        # Fall back: comment out the offending lines in place.
                        lines = text.splitlines(True)
                        out = []
                        for line in lines:
                            s = line.lstrip()
                            if s.startswith(b"devicetree") or s.startswith(b"save_env"):
                                out.append(b"#" + line[1:] if line else line)
                            else:
                                out.append(line)
                        write_file_inplace(fh, fs, grub, b"".join(out).rstrip(b"\n"))
                        patched.append("grub.cfg")
                        log("rootfs: minimal grub.cfg too long; only devicetree/save_env lines commented out")
                else:
                    log("rootfs: no vmlinuz in /boot; grub.cfg left untouched")

        fstab = fs.walk("/etc/fstab")
        if fstab is not None:
            text = fs.data(fstab)
            lines = text.splitlines()
            kept = []
            changed = False
            for line in lines:
                parts = line.split()
                if len(parts) >= 2 and parts[1].rstrip(b"/") == b"/boot/efi":
                    changed = True
                    continue
                kept.append(line)
            if changed:
                new = b"\n".join(l for l in kept if l.strip()) + b"\n"
                if len(new) <= fstab["size"]:
                    write_file_inplace(fh, fs, fstab, new)
                    patched.append("fstab")
                    log("rootfs: removed /boot/efi from fstab")
                else:
                    log("rootfs: fstab unchanged (too long)")

        fh.flush()
    return {"patched": patched}


# --------------------------------------------------------------------------
# Public entry point
# --------------------------------------------------------------------------
def prepare(image, out_dir, disk_sectors=DEFAULT_DISK_SECTORS, sector=4096, log=None):
    """Create qdl-ready payloads + rawprogram in out_dir from a disk image.

    Returns a dict with 'rawprogram0' (path) and produced files.
    Raises ValueError on invalid/unconvertible images.
    """
    log = log or (lambda _m: None)
    out_dir = os.path.abspath(out_dir)
    state_path = os.path.join(out_dir, "prep_state.json")
    st = os.stat(image)
    state = {"image": os.path.abspath(image), "size": st.st_size, "mtime": int(st.st_mtime),
             "sector": sector, "disk_sectors": disk_sectors}
    names = {"primary": "prep_gpt_primary0.bin", "backup": "prep_gpt_backup0.bin",
             "xml": "prep_rawprogram0.xml", "state": "prep_state.json"}
    paths = {k: os.path.join(out_dir, v) for k, v in names.items()}
    if os.path.isfile(state_path):
        try:
            old = json.load(open(state_path))
            if old == state and all(os.path.isfile(paths[k]) for k in ("primary", "backup", "xml")):
                log("reusing prepared payloads in %s" % out_dir)
                return {"rawprogram0": paths["xml"], "state": old, "reused": True}
        except Exception:
            pass

    size = os.path.getsize(image)
    with open(image, "rb") as fh:
        src = detect_sector(fh)
        if not src:
            raise ValueError("no GPT at offset 512 or 4096 in %s" % image)
        gpt = read_gpt(fh, src)
        entries, parts, last_lba, first_usable, last_usable = convert_partitions(
            gpt, src, sector, disk_sectors, log)
        primary, backup = build_gpt_blobs(gpt, entries, sector, disk_sectors,
                                          last_lba, first_usable, last_usable)
        with open(paths["primary"], "wb") as out:
            out.write(primary)
        with open(paths["backup"], "wb") as out:
            out.write(backup)

        rows = []

        def program(start, count, filename, label):
            rows.append(
                '  <program start_sector="%d" size_in_KB="%.1f" physical_partition_number="0" '
                'partofsingleimage="false" file_sector_offset="0" num_partition_sectors="%d" '
                'readbackverify="false" filename="%s" sparse="false" start_byte_hex="0x%x" '
                'SECTOR_SIZE_IN_BYTES="%d" label="%s"/>'
                % (start, count * sector / 1024.0, count, filename, start * sector, sector, label))

        ent_sectors = (len(primary) // sector)
        program(0, ent_sectors, names["primary"], "PrimaryGPT")
        for p in parts:
            label = p["name"]
            safe = re.sub(r"[^A-Za-z0-9_.-]", "_", label)
            fname = "prep_%s.img" % label if safe == label else "prep_part%d.img" % p["dst_lba"]
            dst = os.path.join(out_dir, fname)
            log("extracting %s -> %s (%d bytes)" % (label, fname, p["lba_count"] * sector))
            fh.seek(p["src_start"])
            with open(dst, "wb") as out:
                left = p["lba_count"] * sector
                while left:
                    chunk = fh.read(min(left, 8 << 20))
                    if not chunk:
                        raise ValueError("image ended early while extracting %s" % label)
                    out.write(chunk)
                    left -= len(chunk)
            p["file"] = fname
            if "rootfs" in label.lower():
                patch_rootfs(dst, log)
            program(p["dst_lba"], p["lba_count"], fname, label)
        bcount = len(backup) // sector
        program(last_lba - bcount + 1, bcount, names["backup"], "BackupGPT")

    with open(paths["xml"], "w", newline="\n") as out:
        out.write('<?xml version="1.0" ?>\n<data>\n')
        out.write("<!-- generated by robo-os qcom imageprep: %d -> %d byte sectors, disk %d LBAs -->\n"
                  % (src, sector, disk_sectors))
        out.write("\n".join(rows))
        out.write("\n</data>\n")
    with open(state_path, "w") as out:
        json.dump(state, out)
    log("prepared %s (rawprogram: %s)" % (image, paths["xml"]))
    return {"rawprogram0": paths["xml"], "state": state, "reused": False}
