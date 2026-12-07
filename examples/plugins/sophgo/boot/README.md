# Sophgo / CVITEK (算能) firmware + flashing

Chips: CV180x / CV181x / SG200x (Milk-V Duo, LubanCat, SG2002). Two paths:

## USB download (`usb_dl` / CviBurn CLI)

Tool: `usb_dl.exe` (from `CviBurn_v2.0_cli_windows` / BSP `build/tools/cv181x/usb_dl/`).

```bat
usb_dl.exe -s linux -c cv181x -i .\soc_cv1812h_..._emmc
```

Hold the board's **KEY** button, plug USB-C, release when download starts.

## SD card

Write `sophpi-duo-*.img` to SD (`dd` / the imager's Write SD/USB), or drop the
extracted `upgrade.zip` (`boot.*`, `rootfs.*`, `partition_*_sdcard.xml`,
`fip.bin`, `META/`) on a FAT32 card and boot — it auto-flashes.

## Binary source

- Firmware: `sophgo` SDK / BSP `install/…/upgrade.zip` (`fip.bin`, `boot.*`,
  `rootfs.*`), `sophgo/bootloader-riscv`, `sophgo/u-boot-2021.10`,
  `KennethLiu61/sg200x-build` (SDK build tree).
- Docs: `doc.sophgo.com/cvitek-develop-docs`.
