# 华为麒麟 Kirin

HiSilicon Kirin (phone/board) flashing uses **fastboot** (Huawei/HiSilicon
fastboot) — `fastboot flash <partition> <image>`.

Binary source: the device firmware package (boot/super/system/vendor/vbmeta,
dtbo, …). For low-level (VCOM/HiSilicon download) recovery, a vendor tool may be
required.

`SCAFFOLD`: verify partition map on the target device.
