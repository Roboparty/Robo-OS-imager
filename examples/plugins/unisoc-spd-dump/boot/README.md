# 紫光 Unisoc boot binaries (bundled)

FDL (Firmware Download Loader) files for Spreadtrum/Unisoc SoCs, flashed by
`spd_dump` before the main image. From `ilyakurdyukov/spreadtrum_flash`
(release 1.20260403).

| File | Use |
|------|-----|
| `nor_fdl1.bin` | FDL1 for NOR/eMMC boot (generic) |
| `t117_fdl1.bin` | FDL1 for T117 (SC9863A / UMS9230 class) |

`spd_dump` command (Windows `spd_dump.exe`, native build in
`tools/windows/spd_dump/`):

```
spd_dump --wait 300 fdl nor_fdl1.bin 0x5500 \
         exec nor_fdl1.bin 0x5500 \
         fdl <fdl2.bin> 0x9efffe00 \
         ...
```

FDL2 and the partition images come from the device firmware package.
