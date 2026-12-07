# Allwinner A733 (sun60iw2) eMMC thunk (bundled)

Bare-metal ARM32 MMC thunk that lets `sunxi-fel` write a whole-disk image to
the A733 eMMC controller (SMHC2) over FEL. Source:
<https://github.com/wentywenty/fel_miniloader> (v0.3.0).

| File | Purpose |
|------|---------|
| `emmc-thunk.bin` | compiled thunk (linked at `0x40000000`) |
| `emmc-thunk.h` | the same binary as a C array, for embedding into sunxi-fel |
| `include/sun60iw2_mmc.h` | SMHC2 + CCU register defs, FEL param-block interface |
| `host/sunxi_fel_emmc.py` | host-side reference driver (calls sunxi-fel CLI) |

FEL interface: thunk @ `0x40000000`, 64-byte param block @ `0x4007F000`,
image data window @ `0x41000000`.
