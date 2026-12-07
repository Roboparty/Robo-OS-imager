# Sophgo / CVITEK (算能) firmware + flashing

Chips: CV180x / CV181x / SG200x (Milk-V Duo, LubanCat, SG2002). Two paths:

## USB download (`usb_dl` / CviBurn CLI)

`usb_dl.exe` (from `CviBurn_v2.0_cli_windows` / BSP `build/tools/cv181x/usb_dl/`):

```bat
usb_dl.exe -s linux -c cv181x -i .\soc_cv1812h_..._emmc
```

Hold the board's **KEY** button, plug USB-C, release when download starts.

## Bundled here (`duo/`) — Milk-V Duo (SG2002)

Extracted from the Milk-V Duo SD image boot partition (`milkv-duo/duo-buildroot-sdk-v2`
v2.0.1):

| File | Role |
|------|------|
| `fip.bin` | FSBL + OpenSBI + U-Boot (FIP image) |
| `boot.sd` | kernel boot image |

## SD card

Write `sophpi-duo-*.img` to SD (dd / Write SD/USB), or drop the extracted
`upgrade.zip` on a FAT32 card and boot (auto-flashes).

## Source

Firmware: `sophgo` SDK / BSP `install/…/upgrade.zip`;
`milkv-duo/duo-buildroot-sdk-v2` (releases); `sophgo/bootloader-riscv`,
`spacemit`-style `u-boot`. Docs: `doc.sophgo.com/cvitek-develop-docs`.
