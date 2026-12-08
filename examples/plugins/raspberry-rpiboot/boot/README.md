# Raspberry Pi CM boot materials (bundled)

`rpiboot` exposes the CM eMMC as a USB mass-storage device, then the plugin
writes the `.img` to the block device.

| Path | SoC | Role |
|---|---|---|
| `bcm2711/msd/bootcode.bin` + `start.elf` | BCM2711 (Pi 4 / CM4) | mass-storage gadget (`rpiboot -d`) |
| (built into `rpiboot`) | BCM2712 (Pi 5 / CM5) | `mass-storage-gadget64` |

Source: `raspberrypi/usbboot` (`msd/`), mirror `wentywenty/usbboot`.

For BCM2711 the plugin passes `-d boot/bcm2711/msd`; BCM2712 uses rpiboot's
built-in gadget.
