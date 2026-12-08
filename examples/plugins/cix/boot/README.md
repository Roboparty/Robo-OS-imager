# CIX CD8180 / CD8160 BIOS & OS flashing

CIX boards (Orange Pi 6 Plus / Radxa Orion O6, CD8180 "Sky1"; P1S CD8160) have
**no PC-side USB flash tool**. Flashing = write a disk image to storage, then
boot it.

## OS (robo-os / Linux)

Write the OS `.img` to SD/NVMe, then boot (this plugin `dd`s it; on Windows use
Write SD/USB).

## BIOS (SPI NOR)

### `cd8180/` (P1 / Sky1)

From `cixtech/cix_opensource__release__edk2-non-osi` (`Platform/CIX/Sky1`):

| File | Role |
|---|---|
| `FlashUpdate.efi` | UEFI Shell app that writes the BIOS image to SPI NOR |
| `BurnImage.efi` | UEFI burner helper |
| `bootloader1.img` / `bootloader2.img` | BL1/BL2 firmware images |
| `ec_fw.bin` | embedded-controller firmware |
| `sfh_fw.bin` | secure firmware |
| `csu_pm_config.bin` | power-management config |

### `cd8160/` (P1S)

`bootloader1.img` / `bootloader2.img` / `sfh_fw.bin` from `Firmwares2/`.

### `opi6plus/` (Orange Pi 6 Plus BSP)

| File | Role |
|---|---|
| `FlashUpdate.efi` | UEFI Shell app that writes the BIOS image to SPI NOR |
| `flash_bios.nsh` | UEFI Shell script |
| `BOOTX64.EFI` | UEFI boot environment (FAT32 ESP `EFI/BOOT/`) |

Flow: write the BIOS image to USB/SD → power on → **F2/ESC** → Boot Manager →
UEFI Shell → `FlashUpdate.efi -f bios_v1.0.bin`.
