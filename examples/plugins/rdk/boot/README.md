# D-Robotics RDK boot binaries (bundled)

`miniboot.img` is the NAND bootloader (miniboot + U-Boot). It is flashed over
**fastboot** (`fastboot flash miniboot miniboot.img`), then the system images.

## Bundled

| Path | Board | Source |
|---|---|---|
| `rdk_x5/miniboot.img` | RDK X5 | `D-Robotics/x5-hobot-miniboot` (2026-04-08) |
| `rdk_x3/miniboot.img` | RDK X3 4GB | `D-Robotics/hobot-miniboot` (2024-01-02) |
| `rdk_x3/2gb/miniboot.img` | RDK X3 2GB | same, 2GB image (optional, pass `--opt package=boot/rdk_x3/2gb`) |

The plugin flashes `miniboot.img` to the `miniboot` partition first, then any
other `*.img` in the package directory.

## Flow

1. Power on, stop autoboot in U-Boot, run `fastboot 0`.
2. Run the plugin with the system image: `--opt soc=x5` (or `x3`).
