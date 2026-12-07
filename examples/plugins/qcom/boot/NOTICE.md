# Qualcomm boot assets (bundled)

Firehose programmer + rawprogram/patch XML + nhlos firmware for the
Rubik Pi 3 (QCS6490, UFS). Source: <https://github.com/rubikpi-ai/boot-assets>
branch `qli2.1.1`.

`flasher.py` auto-discovers `prog_firehose_*.elf`, `rawprogram*.xml` and
`patch*.xml` in this directory and runs:

    qdl --storage ufs <firehose> <rawprograms...> <patches...>

## Excluded file

`devcfg_full.img` (≈160 MB, `devcfg_full` partition on UFS LUN 6) is **not
bundled**: it exceeds GitHub's 100 MB per-file hard limit. It is only needed
for a full factory-recovery flash of the nhlos boot chain (LUN 1–6). Normal
OS reflashing uses `qdl write-image` which writes LUN 0 only and does not touch
it. If you need it, fetch the original QLI FlatBuild or the boot-assets repo.

## Also required (not in this tree)

`rawprogram*.xml` references `efi.bin`, `dtb.bin` and `rootfs.img`, which come
from the matching Yocto `qcomflash` output (your robo-os build), not from the
boot-assets repo.
