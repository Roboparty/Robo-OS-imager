# CIX CD8180 BIOS/OS flashing

CIX boards (Orange Pi 6 Plus / Radxa Orion O6, CD8180 "Sky1") have **no PC-side
USB flash tool**. Flashing is "write a disk image to storage, then boot it":

## OS (robo-os / Linux)

Write the OS `.img` to SD or NVMe, then boot. Use the imager's built-in
**Write SD/USB** on Windows, or this plugin's `dd` on Linux:

```bash
sudo dd if=robo-os_*.img of=/dev/nvme0n1 bs=4M oflag=sync
```

## BIOS (SPI NOR)

The BIOS update is a FAT32 image containing `FlashUpdate.efi` + `bios_*.bin` +
`EFI/BOOT/BOOTX64.EFI`:

1. Write `opi6plus_bios_image_for_linux_*.img` to a USB/SD (this plugin / dd).
2. Power on, press **F2/ESC** → *Boot Manager* → *UEFI Shell*.
3. `FSn:` → `cd bios_flash` → `FlashUpdate.efi -f bios_v1.0.bin`.
4. Board reboots with the new BIOS.

## Binary source

- BIOS + `FlashUpdate.efi`: `cixtech/bios` (fork: `wentywenty/bios`) and the
  Orange Pi 6 Plus BIOS download (General/Android BIOS).
- `make_bios_image` (build a FAT32 BIOS image) is in the board BSP
  (`orangepi-build/.../overlays_cix`).
