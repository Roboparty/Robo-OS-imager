# NXP i.MX boot binaries (needed)

`uuu` (Universal Update Utility) flashes i.MX boards over USB SDP/Serial
Download. The **binary part** is board-specific and comes from the board BSP —
there is no universal bin repo.

| File | Role |
|------|------|
| `imx-boot` / `flash.bin` (i.MX8/9) or `u-boot.imx` (i.MX6/7) | bootloader |
| `zImage` / `Image` | kernel |
| `<board>.dtb` | device tree |
| `rootfs` (`.wic` / `.sdcard` / `.tar`) | filesystem |
| `<script>.uuu` / `.lst` | uuu command script |

## Flow

`uuu flash.bin` (run U-Boot) or `uuu -b emmc_all imx-boot <rootfs.wic>`.

## Source

- NXP i.MX Yocto BSP (`nxp-imx/meta-imx`, fork: `wentywenty/meta-imx`) build
  output (`imx-boot`, `zImage`, `*.dtb`, `*.wic`).
- Or the board vendor BSP / NXP demo image (needs the specific board: i.MX8M
  Plus / Quad / Mini / Nano, i.MX93, i.MX95 …).

Pick the board → drop its `imx-boot` + `zImage` + `dtb` here.
