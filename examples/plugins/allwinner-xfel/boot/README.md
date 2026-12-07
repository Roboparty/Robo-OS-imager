# Allwinner boot binaries (FEL)

`xfel` speaks Allwinner's FEL (BootROM USB) protocol and **embeds its own
payloads in the executable** — there is no separate vendor boot binary to
bundle, and no U-Boot step is required. The "binary part" is the target image
itself (or a `u-boot-sunxi-with-spl.bin` when you want to FEL-boot U-Boot).

For SPI/eMMC writes that need a board-side driver, see the `allwinner-sunxi-fel`
plugin and its bundled `emmc-thunk.bin`.
