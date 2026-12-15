#!/usr/bin/env python3
"""Self-checks for the Qualcomm tooling (no third-party test deps).

    python tests/test_qualcomm_tools.py

Covers:
  * tools/qualcomm/gpt_sector_convert.py -- 512 <-> 4096 GPT rewrite, backup GPT
    placement, alignment refusal, no-room-for-backup case.
  * examples/plugins/qcom/flasher.py sector_layout_problems() -- the pre-flight
    check that stops a 512-byte-sector disk image from being written to 4K UFS
    (the failure mode that stalls Rubik Pi 3 after "UEFI End").
"""

import importlib.util
import os
import struct
import subprocess
import sys
import tempfile
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONVERT = os.path.join(ROOT, "tools", "qualcomm", "gpt_sector_convert.py")
IMAGE2RAW = os.path.join(ROOT, "tools", "qualcomm", "image_to_rawprogram.py")
FLASHER = os.path.join(ROOT, "examples", "plugins", "qcom", "flasher.py")
IMAGEPREP = os.path.join(ROOT, "examples", "plugins", "qcom", "imageprep.py")


def load_imageprep():
    spec = importlib.util.spec_from_file_location("qcom_imageprep", IMAGEPREP)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

ENT_COUNT, ENT_SIZE = 128, 128


def build_gpt_image(path, sector, nlba, parts):
    """Write a minimal whole-disk image with a primary + backup GPT."""
    size = nlba * sector
    data = bytearray(size)
    data[446 + 4] = 0xEE
    struct.pack_into("<I", data, 446 + 8, 1)
    struct.pack_into("<I", data, 446 + 12, nlba - 1)
    data[510], data[511] = 0x55, 0xAA

    ents = bytearray(ENT_COUNT * ENT_SIZE)
    for i, (name, first, last) in enumerate(parts):
        off = i * ENT_SIZE
        ents[off:off + 16] = bytes([0x11] * 16)
        struct.pack_into("<QQQ", ents, off + 32, first, last, 0)
        encoded = name.encode("utf-16-le")
        ents[off + 56:off + 56 + len(encoded)] = encoded
    ent_bytes = len(ents)
    ent_secs = (ent_bytes + sector - 1) // sector
    ent_crc = zlib.crc32(bytes(ents)) & 0xFFFFFFFF

    def header(my_lba, alt_lba, ent_lba, first_usable, last_usable):
        h = bytearray(92)
        h[0:8] = b"EFI PART"
        struct.pack_into("<IIII", h, 8, 0x00010000, 92, 0, 0)
        struct.pack_into("<QQQQ", h, 24, my_lba, alt_lba, first_usable, last_usable)
        h[56:72] = bytes([0xAA] * 16)
        struct.pack_into("<QIII", h, 72, ent_lba, ENT_COUNT, ENT_SIZE, ent_crc)
        struct.pack_into("<I", h, 16, zlib.crc32(bytes(h)) & 0xFFFFFFFF)
        return bytes(h)

    first_usable = 2 + ent_secs
    last_usable = nlba - 1 - ent_secs - 1
    data[sector:sector + 92] = header(1, nlba - 1, 2, first_usable, last_usable)
    data[2 * sector:2 * sector + ent_bytes] = ents
    backup_ent_lba = nlba - 1 - ent_secs
    data[backup_ent_lba * sector:backup_ent_lba * sector + ent_bytes] = ents
    data[(nlba - 1) * sector:(nlba - 1) * sector + 92] = header(
        nlba - 1, 1, backup_ent_lba, first_usable, last_usable)
    with open(path, "wb") as fh:
        fh.write(data)
    return size


def read_gpt(path, sector):
    """Parse and CRC-verify the primary GPT; optionally the backup."""
    with open(path, "rb") as fh:
        fh.seek(sector)
        hdr = fh.read(92)
        assert hdr[:8] == b"EFI PART", "no GPT at byte %d of %s" % (sector, path)
        stored = struct.unpack_from("<I", hdr, 16)[0]
        tmp = bytearray(hdr)
        struct.pack_into("<I", tmp, 16, 0)
        assert stored == zlib.crc32(bytes(tmp)) & 0xFFFFFFFF, "header CRC mismatch"
        my_lba, alt_lba, _, _ = struct.unpack_from("<QQQQ", hdr, 24)
        ent_lba, nent, esz, ent_crc = struct.unpack_from("<QIII", hdr, 72)
        fh.seek(ent_lba * sector)
        ents = fh.read(nent * esz)
        assert ent_crc == zlib.crc32(ents) & 0xFFFFFFFF, "entries CRC mismatch"
        assert my_lba == 1, "MyLBA is %d" % my_lba
        parts = []
        for i in range(nent):
            off = i * esz
            if ents[off:off + 16] == b"\0" * 16:
                continue
            first, last = struct.unpack_from("<QQ", ents, off + 32)
            name = ents[off + 56:off + 128].decode("utf-16-le").rstrip("\0")
            parts.append((name, first, last))
        if alt_lba:
            ent_secs = (nent * esz + sector - 1) // sector
            fh.seek(alt_lba * sector)
            assert fh.read(8) == b"EFI PART", "no backup header at LBA %d" % alt_lba
            fh.seek((alt_lba - ent_secs) * sector)
            assert fh.read(nent * esz) == ents, "backup entries differ"
        fh.seek(510)
        assert fh.read(2) == b"\x55\xaa", "protective MBR signature missing"
        return parts, alt_lba


def run_convert(image, to):
    return subprocess.run([sys.executable, CONVERT, image, "--to", str(to), "--in-place"],
                          capture_output=True, text=True)


def load_flasher():
    spec = importlib.util.spec_from_file_location("qcom_flasher", FLASHER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_convert_512_to_4096(tmp):
    img = os.path.join(tmp, "disk-512.img")
    build_gpt_image(img, 512, 16384,
                    [("efi", 2048, 4095), ("rootfs", 4096, 12287)])
    result = run_convert(img, 4096)
    assert result.returncode == 0, result.stderr
    parts, alt = read_gpt(img, 4096)
    assert parts == [("efi", 256, 511), ("rootfs", 512, 1535)], parts
    assert alt == 2047, alt


def test_convert_round_trip(tmp):
    img = os.path.join(tmp, "round-trip.img")
    build_gpt_image(img, 4096, 2048,
                    [("efi", 256, 511), ("rootfs", 512, 1535)])
    assert run_convert(img, 512).returncode == 0
    parts, _ = read_gpt(img, 512)
    assert parts == [("efi", 2048, 4095), ("rootfs", 4096, 12287)], parts


def test_convert_unaligned_is_refused(tmp):
    img = os.path.join(tmp, "unaligned.img")
    build_gpt_image(img, 512, 16384,
                    [("efi", 2048, 4095), ("rootfs", 4096, 12286)])
    result = run_convert(img, 4096)
    assert result.returncode == 2, result.returncode
    assert "not 4096-byte aligned" in result.stderr, result.stderr


def test_convert_without_backup_room(tmp):
    img = os.path.join(tmp, "tight.img")
    build_gpt_image(img, 512, 16384,
                    [("efi", 2048, 4095), ("rootfs", 4096, 16375)])
    result = run_convert(img, 4096)
    assert result.returncode == 0, result.stderr
    assert "no room for a backup GPT" in result.stderr, result.stderr
    parts, alt = read_gpt(img, 4096)
    assert parts == [("efi", 256, 511), ("rootfs", 512, 2046)], parts
    assert alt == 0, alt


def _rawprogram(directory, image_name, sector):
    path = os.path.join(directory, "rawprogram0.xml")
    with open(path, "w") as fh:
        fh.write('<data>\n<program start_sector="0" '
                 'SECTOR_SIZE_IN_BYTES="%d" filename="%s" label="disk"/>\n</data>\n'
                 % (sector, image_name))
    return path


def test_flasher_rejects_512_layout(tmp):
    image = os.path.join(tmp, "robo-os.img")
    build_gpt_image(image, 512, 16384,
                    [("efi", 2048, 4095), ("rootfs", 4096, 12287)])
    xml = _rawprogram(tmp, "robo-os.img", 4096)
    problems = load_flasher().sector_layout_problems([xml])
    assert len(problems) == 1, problems
    assert "512-byte-sector disk image" in problems[0], problems[0]
    assert "gpt_sector_convert.py" in problems[0], problems[0]


def test_flasher_accepts_matching_layout(tmp):
    image = os.path.join(tmp, "ubuntu.img")
    build_gpt_image(image, 4096, 2048,
                    [("efi", 256, 511), ("rootfs", 512, 1535)])
    xml = _rawprogram(tmp, "ubuntu.img", 4096)
    assert load_flasher().sector_layout_problems([xml]) == []


def test_flasher_ignores_partition_payloads(tmp):
    """Only offset-0 whole-disk entries are checked; per-partition writes are not."""
    payload = os.path.join(tmp, "xbl_a0.bin")
    with open(payload, "wb") as fh:
        fh.write(b"\x00" * 4096)
    path = os.path.join(tmp, "rawprogram1.xml")
    with open(path, "w") as fh:
        fh.write('<data>\n<program start_sector="6" SECTOR_SIZE_IN_BYTES="4096" '
                 'filename="xbl_a0.bin" label="xbl_a"/>\n</data>\n')
    assert load_flasher().sector_layout_problems([path]) == []


def test_image_to_rawprogram(tmp):
    """A 512-byte-sector disk image becomes a 4K rawprogram sized to the real disk."""
    image = os.path.join(tmp, "disk512.img")
    build_gpt_image(image, 512, 16384,
                    [("efi", 2048, 4095), ("rootfs", 4096, 12287)])
    disk_sectors = 4096  # 16 MiB of 4K sectors: much bigger than the 8 MiB image
    result = subprocess.run(
        [sys.executable, IMAGE2RAW, image, "--disk-sectors", str(disk_sectors),
         "--sector", "4096", "--out-dir", tmp], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr

    with open(os.path.join(tmp, "gpt_primary0.bin"), "rb") as fh:
        primary = fh.read()
    with open(os.path.join(tmp, "gpt_backup0.bin"), "rb") as fh:
        backup = fh.read()
    assert primary[510:512] == b"\x55\xaa", "protective MBR signature missing"
    assert struct.unpack_from("<I", primary, 446 + 12)[0] == (disk_sectors * 4096) // 512 - 1

    hdr = primary[4096:4096 + 92]
    assert hdr[:8] == b"EFI PART"
    stored = struct.unpack_from("<I", hdr, 16)[0]
    tmp_hdr = bytearray(hdr)
    struct.pack_into("<I", tmp_hdr, 16, 0)
    assert stored == zlib.crc32(bytes(tmp_hdr)) & 0xFFFFFFFF, "primary header CRC"
    my_lba, alt_lba = struct.unpack_from("<QQ", hdr, 24)
    ent_lba, nent, esz, ent_crc = struct.unpack_from("<QIII", hdr, 72)
    assert (my_lba, alt_lba) == (1, disk_sectors - 1), (my_lba, alt_lba)
    ents = primary[ent_lba * 4096:ent_lba * 4096 + nent * esz]
    assert ent_crc == zlib.crc32(ents) & 0xFFFFFFFF, "primary entries CRC"

    # backup entries identical, backup header points back at LBA 1
    assert backup[:nent * esz] == ents, "backup entries differ"
    bhdr = backup[nent * esz:nent * esz + 92]
    b_my, b_alt = struct.unpack_from("<QQ", bhdr, 24)
    assert (b_my, b_alt) == (disk_sectors - 1, 1), (b_my, b_alt)

    parts = []
    for i in range(nent):
        off = i * esz
        if ents[off:off + 16] == b"\0" * 16:
            continue
        first, last = struct.unpack_from("<QQ", ents, off + 32)
        name = ents[off + 56:off + 128].decode("utf-16-le").rstrip("\0")
        parts.append((name, first, last))
    assert parts == [("efi", 256, 511), ("rootfs", 512, 1535)], parts

    with open(os.path.join(tmp, "rawprogram0.xml")) as fh:
        xml = fh.read()
    # payloads are read straight out of the source image at their original byte offsets
    assert 'start_sector="256"' in xml and 'file_sector_offset="256"' in xml, xml   # efi
    assert 'start_sector="512"' in xml and 'file_sector_offset="512"' in xml, xml   # rootfs
    assert 'label="PrimaryGPT"' in xml and 'label="BackupGPT"' in xml, xml
    assert 'filename="disk512.img"' in xml, xml


def test_image_to_rawprogram_split(tmp):
    """--split-out writes standalone payloads; qdl then needs no file_sector_offset."""
    image = os.path.join(tmp, "disk512.img")
    build_gpt_image(image, 512, 16384,
                    [("efi", 2048, 4095), ("rootfs", 4096, 12287)])
    parts_dir = os.path.join(tmp, "parts")
    result = subprocess.run(
        [sys.executable, IMAGE2RAW, image, "--disk-sectors", "4096", "--sector", "4096",
         "--out-dir", tmp, "--split-out", parts_dir], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr

    with open(image, "rb") as fh:
        fh.seek(2048 * 512)
        want_efi = fh.read(256 * 4096)
        fh.seek(4096 * 512)
        want_rootfs = fh.read(1024 * 4096)
    with open(os.path.join(parts_dir, "efi.img"), "rb") as fh:
        got_efi = fh.read()
    with open(os.path.join(parts_dir, "rootfs.img"), "rb") as fh:
        got_rootfs = fh.read()
    assert got_efi == want_efi, "efi payload differs from the image slice"
    assert got_rootfs == want_rootfs, "rootfs payload differs from the image slice"

    with open(os.path.join(tmp, "rawprogram0.xml")) as fh:
        xml = fh.read()
    assert 'file_sector_offset="0"' in xml, xml
    assert 'filename="efi.img"' in xml and 'filename="rootfs.img"' in xml, xml
    assert 'filename="disk512.img"' not in xml, xml


def test_image_to_rawprogram_refuses_unaligned(tmp):
    image = os.path.join(tmp, "unaligned.img")
    build_gpt_image(image, 512, 16384,
                    [("efi", 2048, 4095), ("rootfs", 4096, 12286)])
    result = subprocess.run(
        [sys.executable, IMAGE2RAW, image, "--disk-sectors", "4096",
         "--sector", "4096", "--out-dir", tmp], capture_output=True, text=True)
    assert result.returncode == 2, result.returncode
    assert "ends off a 4096-byte boundary" in result.stderr, result.stderr
    assert "--trim-tail" in result.stderr, result.stderr


def test_image_to_rawprogram_trim_tail(tmp):
    """--trim-tail rounds an off-boundary partition end down (e.g. 512-sector image)."""
    img = os.path.join(tmp, "tail.img")
    build_gpt_image(img, 512, 16384,
                    [("efi", 2048, 4095), ("rootfs", 4096, 12286)])
    result = subprocess.run(
        [sys.executable, IMAGE2RAW, img, "--disk-sectors", "4096", "--sector", "4096",
         "--out-dir", tmp, "--trim-tail"], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "rounded down" in result.stderr, result.stderr
    with open(os.path.join(tmp, "rawprogram0.xml")) as fh:
        xml = fh.read()
    # rootfs 4096..12286 -> end rounded down to 12280 -> 4K LBAs 512..1534 = 1023 sectors
    assert 'start_sector="512"' in xml and 'num_partition_sectors="1023"' in xml, xml


def test_imageprep_converts_and_emits(tmp):
    """imageprep turns a 512-byte-sector whole-disk image into a 4K rawprogram."""
    img = os.path.join(tmp, "disk512.img")
    build_gpt_image(img, 512, 16384,
                    [("efi", 2048, 4095), ("rootfs", 4096, 12286)])
    out = os.path.join(tmp, "flat")
    os.makedirs(out)
    mod = load_imageprep()
    res = mod.prepare(img, out, disk_sectors=4096)
    assert res["reused"] is False
    with open(res["rawprogram0"]) as fh:
        xml = fh.read()
    assert 'filename="prep_gpt_primary0.bin"' in xml, xml
    assert 'filename="prep_efi.img"' in xml and 'start_sector="256"' in xml, xml
    # rootfs 4096..12286 -> end rounded to 12280 -> 1023 4K sectors at LBA 512
    assert 'filename="prep_rootfs.img"' in xml and 'num_partition_sectors="1023"' in xml, xml
    assert 'label="BackupGPT"' in xml, xml

    prim = open(os.path.join(out, "prep_gpt_primary0.bin"), "rb").read()
    assert prim[510:512] == b"\x55\xaa"
    assert prim[4096:4104] == b"EFI PART"
    assert open(os.path.join(out, "prep_efi.img"), "rb").read() == \
        open(img, "rb").read()[2048 * 512:4096 * 512]
    assert open(os.path.join(out, "prep_rootfs.img"), "rb").read() == \
        open(img, "rb").read()[4096 * 512:(4096 + 1023 * 8) * 512]

    res2 = mod.prepare(img, out, disk_sectors=4096)
    assert res2["reused"] is True


def test_imageprep_minimal_grub_cfg(tmp):
    mod = load_imageprep()
    cfg = mod.minimal_grub_cfg("uuid-x", "vmlinuz-1", "initrd.img-1").decode()
    assert "devicetree" not in cfg and "save_env" not in cfg and "recordfail" not in cfg
    assert "linux /boot/vmlinuz-1 root=UUID=uuid-x" in cfg
    assert "initrd /boot/initrd.img-1" in cfg
    assert "search --no-floppy --fs-uuid --set=root uuid-x" in cfg


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for test in tests:
        with tempfile.TemporaryDirectory() as tmp:
            try:
                test(tmp)
                print("pass  " + test.__name__)
            except AssertionError as exc:
                failed += 1
                print("FAIL  %s: %s" % (test.__name__, exc))
    print("\n%d/%d passed" % (len(tests) - failed, len(tests)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
