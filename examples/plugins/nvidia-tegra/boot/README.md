# NVIDIA boot binaries (Jetson Orin)

The Jetson Orin boot loader lives in the module's **QSPI-NOR flash** as a
TianoCore EDK II UEFI firmware, which then loads an ARM64 UEFI launcher from
the boot partition. The mandatory "binary part" is therefore:

| File | Role | RPM source |
|------|------|------------|
| `uefi_jetson.bin` | UEFI firmware written to the QSPI-NOR (the CPU boot loader) | `Linux_for_Tegra/bootloader/uefi_jetson.bin` |
| `BOOTAA64.EFI` (a.k.a. `boot64.efi`) | `L4TLauncher` OS launcher, placed at `\EFI\BOOT\BOOTAA64.EFI` on the ESP | `Linux_for_Tegra/bootloader/BOOTAA64.efi` |

Both come from the **L4T BSP** `jetson_linux_r36.x_aarch64.tbz2`
(`<rootfs>/bootloader/`). Flash the QSPI with:

```bash
# recover/QSPI only, keeps the rootfs:
sudo ./flash.sh --no-systemimg \
  -c bootloader/generic/cfg/flash_t234_qspi.xml \
  jetson-orin-nano-devkit internal
```

or a full install with `l4t_initrd_flash.sh`.

## Status

The two files are **not yet vendored here** — they are board/version specific
and ~ tens of MB, extracted from the L4T BSP. Drop them in this directory to
make the plugin self-contained; the intended default board is
**jetson-orin-nano-devkit** (Tegra234, JetPack r36.x).
