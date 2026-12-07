# TI AM62x boot binaries (bundled)

K3 boot chain for AM62x (BeaglePlay / SK-AM62), downloaded over USB DFU in this
order by `flasher.py`:

| File | Purpose |
|------|---------|
| `tiboot3.bin` | R5 SPL (DDR init + TI-SCI, signed for the SoC) |
| `tispl.bin`   | A53 SPL + ATF (ARM Trusted Firmware) |
| `u-boot.img`  | U-Boot proper |

## Where they come from

These are board-specific and signed; source them from one of:

1. **The board's Armbian image** — `flasher.py` auto-extracts them (7z), so
   they normally don't need to be bundled here.
2. **TI Processor SDK / Yocto** (`tisdk-*-am62xx` or the Yocto `boot` output).
3. **U-Boot + ATF + ti-linux-firmware build** (`make am62x_evm_a53_defconfig`,
   plus `ti-linux-firmware` for the TI-SCI `tiboot3.bin`).

Drop the three files in this directory to make the plugin self-contained (the
"binary part" of the mandatory tool + binary pair). Without them the plugin
still works by extracting from the image at flash time.

## Verification

The DFU alt setting (`-a bootloader`) and the three-step download sequence must
be verified on real AM62x hardware in USB-DFU bootmode.
