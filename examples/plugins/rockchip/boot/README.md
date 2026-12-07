# Rockchip boot materials (bundled)

`MiniLoaderAll.bin` — the assembled Rockchip maskrom miniloader (SDRAM init +
USB protocol), for RK3588 (Orange Pi 5 Plus). Loaded by `rkdeveloptool db`
before writing to eMMC/SD.

Source of the individual blobs: <https://github.com/rockchip-linux/rkbin>
(RK3588 `spl`/`ddr`/`bl31`/`bl32` assembled with `loaderimage` +
`RK3588MINIALL.ini`). The full rkbin tree is only needed to *rebuild* this
binary, so it is not bundled here — only the resulting miniloader is.
