# Orange Pi RV2 (SpacemiT K1 / Ky X1) boot binaries

K1 firmware, flashed to eMMC via U-Boot fastboot (see `flasher.py`). Drop these
here (or point the `package` field at a Bianbu/K1 package dir) to make the
plugin self-contained (the mandatory "binary part").

| File | Partition | Role |
|------|-----------|------|
| `FSBL.bin` | `fsbl` / BROM stage | First-stage boot loader (DDR init) — also used for `fastboot stage` |
| `u-boot.itb` | `uboot` / BROM stage | U-Boot (FIT image) |
| `fw_dynamic.itb` (or `opensbi.itb`) | `opensbi` | OpenSBI |
| `bootfs.img` | `bootfs` | boot partition (kernel + dtb) |
| `rootfs.ext4` (or robo-os `.img`) | `rootfs` | root filesystem |
| `partition_universal.json` | `gpt` | GPT layout |
| `bootinfo_emmc.bin` | `bootinfo` | boot medium descriptor (embedded in U-Boot for eMMC) |
| `env.bin` | `env` | U-Boot environment |

## Source

**Fully open source** (SpacemiT `spacemit-com` org on GitHub):

| Repo | Builds |
|------|--------|
| `spacemit-com/buildroot` (+ `buildroot-ext`) | FSBL.bin, bootfs.img, rootfs.ext4, partition_universal.json |
| `spacemit-com/uboot-2022.10` | u-boot.itb (vendor U-Boot 2022.10ky) |
| `spacemit-com/opensbi` | fw_dynamic.itb / opensbi.itb |

`spacemit-com/K3-Ubuntu-Images` confirms the same **fastboot** flashing flow this
plugin uses. Forked copies: `wentywenty/buildroot`, `wentywenty/uboot-2022.10`,
`wentywenty/opensbi`.

The vendor U-Boot + OpenSBI live in **SPI-NOR**; only the fastboot-flashed
partitions above go to eMMC.

## Flow

Put the board in BROM-Fastboot (hold **FEL** + tap **RESET**), then run the
plugin. It stages FSBL → U-Boot, then flashes GPT + partitions over
`fastboot flash`.
