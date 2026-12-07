# TI AM62x boot binaries (bundled, `am62x/`)

K3 boot chain for AM62x (BeaglePlay / SK-AM62), downloaded over USB DFU in this
order by `flasher.py`:

| File | Purpose |
|------|---------|
| `tiboot3.bin` | R5 SPL (DDR init + TI-SCI, signed for the SoC) |
| `tispl.bin`   | A53 SPL + ATF (ARM Trusted Firmware) |
| `u-boot.img`  | U-Boot proper |

## Source

`beagleboard/u-boot-beagleplay` release `v2026.10-Beagle-lts-…` (prebuilt
`tiboot3.bin` / `tispl.bin` / `u-boot.img`), a fork of the TI U-Boot for
BeaglePlay. Also buildable from the board's Armbian/Yocto image.

`flasher.py` also auto-extracts them from an Armbian image (7z) if the bundled
ones are absent.

## Verification

The DFU alt setting (`-a bootloader`) and the three-step download sequence must
be verified on real AM62x hardware in USB-DFU bootmode.
