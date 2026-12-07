# 小米 Xiaomi

Xiaomi devices/boards use **fastboot** (Qualcomm/Snapdragon) and, for brick
recovery, **Qualcomm EDL (9008)** via `qdl`/`edl`.

- Normal flash: bootloader fastboot → `fastboot flash <partition> <image>`.
- Brick/EDL: the `qcom` / `qcom-edl` plugins.

Binary source: the device's firmware package (`boot.img`, `super.img`, `dtbo`,
`vbmeta`, …), from Xiaomi's official firmware or a custom build.
