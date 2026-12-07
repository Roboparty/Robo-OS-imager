# D-Robotics RDK X3/X5 (地瓜) boot binaries

The mandatory "binary part" is **hobot-miniboot** — the NAND bootloader
(miniboot + U-Boot) that lets the board boot. Flashed over **fastboot** (or the
vendor GUI XBurn / hbupdate, which use fastboot underneath).

## Bundled here (`rdk_x5/`)

From `D-Robotics/hobot-miniboot` (`debian/lib/firmware/rdk/miniboot/stable/`):

| File | Notes |
|------|-------|
| `disk_nand_minimum_boot_4GB_3V3_20240102.img` | RDK X5 4GB NAND miniboot |
| `disk_nand_minimum_boot_2GB_3V3_20240102.img` | RDK X5 2GB NAND miniboot |

## Flow

1. Power on, stop autoboot in U-Boot, run `fastboot 0`.
2. Run the plugin: it flashes the miniboot image first, then system images.

## Source

`D-Robotics/hobot-miniboot` (fork: `wentywenty/hobot-miniboot`),
`D-Robotics/x5-hobot-miniboot` (fork: `wentywenty/x5-hobot-miniboot`). System
images from `archive.d-robotics.cc/downloads/miniboot/rdk_x5/`.
