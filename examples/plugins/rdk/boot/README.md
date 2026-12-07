# D-Robotics RDK X3/X5 (地瓜) boot binaries

The mandatory "binary part" is **hobot-miniboot** — the NAND bootloader
(miniboot + U-Boot) that lets the board boot. Flashed over **fastboot** (or the
vendor GUI XBurn / hbupdate, which use fastboot underneath).

| File | Partition | Role |
|------|-----------|------|
| `miniboot.img` | `miniboot` (NAND) | hobot miniboot + U-Boot bootloader |
| system images (`*.img`) | by stem | system / rootfs to SD or eMMC |

## Flow

1. Power on, stop autoboot in U-Boot, run `fastboot 0`.
2. Run the plugin: it flashes `miniboot.img` first, then the system images.

## Source

- `D-Robotics/hobot-miniboot` (fork: `wentywenty/hobot-miniboot`)
- `D-Robotics/x5-hobot-miniboot` (fork: `wentywenty/x5-hobot-miniboot`)
- Firmware images: `archive.d-robotics.cc/downloads/miniboot/rdk_x5/` and the
  RDK X5 system-image download page.
- Vendor tools: `XBurn` (Windows/Linux/macOS) / `hbupdate` (Windows).

`SCAFFOLD`: partition names must be verified against the XBurn package config.
