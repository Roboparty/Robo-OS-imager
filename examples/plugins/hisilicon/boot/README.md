# 海思 HiSilicon

HiSilicon SoCs (hi3519/hi3559 camera SoCs, etc.) flash via **U-Boot fastboot**
(`fastboot flash <partition> <image>`) or the vendor **HiTool / hftool** over
USB/UART (config/XML driven).

This plugin drives fastboot; for the vendor HiTool XML flow use `generic-command`
with the `hftool` binary.

Binary source: the board's U-Boot + kernel + rootfs images (from the vendor SDK).

`SCAFFOLD`: verify partition map and whether the board exposes fastboot.
