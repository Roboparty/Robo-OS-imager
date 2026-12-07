# Orange Pi RV2 (SpacemiT K1 / Ky X1) boot binaries

K1 firmware, flashed to eMMC via U-Boot fastboot (see `flasher.py`).

## Bundled here (`rv2/`) — from the Orange Pi RV2 Ubuntu image

Extracted from `Orangepirv2_1.0.0_ubuntu_noble_server_linux6.6.63.img`
(`/usr/lib/linux-u-boot-current-orangepirv2_1.0.0_riscv64/`):

| File | Role |
|------|------|
| `FSBL.bin` | First-stage boot loader (DDR init) — `fastboot stage` |
| `u-boot-opensbi.itb` | combined U-Boot + OpenSBI FIT image — `fastboot stage` |
| `bootinfo_sd.bin` / `bootinfo_emmc.bin` / `bootinfo_spinor.bin` | boot medium descriptor (80 bytes, offset 0) |
| `u-boot-env-default.bin` | default U-Boot environment |

The vendor U-Boot + OpenSBI live in **SPI-NOR / the boot area**; only the
fastboot-flashed partitions go to eMMC. `partition_universal.json` is not in the
vendor image — use the SpacemiT `buildroot` layout, or write the full SD `.img`.

## Flow

Put the board in BROM-Fastboot (hold **FEL** + tap **RESET**), then run the
plugin: `fastboot stage FSBL.bin` → `continue` → `fastboot stage
u-boot-opensbi.itb` → `continue`, then flash partitions.

## Source

`spacemit-com/buildroot` / `uboot-2022.10` / `opensbi` (forked), or the Orange
Pi RV2 Ubuntu image (`Orangepirv2_*_ubuntu_noble_*`).
