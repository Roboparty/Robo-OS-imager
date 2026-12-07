# CIX CD8180 BIOS/OS flashing

CIX boards (Orange Pi 6 Plus / Radxa Orion O6, CD8180 "Sky1") have **no PC-side
USB flash tool**. Flashing = write a disk image to storage, then boot it.

## OS (robo-os / Linux)

Write the OS `.img` to SD/NVMe, then boot (this plugin `dd`s it; on Windows use
Write SD/USB).

## BIOS (SPI NOR) — bundled `opi6plus/`

Bundled BIOS-update payload for **Orange Pi 6 Plus** (from the board BSP
`orangepi-build/.../overlays_cix`):

| File | Role |
|------|------|
| `FlashUpdate.efi` | UEFI Shell app that writes the BIOS image to SPI NOR |
| `flash_bios.nsh` | UEFI Shell script |
| `BOOTX64.EFI` | UEFI boot environment (FAT32 ESP `EFI/BOOT/`) |

Flow: write `opi6plus_bios_image_for_linux_*.img` to USB/SD → power on →
**F2/ESC** → Boot Manager → UEFI Shell → `FlashUpdate.efi -f bios_v1.0.bin`.

The board-specific `bios_*.bin` (BIOS firmware) comes from the Orange Pi 6 Plus
BIOS download (General / Android), not bundled here.
