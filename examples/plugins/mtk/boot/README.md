# MTK boot binaries (bundled)

`lk.bin` — MediaTek Little Kernel Download Agent (fastboot-compatible), used to
bring the BROM into DA mode for eMMC/UFS writes. Same binary as the
`mtk-genio` plugin (Radxa X8390 / MT8390, Genio 700).

| Path | Board |
|------|-------|
| `x8390/lk.bin` | Radxa X8390 (MT8390 / Genio 700) |

Source mirror: <https://github.com/wentywenty/mtkbin>. The `libdram.a` /
`libbase.a` build inputs are not needed at flash time and are not bundled.
