# Samsung Exynos boot binaries (needed)

`heimdall` flashes Samsung Exynos devices in Download mode over USB (libusb /
WinUSB). The **binary part** is the device firmware — proprietary, from the
device's firmware package.

| File | Role |
|------|------|
| `sboot.bin` / bootloader | SBOOT / secondary boot |
| `PIT` (`.pit`) | partition information table |
| `boot.img` / `system.img` / `modem.bin` / … | partitions (per PIT) |

## Flow

`heimdall print-pit --no-reboot` → `heimdall flash --<PARTITION> <file> …`.

## Source

The device's official firmware (Odin `.tar.md5` / Odin package) — extract the
partition images + PIT. Or a Heimdall firmware package (`.tar.gz` with
`firmware.xml`). Not bundled (proprietary).
