# 华为昇腾 Ascend 310B (Atlas 200I DK A2)

Ascend 310B (Atlas 200I DK A2) runs from **SD card** (or eMMC via a USB U-disk).
Flash = write the OS image to SD.

## Tools
- **Ascend-devkit-imager** (Windows/macOS one-click SD imager) — recommended.
- **sdtool** / `make_sd_card.py` (Linux, from `Ascend-hdk-310b-sdk`):
  `sudo python3 make_sd_card.py local /dev/sdb`.
- Plain `dd` of a prepared `.img` (this plugin).

## Binary source
- OS image: Ubuntu 22.04 / OpenEuler from hiascend.com, or your robo-os
  `*_Ascend310b_*.img`.
- Firmware/driver/sdk: `Ascend-hdk-310b-*` packages (used to build the SD image).

eMMC flashing needs the `emmc-head` tool / a USB U-disk path (not plain SD).
