#!/usr/bin/env python3
"""Turn a whole-disk GPT image into qdl rawprogram files for a Qualcomm disk.

The usual vendor package ships `rawprogram0.xml` where one entry writes the
entire disk image at sector 0. That only works when the image's sector size,
its partition table position and its total length all match the real device.
Distro images built for 512-byte sectors (NVMe/SD/VM) break that in two ways on
UFS/eMMC with 4096-byte logical sectors:

  * the GPT sits at byte 512, where the board's UEFI never looks;
  * the backup GPT is expected at the end of the *image*, which is not the end
    of the *disk*, so `AlternateLBA` ends up outside the device (some EDK2 builds
    then abort with `alloc magic is broken`).

This tool rewrites only the partition-table metadata and emits a rawprogram that
writes each partition payload straight out of the original image at its original
byte offset, with the backup GPT at the real end of the disk. Nothing is copied
and the payloads are untouched.

    python image_to_rawprogram.py DISK.img --disk-sectors N [--sector 4096]
                                     [--out-dir DIR] [--lun 0]

`--disk-sectors` is the target disk length in units of the target sector size;
read it from the board with:
    cat /sys/block/sda/size      # 512-byte units
and divide by (target_sector / 512).
"""

import argparse
import os
import struct
import sys
import zlib

GPT_SIG = b"EFI PART"
ENT_SIZE = 128


def die(msg):
    sys.stderr.write("error: " + msg + "\n")
    sys.exit(2)


def read_gpt(fh, sector):
    fh.seek(sector)
    header = fh.read(92)
    if len(header) < 92 or header[:8] != GPT_SIG:
        return None
    (revision,) = struct.unpack_from("<I", header, 8)
    (first_usable, last_usable) = struct.unpack_from("<QQ", header, 40)
    disk_guid = header[56:72]
    (entry_lba, count, size, _crc) = struct.unpack_from("<QIII", header, 72)
    if size < ENT_SIZE or count == 0:
        return None
    fh.seek(entry_lba * sector)
    entries = fh.read(count * size)
    if len(entries) != count * size:
        return None
    return {
        "revision": revision,
        "first_usable": first_usable,
        "last_usable": last_usable,
        "disk_guid": disk_guid,
        "count": count,
        "size": size,
        "entries": bytearray(entries),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("image")
    ap.add_argument("--disk-sectors", type=int, required=True,
                    help="target disk length in target-sector units")
    ap.add_argument("--sector", type=int, default=4096, choices=[512, 4096])
    ap.add_argument("--out-dir", default=".")
    ap.add_argument("--lun", type=int, default=0, help="physical_partition_number")
    ap.add_argument("--split-out", metavar="DIR",
                    help="extract each partition payload to DIR/<label>.img and reference those "
                         "files from the rawprogram (file_sector_offset=0). Use this when the "
                         "flasher ignores file_sector_offset (QDL 2.8 truncates such entries).")
    ap.add_argument("--trim-tail", action="store_true",
                    help="round a partition end that is off the target sector boundary down to "
                         "it (drops a sub-sector tail, which no filesystem can use)")
    args = ap.parse_args()

    size = os.path.getsize(args.image)
    with open(args.image, "rb") as fh:
        src = None
        for cand in (512, 4096):
            gpt = read_gpt(fh, cand)
            if gpt:
                src, gpt = cand, gpt
                break
        if not src:
            die("no GPT at offset 512 or 4096 in " + args.image)

        if args.sector % src:
            die("target sector size %d is not a multiple of the image's %d" % (args.sector, src))
        ratio = args.sector // src

        disk_sectors = args.disk_sectors
        last_lba = disk_sectors - 1
        ent_sectors = (gpt["count"] * gpt["size"] + args.sector - 1) // args.sector
        backup_ent_lba = last_lba - ent_sectors
        first_usable = 2 + ent_sectors
        last_usable = backup_ent_lba - 1

        entries = bytearray(gpt["entries"])
        parts = []
        for i in range(gpt["count"]):
            off = i * gpt["size"]
            if entries[off:off + 16] == b"\0" * 16:
                continue
            first, last = struct.unpack_from("<QQ", entries, off + 32)
            if first % ratio:
                die("partition %d (%d..%d) does not start on a %d-byte boundary; it cannot be"
                    " mapped to %d-byte sectors without moving data"
                    % (i, first, last, args.sector, args.sector))
            if (last + 1) % ratio:
                # The last partition often ends on a sector size the image was built
                # for (e.g. 512) rather than the target. A filesystem cannot use a
                # sub-block tail, so --trim-tail rounds the end down to the boundary.
                if not args.trim_tail:
                    die("partition %d (%d..%d) ends off a %d-byte boundary; pass --trim-tail to"
                        " round the end down (drops %d bytes of tail)"
                        % (i, first, last, args.sector, (last + 1) % ratio * src))
                sys.stderr.write("note: partition %d (%s) end rounded down from LBA %d to %d"
                                 " (drops %d bytes)\n"
                                 % (i, gpt["entries"][off + 56:off + 128].decode("utf-16-le", "replace")
                                    .rstrip("\0"), last, (last + 1) // ratio * ratio - 1,
                                    (last + 1) % ratio * src))
                last = (last + 1) // ratio * ratio - 1
            nfirst = first // ratio
            nlast = (last + 1) // ratio - 1
            if nfirst < first_usable or nlast > last_usable:
                die("partition %d (%d..%d) falls outside the usable range %d..%d of a %d-sector disk"
                    % (i, nfirst, nlast, first_usable, last_usable, disk_sectors))
            struct.pack_into("<QQ", entries, off + 32, nfirst, nlast)
            name = gpt["entries"][off + 56:off + 128].decode("utf-16-le", "replace").rstrip("\0")
            parts.append({
                "index": i,
                "name": name,
                "src_start": first * src,          # byte offset in the image
                "dst_lba": nfirst,
                "lba_count": nlast - nfirst + 1,
            })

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

    os.makedirs(args.out_dir, exist_ok=True)

    # --- primary GPT blob: protective MBR + header + entries ---
    primary = bytearray((1 + 1 + ent_sectors) * args.sector)
    primary[446 + 4] = 0xEE
    struct.pack_into("<I", primary, 446 + 8, 1)
    # Protective MBR expresses the cover length in 512-byte LBA units, always.
    struct.pack_into("<I", primary, 446 + 12,
                     min(disk_sectors * args.sector // 512 - 1, 0xFFFFFFFF))
    primary[510], primary[511] = 0x55, 0xAA
    primary[args.sector:args.sector + 92] = header(1, last_lba, 2)
    primary[2 * args.sector:2 * args.sector + len(entries)] = bytes(entries)

    # --- backup GPT blob: entries + header ---
    backup = bytearray((ent_sectors + 1) * args.sector)
    backup[0:len(entries)] = bytes(entries)
    backup[ent_sectors * args.sector:ent_sectors * args.sector + 92] = header(
        last_lba, 1, backup_ent_lba)

    primary_path = os.path.join(args.out_dir, "gpt_primary%d.bin" % args.lun)
    backup_path = os.path.join(args.out_dir, "gpt_backup%d.bin" % args.lun)
    with open(primary_path, "wb") as fh:
        fh.write(primary)
    with open(backup_path, "wb") as fh:
        fh.write(backup)

    image_name = os.path.basename(args.image)
    rows = []

    def program(start, count, file_off_sectors, filename, label):
        rows.append(
            '  <program start_sector="%d" size_in_KB="%.1f" physical_partition_number="%d" '
            'partofsingleimage="false" file_sector_offset="%d" num_partition_sectors="%d" '
            'readbackverify="false" filename="%s" sparse="false" start_byte_hex="0x%x" '
            'SECTOR_SIZE_IN_BYTES="%d" label="%s"/>'
            % (start, count * args.sector / 1024.0, args.lun, file_off_sectors, count,
               filename, start * args.sector, args.sector, label))

    if args.split_out:
        os.makedirs(args.split_out, exist_ok=True)
        with open(args.image, "rb") as src_fh:
            for p in parts:
                safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in (p["name"] or "part"))
                out_name = "%s.img" % safe
                out_path = os.path.join(args.split_out, out_name)
                remaining = p["lba_count"] * args.sector
                src_fh.seek(p["src_start"])
                with open(out_path, "wb") as dst:
                    while remaining:
                        chunk = src_fh.read(min(remaining, 8 << 20))
                        if not chunk:
                            die("%s ended early while extracting %s" % (args.image, p["name"]))
                        dst.write(chunk)
                        remaining -= len(chunk)
                p["filename"] = out_name
                p["file_off_sectors"] = 0
                print("  extracted %-24s %d bytes" % (out_name, os.path.getsize(out_path)))
    else:
        for p in parts:
            p["filename"] = image_name
            p["file_off_sectors"] = p["src_start"] // args.sector

    program(0, len(primary) // args.sector, 0, os.path.basename(primary_path), "PrimaryGPT")
    for p in parts:
        program(p["dst_lba"], p["lba_count"], p["file_off_sectors"],
                p["filename"], p["name"] or ("part%d" % p["index"]))
    program(backup_ent_lba, len(backup) // args.sector, 0,
            os.path.basename(backup_path), "BackupGPT")

    xml_path = os.path.join(args.out_dir, "rawprogram%d.xml" % args.lun)
    with open(xml_path, "w", newline="\n") as fh:
        fh.write('<?xml version="1.0" ?>\n<data>\n')
        fh.write("<!-- generated by tools/qualcomm/image_to_rawprogram.py: image sector"
                 " %d -> %d, disk %d LBAs -->\n" % (src, args.sector, disk_sectors))
        fh.write("\n".join(rows))
        fh.write("\n</data>\n")

    total = sum(p["lba_count"] for p in parts) * args.sector
    print("%s -> %s" % (args.image, xml_path))
    print("  image sector %d -> %d, disk %d LBAs (%d bytes)"
          % (src, args.sector, disk_sectors, disk_sectors * args.sector))
    print("  payload %.1f MiB, backup GPT at LBA %d (alternate of LBA 1)" %
          (total / 1048576.0, last_lba))
    for p in parts:
        print("  %-12s -> LBA %9d .. %9d  (%d sectors, %s @ %d)"
              % (p["name"], p["dst_lba"], p["dst_lba"] + p["lba_count"] - 1,
                 p["lba_count"], p["filename"], p["file_off_sectors"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
