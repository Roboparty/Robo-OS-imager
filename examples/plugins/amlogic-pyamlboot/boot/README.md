# Amlogic boot binaries (bundled)

Prebuilt U-Boot boot images per Amlogic board, taken from
`https://github.com/superna9999/pyamlboot` (`files/<board>/`). `boot-g12.py`
loads one of these over the Amlogic USB BootROM to bring up U-Boot.

| Board dir | Files |
|-----------|-------|
| `odroid-n2`, `odroid-c4`, `khadas-vim3`, `khadas-vim3l`, `u200`, `sei510`, `sei610` | `u-boot.bin` |
| `khadas-vim`, `khadas-vim2`, `libretech-*`, `p212`, `p241`, `q200`, `s400` | `u-boot.bin.usb.bl2` + `u-boot.bin.usb.tpl` |

Pass one as the image, e.g. `boot/odroid-n2/u-boot.bin`; the tool is
`boot-g12.py` (pip install pyamlboot).

These cover most S905/S905X/S912/G12A/G12B boards (Odroid, Khadas VIM, LibreTech,
Amlogic reference P212/P241/Q200/S400, SEI510/610).
